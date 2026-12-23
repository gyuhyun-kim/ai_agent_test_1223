# 문제 1 원인 분석 — 상품 목록이 점점 느려진다

코드는 고치지 않았다. 근거는 코드(파일:줄)와 `harness/CONTRACT-1.md` 「재현」 표의 측정값이다.

## 1. 요청이 지나가는 길

1. 주소: `catalog/urls.py:9` — `products/` → `views.product_list`
2. 뷰: `catalog/views.py:27-40`
   - `:29` 판매 중 상품 QuerySet(종류 표시 순서 → 이름). `select_related` · `prefetch_related`가 없다.
   - `:31-34` `?category=`가 있으면 종류를 1번 조회해 거른다.
   - `:37` `category_nav()`(`:9-13`) — 필터 탭용, 쿼리 1번.
3. 템플릿: `templates/catalog/product_list.html`
   - `:5` `products|length` — 상품 쿼리가 여기서 1번 나간다. `:17`의 반복은 그 결과를 다시 쓴다.
   - `:20` `product.category.name`
   - `:23` `product.ingredient_names`
   - `:24` `product.stock_total`
   - `:27` `product.rating_summary` — **한 줄에 두 번** 부른다(class 조건 + 출력).
4. 모델: `catalog/models.py`
   - `:51-57` `ingredient_names` → `self.ingredients.order_by("name")` 조회
   - `:59-63` `stock_total` → 합계 `aggregate` 조회
   - `:65-72` `rating_summary` → 합계 · 개수 `aggregate` 조회. `property`라 부를 때마다 다시 조회한다.

## 2. 원인

상품 한 줄을 그릴 때마다 DB를 다시 묻는다(N+1 쿼리).

| 줄마다 나가는 쿼리 | 위치 | 수 |
|---|---|---|
| 종류 이름 | `product_list.html:20` (`views.py:29`에 `select_related` 없음) | 1 |
| 재료 | `models.py:54` | 1 |
| 영업 매장 재고 합 | `models.py:62` | 1 |
| 별점 합 · 개수 | `models.py:68` ← `product_list.html:27`에서 2번 | 2 |
| **합** | | **5** |

고정 쿼리: 상품 목록 1 + 종류 탭 1 = 2, 종류를 고르면 종류 조회 1이 더해져 3.

| 화면 | 코드로 계산 | 측정값 |
|---|---|---|
| 케이크(20개) | 5×20+3 = 103 | 103 |
| 식빵·하드빵(120개) | 5×120+3 = 603 | 603 |
| 전체(600개) | 5×600+2 = 3,002 | 3,002 |

세 화면 모두 일치한다. 시간도 상품당 약 2.2ms로 상품 수에 비례한다(44.3 / 253 / 1,311ms).

세션은 서명 쿠키에 저장하므로(`bakery/settings.py:31`) 등급을 고르거나 장바구니를 써도 쿼리는 늘지 않는다.

쿼리를 패턴별로 직접 보려면 서버를 켜고 `/products/?sql=1`을 연다(이번 분석에서는 열지 않았다).

## 3. 고치는 방법 두 가지

### 방법 A — 한꺼번에 미리 읽고, 계산은 지금 모델에서 (추천)

- `models.py`: 목록용 미리 읽기 묶음을 둔다. 종류는 `select_related`, 재료(이름순) · 영업 매장 재고 · 숨기지 않은 리뷰는 `Prefetch(..., to_attr=...)`. 세 속성은 미리 읽은 값이 있으면 그것으로 계산하고, 없으면 지금처럼 조회한다(상세 화면).
- `views.py:29`: 그 묶음을 쓴다.
- 템플릿: 그대로.
- 바꾸는 파일 2개. 쿼리 수: 전체 5(상품+종류 1 · 재료 1 · 재고 1 · 리뷰 1 · 탭 1), 종류 선택 6. G1의 「8개 이하」 안이다(코드로 계산한 값, 실측 전).
- 장점: R3 「외 N개」와 R5 반올림 코드가 한 곳에 남아 목록과 상세가 갈라지지 않는다.
- 단점: 리뷰 · 재고 행을 메모리로 모두 가져온다. 리뷰가 많이 쌓이면 그만큼 느려진다.

### 방법 B — DB에서 집계(`annotate` + `Subquery`)해 템플릿에 넘긴다

