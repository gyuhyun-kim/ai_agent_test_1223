"""문제 1 회귀 테스트 — 상품 목록의 지킬 기능(harness/CONTRACT-1.md). 고치기 전후 모두 통과해야 한다.

정답은 업무 규칙(docs/rules-1.md, 회원가는 docs/rules-2.md P2)으로 정한 값이다.
"""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows


class ListTestCase(TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)

    def page(self, url="/products/"):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, f"{url} 응답 {response.status_code}")
        return response.content.decode("utf-8")

    def rows(self, url="/products/"):
        return read_rows(self.page(url))

    def cells(self, column, url="/products/"):
        return {name: row[column] for name, row in by_name(self.rows(url)).items()}


class ShownProductsTest(ListTestCase):
    # 판매 중인 상품만 목록에 보인다
    def test_r1_only_active_products(self):
        for i in range(1, 6):
            make_product(f"판매 {i}", self.cake)
        make_product("판매 중지", self.cake, is_active=False)

        shown = names(self.rows())

        self.assertEqual(shown, [f"판매 {i}" for i in range(1, 6)], f"판매 중 5개 + 중지 1개 → {len(shown)}줄: {shown}")

    # 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다
    def test_r2_category_order_then_name(self):
        bread = make_category("식빵", "bread", display_order=2)
        cake_second = self.cake
        make_product("우유 식빵", bread)
        make_product("호두 롤", cake_second)
        make_product("녹차 롤", cake_second)

        self.assertEqual(names(self.rows()), ["녹차 롤", "호두 롤", "우유 식빵"], "종류 순서 · 가나다순이 아니다")


class IngredientTest(ListTestCase):
    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_three_ingredients_all_shown_in_name_order(self):
        make_product("재료 셋", self.cake, ingredients=["호두", "버터", "밀가루"])

        self.assertEqual(self.cells("ingredients")["재료 셋"], "밀가루, 버터, 호두", "재료 3개 표시가 다르다")

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_four_ingredients_shortened(self):
        make_product("재료 넷", self.cake, ingredients=["호두", "설탕", "버터", "달걀"])

        self.assertEqual(self.cells("ingredients")["재료 넷"], "달걀, 버터, 설탕 외 1개", "재료 4개 표시가 다르다")


class StockTest(ListTestCase):
    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_zero_and_one(self):
        store = make_store("본점")
        make_product("재고 0", self.cake, stocks=[(store, 0)])
        make_product("재고 1", self.cake, stocks=[(store, 1)])
        make_product("재고 행 없음", self.cake)

        stock = self.cells("stock")

        self.assertEqual(stock, {"재고 0": "품절", "재고 1": "1개", "재고 행 없음": "품절"}, f"재고 표시: {stock}")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_only_open_stores(self):
        main, gangnam = make_store("본점"), make_store("강남점")
        closed = make_store("수원점", is_open=False)
        # 리뷰를 함께 둔다: 재고와 리뷰를 한 번에 JOIN해 더하면 합계가 부풀려진다
        make_product("호두 파운드", self.cake, stocks=[(main, 3), (gangnam, 4), (closed, 10)], reviews=[4, 5, 4])
        make_product("휴업점만", self.cake, stocks=[(closed, 5)])

        stock = self.cells("stock")

        self.assertEqual(stock, {"호두 파운드": "7개", "휴업점만": "품절"}, f"재고 표시: {stock}")


