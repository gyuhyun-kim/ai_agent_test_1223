# 문제 2 원인 분석 — 골드 회원 금액이 화면마다 다르다

코드는 고치지 않았다. 근거는 코드(파일:줄), `harness/results/2/measure-repro.json`, `harness/CONTRACT-2.md` 「재현」 표다.

## 1. 요청이 지나가는 길

| 화면 | 주소(`catalog/urls.py`) | 회원가를 계산하는 곳 | 템플릿 |
|---|---|---|---|
| 목록 | `:9` `products/` → `views.product_list` | `templatetags/member.py:14-18` (설정을 읽고 버림) | `product_list.html:22` |
| 상세 | `:10` → `shop_views.product_detail` | `shop_views.py:17-19` (설정을 읽고 버림) | `product_detail.html:9` |
| 장바구니 | `:12` `cart/` → `shop_views.cart_view` | `shop_views.py:68-70` (`0.9` 직접, 반올림) | `cart.html:13-20` |
| 주문 | `:15` `order/` → `shop_views.order_create` → `:16` `order_complete` | `shop_views.py:91-92` (`0.9` 직접, 버림). 완료 화면은 저장한 값을 보여 준다 | `order_complete.html:12-19` |
| 헤더 배너 | 모든 화면(`base.html:57`) | 계산 없음. 「10%」를 직접 적음 | `partials/header_extra.html:11` |

## 2. 원인

회원가 계산을 네 곳이 따로 하고, 장바구니만 끝자리 처리가 다르다.

- `shop_views.py:70`: `int(Decimal(product.price * 0.9).quantize(Decimal("1E1"), rounding=ROUND_HALF_UP))` — 10원 단위 **반올림**(P2 위반).

### 두 금액 계산 (호두 깜빠뉴, 정가 4,350원, 골드 10%)

| 화면 | 계산 | 결과 |
|---|---|---|
| 상세 (`shop_views.py:18-19`) | 4350 × (100 − 10) // 100 = 3915, 3915 − 3915 % 10 = 3915 − 5 | **3,910원** |
| 장바구니 (`shop_views.py:70`) | 4350 × 0.9 = 3915.0, 10원 단위 반올림(391.5 → 392) | **3,920원** |
| 장바구니 합계 | 3920 × 2 | 7,840원 |
| 주문 (`shop_views.py:92`) | int(4350 × 0.9) = 3915, 3915 // 10 × 10 = 3910, × 2 | 3,910원 · 7,820원 |

잰 값과 모두 일치한다. 목록은 `member.py:17-18`로 상세와 같은 3,910원이다.

이 차이는 `정가 × 0.9`의 일의 자리가 5 이상일 때 생긴다. 5,000원(4,500) · 2,990원(2,691 → 2,690)에서는 드러나지 않는다.

## 3. 15%로 바꿀 때 고칠 곳 — 4곳

| # | 파일:줄 | 내용 |
|---|---|---|
| 1 | `bakery/settings.py:69` | 설정 `"gold": 10` (운영팀이 바꾸는 한 줄) |
| 2 | `catalog/shop_views.py:70` | 장바구니의 `0.9` |
| 3 | `catalog/shop_views.py:92` | 주문의 `0.9` |
| 4 | `templates/partials/header_extra.html:11` | 배너의 「10%」 |

설정 말고 3곳이 더 있다. `:69` · `:92`의 주석 「10%」는 동작과 무관해 세지 않았다. 설정만 바꾸면 목록 · 상세는 3,690원이 되고, 장바구니 3,920원 · 주문 3,910원 · 배너 「10%」는 그대로다(반영 2/5, 측정값). 지금 설정 참조는 2곳(`shop_views.py:17`, `member.py:16`)이다.

## 4. 고치는 방법 두 가지

### 방법 A — 새 모듈 `catalog/pricing.py`

- `pricing.py`에 할인율 읽기와 회원가 계산을 두고, `member.py` · `shop_views.py` · `context_processors.py`가 이를 부른다. `header_extra.html`은 넘겨받은 숫자를 적는다.
- 바꾸는 파일 5개.
- 장점: 계산이 템플릿 필터 모듈에 있지 않아 구조가 깔끔하다.
- 위험: 파일이 하나 늘어난다. 업무 규칙이 깨질 위험은 B와 같다.

