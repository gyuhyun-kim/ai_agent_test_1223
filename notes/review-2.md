**확인한 결과**

| 확인 | 판정 | 근거(파일:줄 또는 명령 출력) |
|---|---|---|
| 약속한 범위 | 통과 | `[범위] 통과 — baseline-2 뒤 수정 파일 4개 중 4개 바뀜 · 범위 밖 0개 · 테스트와 검증 도구 그대로`<br>바뀐 앱 파일은 `catalog/context_processors.py`, `catalog/shop_views.py`, `catalog/templatetags/member.py`, `templates/partials/header_extra.html`입니다. 그 밖에는 `notes/FEATURE_MAP.md`만 바뀌었고, `git status`에 추적되지 않는 새 파일은 없습니다. (출력에서 깨져 `?`로 나온 구두점은 `—`로 옮겼습니다.) |
| 기능 유지: 문제 2의 지킬 기능 | 통과 | `[회귀 테스트] 7개 중 7개 통과`<br>P1·P2·P3·P4·N1·N2·N3가 각각 테스트 1개로 통과했습니다. `test_2_ids.py`는 2개 중 2개 통과입니다. |
| 기능 유지: 「영향 범위」 표의 다른 테스트 | 확인 못 함 | 표에 적힌 문제 1의 `test_n4_member_price_column`(목록 회원가 칸)과 `test_smoke`는 `check.py 2`가 실행하지 않습니다. 코드상 목록은 같은 `member_price` 필터를 그대로 씁니다(`templates/catalog/product_list.html:22`). |
| 재현 테스트 | 통과 | `[재현 테스트] 3개 중 3개 통과`<br>C1은 장바구니 3,910원·상세 3,910원, G1은 5/5, G2는 설정 참조 1곳·하드코딩 0곳입니다. |
| 완료 조건 1: 모든 화면의 골드 금액이 P1~P4대로 같다 | 채움 | P1~P4와 C1이 통과했습니다. 상세·장바구니·주문은 `member_price`를 함께 씁니다(`catalog/shop_views.py:17, 63, 82`). 측정값은 목록·상세·장바구니 단가·주문 단가 3,910원, 합계와 주문 금액 7,820원, 배너 「골드 회원 10% 할인」입니다(`harness/results/2/measure-after.json`). |
| 완료 조건 2: 설정 한 곳만 바꾸면 다섯 화면이 따라간다 | 채움 | 15%로 덮어쓴 측정에서 네 화면이 3,690원, 배너가 「골드 회원 15% 할인」입니다. 설정을 읽는 곳은 `catalog/templatetags/member.py:15` 한 곳입니다. |
| 제약 1~4 | 지킴 | 설정 참조는 1곳이고 화면 코드에 할인 숫자가 없습니다. `bakery/settings.py:69`는 `gold: 10` 그대로입니다. 금액 표시 형식과 화면 구성도 바뀌지 않았습니다. |
| 테스트 밖의 입력 | 문제 없음 | 일반 등급은 할인율이 0이라 정가를 그대로 돌려줍니다(`member.py:22-23`). 등급 값은 `TIERS`로 걸러집니다(`shop_views.py:30`). `product_detail`의 지역 변수와 함수 이름이 겹치던 문제도 없습니다. |

**지적**

필수 수정: **없음**

| 구분 | 파일:줄 | 무엇이 문제인가 | 고칠 방법 |
|---|---|---|---|
| 참고 | `catalog/context_processors.py:14` | 이 값은 모든 화면에서 계산되는데, 문제 1·3의 테스트와 `test_smoke`는 이번 검사에서 돌지 않았습니다. 따라서 다른 문제의 화면은 확인하지 못했습니다. | 마무리 전에 `check.py all`을 돌립니다. CLAUDE.md 선별 규칙도 요구하는 절차입니다. |

---

# 두 번째 리뷰 (code-review 절차)

범위 `git diff baseline-2...fixed-2`, 커밋 1개(`d965d08 문제 2 수정`). 읽기와 git 조회만 했고 테스트 · 검사는 실행하지 않았다. 화면 동작 판단은 코드를 읽고 내린 것이다.

## Standards

### 필수 수정
없음. 바뀐 앱 파일 4개는 CONTRACT-2 「수정 파일」과 같고, 테스트 · 검증 도구 · `bakery/settings.py`는 diff에 없다. `notes/FEATURE_MAP.md`는 `member.py`를 「공용」으로 올려 매핑 유지 규칙을 따랐다.

### 참고
1. `catalog/templatetags/member.py:13-25` — possible Divergent Change / Mysterious Name(판단 사항). 템플릿 필터 모듈이 할인 규칙 본체가 되었고, `catalog/shop_views.py:7`과 `catalog/context_processors.py:3`이 `.templatetags.member`에서 가져온다. 고칠 방법: 필요해지면 계산을 `catalog/pricing.py`로 옮기고 필터는 부르기만 한다. CONTRACT-2가 파일 수를 줄이려고 지금 방식을 골랐으므로 지금 고칠 필요는 없다.
2. `catalog/context_processors.py:12,14` — 판단 사항. `TIER_LABELS.get(tier, "일반")`은 모르는 등급에 대비하는데, `discount_rate(tier)`는 `member.py:15`에서 `[tier]`로 바로 찾는다. 설정에 없는 등급이 세션에 있으면 모든 화면이 KeyError가 된다(추측, 실행 안 함). `shop_views.py:30`이 등급을 `TIERS`로 거르므로 정상 흐름에서는 생기지 않는다. 고칠 방법: 필요하면 `.get(tier, 0)`을 쓴다.

## Spec

### 필수 수정
없음.
- P2 · 제약 2: 상세(`shop_views.py:17`), 장바구니(`:63`), 주문(`:82`), 목록(`product_list.html:22`)이 모두 `member_price` 하나를 쓴다. 화면 코드의 `0.9` · `10%`는 검색에서 나오지 않았다.
- P4: 배너는 `header_extra.html:11`의 `{{ member_discount_rate }}`로 같은 설정값을 쓴다.
- 제약 1: 설정을 읽는 곳은 `member.py:15` 한 곳이다.
- 제약 3 · 4: 설정값 `gold: 10`, 금액 형식, 화면 구성은 그대로다.
- 요청하지 않은 동작: 없다. `member.py:22-23`의 「할인율 0이면 정가」는 P1에 필요하다.

### 참고
1. `templates/partials/header_extra.html:11` — 골드 할인율을 0으로 두면 「골드 회원 0% 할인」 배너가 나온다(추측). P4는 어기지 않고 명세에 0%인 경우는 없다. 고칠 방법: 원하면 조건에 `and member_discount_rate`를 더한다.

## 결론
Standards: 필수 0건 · 참고 2건(가장 큰 것: 할인 계산 본체가 `templatetags` 모듈에 있음). Spec: 필수 0건 · 참고 1건(할인율 0%일 때의 배너 문구, 명세 밖).
