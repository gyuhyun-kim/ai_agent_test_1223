"""문제 2 회귀 테스트 — 회원가의 지킬 기능(harness/CONTRACT-2.md). 고치기 전후 모두 통과해야 한다.

정답은 업무 규칙(docs/rules-2.md P1~P4)으로 계산한 값이다. 규칙이 정하지 않는 화면 동작(N1~N3)은 지금 동작 유지다.
테스트 데이터는 notes/keep-2.md의 정답 데이터셋이다(데이터셋 한 줄 = subTest 한 행).
골드 장바구니의 「정가 × 0.9의 일의 자리가 5 이상인 상품」(4,350원)은 지금 틀린 문제라 재현 테스트(C1)가 맡는다.
"""

import re

from django.test import TestCase
from django.urls import reverse

from catalog.models import Order, OrderLine
from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import _rows, _text, screen_prices, set_tier


class PriceFeatureTest(TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)

    # 기능: 일반 등급에는 모든 화면에서 정가가 보인다 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001
    # 경우: 일반 4,350원 상품 · 골드 같은 상품 · 일반 2,995원 3개 → 「4,350원」 · 「3,910원」 · 단가 「2,995원」, 줄 금액 「8,985원」, 배너 없음
    def test_p1_basic_sees_list_price(self):
        unit_keys = ("list", "detail", "cart_unit", "order_unit")
        for tier, slug, price, quantity, expected in [
            ("basic", "a", 4350, 2, dict.fromkeys(unit_keys, "4,350원")
             | {"cart_line": "8,700원", "order_total": "8,700원", "banner": ""}),
            ("gold", "a", 4350, 2, dict.fromkeys(("list", "detail", "order_unit"), "3,910원")),
            ("basic", "b", 2995, 3, dict.fromkeys(unit_keys, "2,995원")
             | {"cart_line": "8,985원", "order_total": "8,985원", "banner": ""}),
        ]:
            with self.subTest(tier=tier, price=price):
                if not self.cake.products.filter(slug=slug).exists():
                    make_product(f"{price}원 상품", self.cake, price=price, slug=slug)  # Given
                seen = screen_prices(self.client, slug, quantity=quantity, tier=tier)  # When
                self.assertEqual({key: seen[key] for key in expected}, expected)  # Then

    # 기능: 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2) · F-PRICING-002 · T-PRICING-002-FUNC-001
    # 경우: 골드, 정가 4,350원 · 5,000원 → 「3,910원」 · 「4,500원」
    def test_p2_gold_price_floors_under_ten_won(self):
        for price, shown, keys in [
            (4350, "3,910원", ("list", "detail", "order_unit")),  # 장바구니의 4,350원은 C1
            (5000, "4,500원", ("list", "detail", "cart_unit", "order_unit")),
        ]:
            with self.subTest(price=price):
                make_product(f"{price}원 상품", self.cake, price=price, slug=f"p{price}")  # Given
                seen = screen_prices(self.client, f"p{price}", quantity=1, tier="gold")  # When
                self.assertEqual([seen[key] for key in keys], [shown] * len(keys))  # Then

    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-001
    # 경우: 골드, 3,910원 2개 · 3,910원 2개 + 4,500원 1개 → 줄 금액 「7,820원」 · 금액 「12,320원」
    def test_p3_line_and_total(self):
        # 정가 4,345원 = 회원가 3,910원(3,910.5에서 버림). 지금 장바구니(C1)도 같은 값이라 금액 계산만 볼 수 있다
        make_product("4345원 상품", self.cake, price=4345, slug="a")  # Given
        make_product("5000원 상품", self.cake, price=5000, slug="b")
        for cart, lines, total in [
            ({"a": 2}, {"a": "7,820원"}, "7,820원"),
            ({"a": 2, "b": 1}, {"a": "7,820원", "b": "4,500원"}, "12,320원"),
        ]:
            with self.subTest(cart=cart):
                set_tier(self.client, "gold")
                self.client.post("/cart/clear/")
                for slug, quantity in cart.items():
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                cart_page = self.client.get("/cart/").content.decode("utf-8")  # When
                order_page = self.client.post("/order/", follow=True).content.decode("utf-8")
                for html, total_id in [(cart_page, "cart-total"), (order_page, "order-total")]:
                    amounts = {row["slug"]: row["line_total"] for row in _rows(html, "data-line")}  # Then
                    self.assertEqual((amounts, _text(html, total_id)), (lines, total), total_id)

    # 기능: 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4) · F-PRICING-004 · T-PRICING-004-FUNC-001
    # 경우: 할인율 10%, 골드 · 일반 → 「골드 회원 10% 할인」 · 배너 없음
    def test_p4_gold_banner_shows_applied_rate(self):
        make_product("5000원 상품", self.cake, price=5000, slug="item")  # Given
        urls = ["/", "/products/", "/products/item/", "/cart/", reverse("reservations:new")]
        for tier, banner in [("gold", "골드 회원 10% 할인"), ("basic", "")]:
            with self.subTest(tier=tier):
                set_tier(self.client, tier)
                pages = {url: self.client.get(url) for url in urls}  # When
                for url, response in pages.items():
                    self.assertContains(response, 'id="nav-cart"')  # Then
                    self.assertEqual(_text(response.content.decode("utf-8"), "member-banner"), banner, url)

    # 기능: 주문하면 화면의 단가 · 금액이 저장되고 장바구니가 비워진다 (N1) · F-PRICING-009 · T-PRICING-009-FUNC-001
    # 경우: 골드 4,350원 2개 주문 · 빈 장바구니로 주문 → 주문 1건(3,910원 × 2 = 7,820원), 장바구니 (0) · 저장 0건
    def test_n1_order_saved_and_cart_cleared(self):
        make_product("4350원 상품", self.cake, price=4350, slug="item")  # Given
        for quantity, orders, order_lines in [
            (2, [("gold", 7820)], [(3910, 2, 7820)]),
            (0, [], []),
        ]:
            with self.subTest(quantity=quantity):
                self.client = self.client_class()
                Order.objects.all().delete()
                set_tier(self.client, "gold")
                if quantity:
                    self.client.post("/cart/add/item/", {"quantity": quantity})
                html = self.client.post("/order/", follow=True).content.decode("utf-8")  # When
                self.assertEqual(list(Order.objects.values_list("tier", "total")), orders)  # Then
                self.assertEqual(list(OrderLine.objects.values_list("unit_price", "quantity", "line_total")), order_lines)
                self.assertEqual(_text(html, "nav-cart"), "장바구니 (0)")
                cart_page = self.client.get("/cart/").content.decode("utf-8")
                self.assertEqual(_text(cart_page, "cart-empty"), "장바구니가 비어 있습니다.")

    # 기능: 장바구니에 담은 상품과 수량이 보이고, 비우면 안내가 보인다 (N2) · F-COMMON-002 · T-COMMON-002-FUNC-001
    # 경우: A 1개 · B 3개 · A 2개를 담음 · 담은 장바구니를 비움 → A 3개 · B 3개 · 「장바구니가 비어 있습니다.」
    def test_n2_cart_rows_and_empty_notice(self):
        make_product("상품 A", self.cake, price=5000, slug="a")  # Given
        make_product("상품 B", self.cake, price=2990, slug="b")
        for clear, shown, notice in [
            (False, {"a": ("상품 A", "3"), "b": ("상품 B", "3")}, ""),
            (True, {}, "장바구니가 비어 있습니다."),
        ]:
            with self.subTest(clear=clear):
                self.client = self.client_class()
                for slug, quantity in [("a", 1), ("b", 3), ("a", 2)]:
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                if clear:
                    self.client.post("/cart/clear/")
                html = self.client.get("/cart/").content.decode("utf-8")  # When
                rows = {row["slug"]: (row["name"], row["quantity"]) for row in _rows(html, "data-line")}  # Then
                self.assertEqual((rows, _text(html, "cart-empty")), (shown, notice))

    # 기능: 머리글에 장바구니 수량과 고른 회원 등급이 보인다 (N3) · F-COMMON-003 · T-COMMON-003-FUNC-001
    # 경우: 담은 것 없는 처음 화면 · 2개 + 3개 담고 골드 선택 → 장바구니 (0) · 일반 · 장바구니 (5) · 골드, 제목 「장바구니 (골드 회원)」
    def test_n3_header_count_and_tier(self):
        make_product("상품 A", self.cake, price=5000, slug="a")  # Given
        make_product("상품 B", self.cake, price=2990, slug="b")
        for cart, tier, count, selected, title in [
            ({}, None, "장바구니 (0)", "basic", "장바구니 (일반 회원)"),
            ({"a": 2, "b": 3}, "gold", "장바구니 (5)", "gold", "장바구니 (골드 회원)"),
        ]:
            with self.subTest(cart=cart):
                self.client = self.client_class()
                for slug, quantity in cart.items():
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                if tier:
                    set_tier(self.client, tier)
                html = self.client.get("/cart/").content.decode("utf-8")  # When
                heading = re.search(r"<h1>(.*?)</h1>", html, re.S).group(1)  # Then
                self.assertEqual(
                    (_text(html, "nav-cart"), re.findall(r'<option value="(\w+)"\s+selected', html),
                     " ".join(re.sub(r"<[^>]+>", "", heading).split())),
                    (count, [selected], title),
                )