### 방법 B — `catalog/templatetags/member.py`를 한 곳으로 (추천)

- `member.py`: `discount_rate(tier)`가 설정을 한 번만 읽는다. `member_price(price, tier)`는 이를 쓰고, 할인율 0이면 정가를 그대로 돌려준다.
- `shop_views.py`: 상세 · 장바구니 · 주문이 `member_price`를 부른다.
- `context_processors.py`: `discount_rate(tier)` 값을 넘긴다. `header_extra.html:11`은 그 값을 적는다.
- 바꾸는 파일 4개.
- 단점: 뷰가 템플릿 필터 모듈을 import한다.

**추천: B.** 화면의 값(고칠 장바구니 제외)은 그대로이고 파일이 적다(4 < 5).

## 5. 수정 파일과 건드리지 않을 파일

- 수정: `catalog/templatetags/member.py` · `catalog/shop_views.py` · `catalog/context_processors.py` · `templates/partials/header_extra.html`
- 건드리지 않음: `bakery/settings.py`(제약 3), `catalog/models.py`, `catalog/views.py`, `catalog/urls.py`, `catalog/migrations/`, `catalog/templatetags/bakery_format.py`, `templates/base.html`, `templates/partials/nav_extra.html`, `templates/catalog/`, `reservations/`, `templates/reservations/`, seed, 검증 도구, 제공 테스트 도구

## 6. 함께 영향받는 화면

상품 목록(골드 회원가 칸), 상품 상세, 장바구니, 주문 완료. 머리글을 함께 쓰는 모든 화면(홈 · 픽업 예약 포함)의 배너, 장바구니 수량, 등급 선택.

## 7. 지킬 기능 후보

`notes/keep-2.md`에는 P1 한 줄만 있다. 빠진 것:

- P2 골드 회원가(10원 미만 버림), P3 줄 금액과 합계, P4 배너 할인율
- 새 기능: 주문하면 단가 · 금액이 저장되고 장바구니가 비워진다
- 새 기능: 장바구니의 상품 행 · 수량 · 빈 장바구니 안내
- 새 기능: 머리글의 장바구니 수량과 고른 회원 등급 표시
- 문제 1의 F-PRICING-008(목록 회원가 칸)

## 8. 고칠 때 지킬 것

- 일반 등급(할인율 0)에는 끝자리를 버리지 않는다. 지금 식을 그대로 함수로 옮겨 장바구니 · 주문에 쓰면 4,355원 같은 정가가 4,350원이 되어 P1이 깨진다.
- `product_detail`에는 지역 변수 `member_price`(`shop_views.py:19`)가 있다. 같은 이름의 함수를 import하면 `UnboundLocalError`가 나므로 이름을 겹치지 않게 한다.
- 설정 접근(`settings.MEMBER_DISCOUNT_RATES`)은 앱 코드에 정확히 1곳이어야 한다(G2).
- `catalog/`의 `.py`와 `templates/`에 `0.9` · `10%`를 남기지 않는다. 파이썬 주석은 검사에서 빠진다(`p2_member_price.py:71`).
- 할인율은 요청 때마다 읽는다. 모듈 수준에 저장하면 `override_settings`를 쓰는 G1이 실패한다.
- `catalog/shop_views.py`는 남긴다. 고친 뒤 뮤테이션 `extra-literal` · `second-setting-read`가 이 파일 끝에 코드를 붙인다.
- 금액 표시 형식과 화면 구성, `id="member-banner"` · `id="member-price"`는 그대로 둔다(제약 4, `pricing_flow.py`).
- `ROUND_HALF_UP` · `Decimal` import는 쓰지 않게 되면 지운다(`shop_views.py:3`).

## 확인 못 한 것 (추측)

- 방법 B로 고친 결과는 실행해 보지 않았다.
- 주문의 `int(price * 0.9)`가 다른 정가에서 부동소수점 오차를 내는지는 전수 확인하지 않았다. 고치면 없어지는 식이다.
- 고친 뒤의 `[범위]`와 뮤테이션 결과는 확인하지 않았다.
