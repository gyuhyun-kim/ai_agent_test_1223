"""문제 2 재현 테스트 — 골드 회원 금액이 화면마다 다르다(harness/CONTRACT-2.md). 고치기 전에는 실패가 정상이다.

정답은 업무 규칙(docs/rules-2.md P2 · P3 · P4, 제약 1 · 2)으로 정한 값이다.
"""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import follow_report, source_report


class MemberPriceProblemTest(TestCase):
    # 기능: 장바구니 단가도 상세 화면의 회원가와 같다 (C1) · F-PRICING-005 · T-PRICING-005-REG-001
    # 경우: 골드, 정가 4,350원 2개 → 상세 · 장바구니 단가 「3,910원」, 장바구니 합계 · 주문 금액 「7,820원」
    def test_c1_cart_price_same_as_detail(self):
        with self.subTest(price=4350):
            make_product("호두 깜빠뉴", make_category(), price=4350, slug="walnut-campagne")  # Given
            seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")  # When
            shown = (seen["detail"], seen["cart_unit"], seen["cart_total"], seen["order_total"])  # Then
            self.assertEqual(shown, ("3,910원", "3,910원", "7,820원", "7,820원"))

    # 기능: 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다 (G1) · F-PRICING-006 · T-PRICING-006-REG-001
    # 경우: 골드, 할인율 15%, 정가 4,350원 2개 → 목록 · 상세 · 장바구니 · 주문 「3,690원」, 배너 「골드 회원 15% 할인」
    def test_g1_all_screens_follow_rate_setting(self):
        with self.subTest(rate=15), override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            make_product("호두 깜빠뉴", make_category(), price=4350, slug="walnut-campagne")  # Given
            report = follow_report(screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold"))  # When
            wrong = ", ".join(f"{name} {value}" for name, (ok, value) in report.items() if not ok)  # Then
            self.assertEqual(wrong, "", f"15%를 따르지 않는 화면: {wrong}")

    # 기능: 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다 (G2) · F-PRICING-007 · T-PRICING-007-REG-001
    # 경우: catalog의 .py와 templates의 .html → 설정 참조 1곳, 하드코딩 0곳
    def test_g2_rate_read_once_and_not_hardcoded(self):
        with self.subTest(code="catalog/*.py · templates/*.html"):
            expected = (1, 0)  # Given
            found = source_report()  # When
            counts = (len(found["setting_reads"]), len(found["literals"]))  # Then
            self.assertEqual(counts, expected, f"설정 참조 {counts[0]}곳 · 하드코딩 {counts[1]}곳")
