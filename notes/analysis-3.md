# 문제 3 원인 분석 — 받으면 안 되는 픽업 예약이 들어온다

코드는 고치지 않았다. 근거는 코드(파일:줄)와 `harness/CONTRACT-3.md` 「재현」 표의 측정값이다.

## 1. 요청이 지나가는 길

1. 주소: `bakery/urls.py:5` `reservations/` → `reservations/urls.py:8` `new/` → `views.reservation_new`
2. 뷰: `reservations/views.py:18-84` (한 함수가 입력 해석 → 규칙 판단 → 저장 · 알림을 한다)
   - `:29-39` 입력 해석. `:42` `pickup_at` = 날짜 + 시각(서울 시각).
   - `:47-70` 규칙 판단. 순서: 수량 → 날짜 범위 → 휴무 → 영업시간 → 2시간 → 한도.
   - `:72-75` 거절이면 저장 없이 `new.html`. `:77-84` 접수면 예약 · 알림 저장 뒤 `done.html`.
3. 템플릿: `templates/reservations/new.html`, `done.html`, 둘 다 `_status.html`(예약 현황)을 넣는다.
4. 모델: `reservations/models.py`. `PickupSetting.closed_weekday`는 0=월 … 6=일(`:14`, `label` `:18`). `DailyCapacity`(`:21-29`), `Reservation.pickup_at`(`:36`).

## 2. 원인 — 두 개

### 원인 1: 요일 번호 체계가 다르다 (`views.py:51`)

`int(pickup_date.strftime("%w")) == setting.closed_weekday`

- `%w`는 0=일, 1=월, …, 6=토.
- `closed_weekday`는 0=월, …, 6=일. 본점은 0(`reservations/seeding.py:13`).
- 안내 글자는 `views.py:52`의 `WEEKDAYS[setting.closed_weekday]`(`WEEKDAYS = "월화수목금토일"`, `:15`)라서 저장값 그대로 「월」이 나온다.

### 원인 2: 「그날」이 아니라 「같은 시각」만 더한다 (`views.py:66`)

`Reservation.objects.filter(store=store, product=product, pickup_at=pickup_at)`

`pickup_at`은 날짜와 시각이 합쳐진 값이라 시각이 다르면 합계에 들어가지 않는다. 「예약 현황」 표는 서울 날짜로 더하므로(`status.py:25-26`) 표에는 「한도 초과」가 보이는데 접수는 된다.

## 3. 세 결과를 코드로 따라가기 (본점, 지금 = 2026-12-01(화) 14:00)

| 결과 | 코드에서 나오는 값 | 판정 |
|---|---|---|
| 월요일 12-07 11:00, 2개가 받아진다 | `:47` 2개 통과, `:49` 6일 뒤 통과, `:51` `%w`=1, `closed_weekday`=0, 1 != 0 → 휴무 아님. `:58` 11:00은 08:00~19:30 안, `:60` 통과, `:66` 합계 0, 0+2 ≤ 12 | 접수 (측정: P00006) |
| 일요일 12-06 11:00, 2개가 「월요일 휴무」로 거절된다 | `:47` · `:49` 통과(5일 뒤), `:51` `%w`=0 == 0 → 참. `:52` `WEEKDAYS[0]`="월" | 「선택한 날(월요일)은 본점 휴무일입니다.」 |
| 12-02 11:00에 10개, 12:00에 10개 → 20개 | 첫 예약: `:64` 한도 12, `:66` 합계 0, 0+10 ≤ 12 → 접수. 둘째: `pickup_at`=12:00이라 11:00 예약이 빠져 합계 0, 0+10 ≤ 12 → 접수 | 그날 합계 20 > 12 |

- 측정의 「10 + 3」(P00007 접수)도 같은 계산이다(합계 0 + 3 ≤ 12).
- 「10 + 2 접수」와 「다른 날 10개는 세지 않음」은 지금도 규칙과 같게 나오지만, 앞의 것은 합계를 0으로 보고 받은 우연이다.
- 같은 시각이면 합계가 잡힌다(12:00에 10개 뒤 12:00에 3개는 거절). 한도는 「시각마다 12개」로 동작하므로 시각을 늘리면 20개보다 더 받아진다.

### 다른 매장 (코드와 seed 설정으로 계산, 화면 · 측정으로 확인하지 않음 — 추측)

`%w` 비교 때문에 모든 매장에서 실제 휴무일의 하루 전 요일이 거절된다. 안내 글자는 원래 휴무 요일이 나온다.

| 매장 (설정) | 지금 거절되는 요일 | 지금 받아지는 휴무일 |
|---|---|---|
| 본점 · 서초 · 분당 · 수원 · 인천 (0=월) | 일 | 월 |
| 강남 (6=일) | 토 | 일 |
| 판교 (1=화) | 월 | 화 |
| 일산 (2=수) | 화 | 수 |