class RatingTest(ListTestCase):
    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_hidden_excluded_and_round_half_up(self):
        make_product("반올림", self.cake, reviews=[4, 4, 5, 4, (1, True)])

        self.assertEqual(self.cells("rating")["반올림"], "4.3 (4)", "평균 4.25점 · 리뷰 4개 표시가 다르다")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_round_down_just_below_half(self):
        make_product("내림", self.cake, reviews=[4] * 19 + [5] * 6)  # 106점 ÷ 25개 = 4.24점

        self.assertEqual(self.cells("rating")["내림"], "4.2 (25)", "평균 4.24점 · 리뷰 25개 표시가 다르다")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_none_and_one(self):
        make_product("리뷰 0개", self.cake)
        make_product("숨김만", self.cake, reviews=[(5, True)])
        make_product("리뷰 1개", self.cake, reviews=[5])

        rating = self.cells("rating")

        self.assertEqual(rating, {"리뷰 0개": "리뷰 없음", "숨김만": "리뷰 없음", "리뷰 1개": "5.0 (1)"}, f"별점 표시: {rating}")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (상품 상세)
    def test_r5_detail_same_as_list(self):
        rated = make_product("반올림", self.cake, reviews=[4, 4, 5, 4, (1, True)])
        unrated = make_product("리뷰 0개", self.cake)

        listed = self.cells("rating")
        for product, expected in [(rated, "4.3 (4)"), (unrated, "리뷰 없음")]:
            html = self.page(f"/products/{product.slug}/")
            detail = " ".join(re.search(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", html, re.S).group(1).split())
            self.assertEqual((listed[product.name], detail), (expected, expected), f"{product.name}: 목록 · 상세 별점")


class LinkTest(ListTestCase):
    # 상품명을 누르면 그 상품의 상세 화면으로 간다
    def test_r6_name_links_to_own_detail(self):
        make_product("가 케이크", self.cake, slug="cake-001")
        make_product("나 케이크", self.cake, slug="cake-002")

        links = self.cells("href")

        self.assertEqual(links, {"가 케이크": "/products/cake-001/", "나 케이크": "/products/cake-002/"}, f"링크: {links}")
        for name, href in links.items():
            self.assertIn(f'<h1 id="product-name">{name}</h1>', self.page(href), f"{href}에 {name}이 없다")


class FreshValueTest(ListTestCase):
    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_stock_change_shows_next_request(self):
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("호두 파운드", self.cake, stocks=[(main, 3), (gangnam, 4)])
        self.assertEqual(self.cells("stock")["호두 파운드"], "7개", "바꾸기 전 재고")

        Stock.objects.filter(product=product, store=main).update(quantity=8)

        self.assertEqual(self.cells("stock")["호두 파운드"], "12개", "본점 3개 → 8개로 바꾼 뒤 재고")

    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_review_change_shows_next_request(self):
        product = make_product("호두 파운드", self.cake, reviews=[4])
        self.assertEqual(self.cells("rating")["호두 파운드"], "4.0 (1)", "바꾸기 전 별점")

        added = Review.objects.create(product=product, rating=5)
        self.assertEqual(self.cells("rating")["호두 파운드"], "4.5 (2)", "리뷰 1개를 더한 뒤 별점")

        Review.objects.filter(pk=added.pk).update(is_hidden=True)
        self.assertEqual(self.cells("rating")["호두 파운드"], "4.0 (1)", "그 리뷰를 숨긴 뒤 별점")


class CountAndCategoryTest(ListTestCase):
    def setUp(self):
        super().setUp()
        self.bread = make_category("식빵", "bread", display_order=2)
        make_category("쿠키", "cookie", display_order=3)  # 상품이 없는 종류
        make_product("녹차 롤", self.cake)
        make_product("호두 롤", self.cake)
        make_product("단종 롤", self.cake, is_active=False)
        make_product("우유 식빵", self.bread)

    def row_count(self, html):
        return re.search(r'id="row-count">\s*(.*?)\s*</span>', html).group(1)

    def tabs(self, html):
        return [" ".join(label.split()) for label in re.findall(r'href="/products/\?category=[\w-]+"[^>]*>(.*?)</a>', html)]

    # 상품 개수는 목록에 보이는 상품 수로 보인다
    def test_n1_row_count(self):
        self.assertEqual(self.row_count(self.page()), "3개", "전체 목록의 상품 개수")
        self.assertEqual(self.row_count(self.page("/products/?category=cake")), "2개", "케이크 목록의 상품 개수")
        self.assertEqual(self.row_count(self.page("/products/?category=cookie")), "0개", "빈 종류의 상품 개수")

    # 종류 칸에는 그 상품의 종류가 보인다
    def test_n2_category_column(self):
        category = self.cells("category")

        self.assertEqual(category, {"녹차 롤": "케이크", "호두 롤": "케이크", "우유 식빵": "식빵"}, f"종류 칸: {category}")

    # 종류 탭에 판매 중인 상품 수가 보이고, 고르면 그 종류만 보인다
    def test_n3_category_tabs_and_filter(self):
        self.assertEqual(self.tabs(self.page()), ["케이크 (2)", "식빵 (1)", "쿠키 (0)"], "종류 탭의 상품 수")
        self.assertEqual(names(self.rows("/products/?category=cake")), ["녹차 롤", "호두 롤"], "케이크를 고른 목록")
        self.assertEqual(names(self.rows("/products/?category=bread")), ["우유 식빵"], "식빵을 고른 목록")


class UnknownCategoryTest(ListTestCase):
    # 없는 종류 주소는 404, 상품이 없는 종류는 빈 목록이 보인다
    def test_n5_unknown_category_404(self):
        make_category("쿠키", "cookie", display_order=2)  # 있지만 상품이 없는 종류
        make_product("녹차 롤", self.cake)

        self.assertEqual(self.client.get("/products/?category=nothing").status_code, 404, "없는 종류의 응답 코드")
        self.assertEqual(self.rows("/products/?category=cookie"), [], "빈 종류의 목록")


class MemberPriceTest(ListTestCase):
    # 골드 회원에게는 10원 미만을 버린 회원가 칸이 보이고, 일반 등급에는 없다
    def test_n4_member_price_column(self):
        make_product("4350원", self.cake, price=4350)
        make_product("5000원", self.cake, price=5000)
        make_product("2990원", self.cake, price=2990)

        self.assertTrue(all("member_price" not in row for row in self.rows()), "일반 등급에 회원가 칸이 보인다")

        self.client.post("/member/tier/", {"tier": "gold"})
        member = self.cells("member_price")

        self.assertEqual(member, {"4350원": "3,910원", "5000원": "4,500원", "2990원": "2,690원"}, f"골드 회원가: {member}")