- `views.py`: 재고 합, 별점 합 · 개수를 서브쿼리로 붙이고 재료는 `prefetch_related`.
- `product_list.html`: 새 값을 읽도록 바꾼다.
- `models.py`: 상세와 목록이 같은 반올림을 쓰도록 형식 함수를 분리한다.
- 바꾸는 파일 3개.
- 장점: 가져오는 데이터가 적다.
- 단점: 파일이 더 많고 템플릿까지 바뀐다. 서브쿼리 없이 JOIN으로 함께 집계하면 재고 합이 리뷰 수만큼 부풀려진다(R4 깨짐).

**추천: A.** 파일이 적고(2 < 3), 템플릿을 건드리지 않아 화면 글자가 바뀔 자리가 적다.

### A를 고칠 때 지킬 것

- `ingredients.all()`을 그대로 쓰면 이름순이 보장되지 않는다(`Ingredient`에 기본 정렬이 없다). 미리 읽을 때 `order_by("name")`을 건다(R3).
- 조건(`store__is_open=True`, `is_hidden=False`)은 `models.py`에 둔다. 뮤테이션 `closed-store-stock`(`harness/problems/p1_product_list.py:104-108`)이 `catalog/models.py`만 바꾸므로, 조건을 `views.py`로 옮기면 목록 테스트가 이 버그를 못 잡는다.
- `ROUND_HALF_UP`, `if len(names) <= 3:`, `def product_list(request):`는 뮤테이션이 찾는 글자라 그대로 둔다.
- 결과를 저장해 두지 않는다(제약 2). 미리 읽기는 요청 한 번 안에서만 산다.
- 페이지를 나누지 않는다(제약 1).

### 완료 조건에 대해 알아 둘 것

A · B 모두 **쿼리 수**는 상품 수와 무관해지지만 **시간**은 여전히 상품 수에 비례해 조금씩 늘어난다. 600줄을 읽고 그리는 일은 남고, 제약 1 때문에 줄 수를 줄일 수 없다. 요청서의 「상품이 늘어도 시간이 함께 늘지 않는다」를 글자 그대로 맞출 수는 없다. 얼마나 줄어드는지는 고친 뒤 재야 안다.

## 4. 영향 범위

| 바꿀 코드 | 영향을 받는 기능 | 쓰는 곳 |
|---|---|---|
| `views.py:product_list` | 목록에 나오는 상품과 순서(R1 · R2), 종류 칸, 상품명 링크(R6), 상품 개수 표시 · 종류 탭 · 없는 종류 404 · 골드 회원가 칸(새 기능) | `urls.py:9`, `product_list.html:5-22` |
| `models.py:ingredient_names` | 목록 주요 재료 칸(R3) | `product_list.html:23` |
| `models.py:stock_total` | 목록 재고 칸(R4 · R7) | `product_list.html:24-25` |
| `models.py:rating_summary` | 목록 별점 칸(R5 · R7), **상품 상세의 리뷰 제목 별점**(R5 · R7) | `product_list.html:27`, `product_detail.html:21` |

- 함께 영향받는 다른 화면: 상품 상세 `/products/<slug>/` 하나.
- `ingredient_names` · `stock_total`은 목록에서만 쓴다. 상세의 재료 · 재고는 `shop_views.py:24-25`에서 따로 만든다.
- 예약 화면(`reservations/views.py:21`)은 `Product`를 읽지만 세 속성과 `product_list`를 쓰지 않는다. 홈은 `category_nav()`를 쓰는데 이 함수는 바꾸지 않는다.

## 5. 수정 파일과 건드리지 않을 파일

- 수정: `catalog/models.py`, `catalog/views.py`
- 건드리지 않음: `templates/` 전체, `catalog/shop_views.py`, `catalog/templatetags/`, `catalog/context_processors.py`, `catalog/urls.py`, `catalog/migrations/`(모델 필드는 안 바꾼다), `reservations/`, `bakery/`, seed, 검증 도구

## 6. 체크리스트에 빠진 것

`notes/keep-1.md`에는 「품절」(R4) 한 줄만 있다. 영향을 받는데 빠진 것:

- 판매 중인 상품만(R1), 순서(R2), 재료 3개 + 「외 N개」(R3), 영업 매장 재고만 더하기(R4), 별점(R5), 상세 링크(R6), 바로 반영(R7)
- 상품 상세의 별점
- 새 기능: 상품 개수 표시, 종류 탭과 탭의 상품 수, 골드 회원가 칸, 없는 종류 주소의 404