## 4. 한 원인인가, 두 원인인가

**서로 다른 원인 두 개다.**

- 휴무 판단(`:51`)은 `pickup_date`와 `setting.closed_weekday`만 읽고 DB의 예약을 보지 않는다.
- 한도 판단(`:63-70`)은 예약 합계와 `DailyCapacity`만 읽고 요일을 보지 않는다.
- `:51`만 고치면 12:00 합계는 여전히 0이고, `:66`만 고치면 `%w`=1 != 0이 그대로다.
- 이어지는 점은 하나다. 같은 `if`/`elif` 순서에 있어 휴무로 걸린 요청은 한도 판단까지 가지 않는다.

## 5. 고치는 방법 두 가지

### 방법 A — 뷰의 두 곳만 고친다 (추천)

- `:51`: `pickup_date.weekday() == setting.closed_weekday` (0=월, `status.py:30`이 이미 쓰는 방식)
- `:66`: `pickup_at=pickup_at` → `pickup_at__date=pickup_date`
- 파일 1개. 저장된 설정, 안내 문구, 판단 순서가 그대로다.
- 위험: `__date`는 `TIME_ZONE`(Asia/Seoul, `settings.py:59-61`) 기준 날짜로 거른다(Django 동작, 이번에 실행해 확인하지 않음 — 추측). UTC 날짜로 직접 자르면 08:00~08:59 예약이 전날로 넘어간다.

### 방법 B — 판단을 모델 함수로 옮긴다

- `models.py`에 휴무 판단과 「그날 합계」 함수를 두고 `views.py`가 부른다.
- 파일 2개. 장점: 규칙이 모델에 모여 다른 화면이 다시 쓸 수 있다.
- 단점: 지금 쓰는 곳은 뷰 하나뿐이라 이득이 작고 바꾸는 곳이 늘어난다.

**추천: A.** 파일이 적고(1 < 2) 화면에 보이는 값이 그대로다.

(저장값의 번호 체계를 `%w`에 맞추는 방법은 seed · 데이터 · `label` · 테스트 도구의 `closed_weekday=0`까지 바뀌어 후보에서 뺐다.)

## 6. 수정 파일과 건드리지 않을 파일

- 수정: `reservations/views.py`
- 건드리지 않음: `reservations/models.py` · `status.py` · `urls.py` · `seeding.py` · `migrations/`, `templates/`, `catalog/`, `bakery/`, `harness/`의 `.py`, 제공 테스트 도구

## 7. 함께 영향받는 화면

- 다른 화면은 없다. `reservation_new`는 `/reservations/new/`만 쓴다.
- 같은 화면의 예약 완료 화면과 「예약 현황」 표는 코드가 그대로이고 저장되는 예약이 달라진다.
- 이미 저장된 월요일 · 한도 초과 예약은 남고 표에 「한도 초과」로 계속 보인다. 이 경우 그날 새 예약은 「남은 수량 0개」로 거절된다(`views.py:70`의 `max`).

## 8. 지킬 기능 후보

규칙을 모두 지킨 예약 접수 · 저장(OK), 영업시간(RP2), 2시간(RP3), 7일(RP4), 1~10개(RP5), 하루 한도(RP6), 안내 우선순위(PRIO). 새 기능: 「예약 현황」 표, 입력 오류 안내(400), 예약 화면 열림 · 선택 목록 · 기본값.

`notes/keep-3.md`에는 영업시간(F-PICKUP-002) 한 줄만 있다. 빠진 것: OK, RP3, RP4, RP5, RP6, PRIO, 「예약 현황」 표, 입력 오류 안내, 예약 화면 열림.

## 9. 고칠 때 지킬 것

- 뮤테이션이 찾는 글자(`harness/problems/p3_pickup.py:89-126`)를 그대로 둔다:
  `elif pickup_at < now + datetime.timedelta(hours=settings.RESERVATION_LEAD_HOURS):` · `pickup_time > last_pickup` · `pickup_date > now.date() + datetime.timedelta(days=settings.RESERVATION_MAX_DAYS)` · `quantity > settings.RESERVATION_MAX_QUANTITY` · `if already + quantity > daily_limit:` · `Notification.objects.create(`
- 판단 순서(제약 1), 거절 시 저장 0건(제약 2), 안내 문구와 설정 숫자(제약 3).
- 지금 시각은 `timezone.localtime()`으로 읽는다(테스트의 `frozen_now`가 여기에 걸린다).
- 테스트에는 08:00대 예약이 섞인 하루 합계를 넣으면 UTC 날짜 실수를 잡을 수 있다.
- 동시에 들어온 두 예약이 함께 한도를 넘는 경우(확인 뒤 저장, 잠금 없음)는 이번 요청 범위 밖이고 재현하지 않았다(추측).
