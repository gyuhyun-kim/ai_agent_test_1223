"""문제 1 재현 테스트 — 고치기 전에는 실패가 정상이고, 고친 뒤 통과해야 한다(harness/CONTRACT-1.md)."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_category, make_products, make_store


class QueryCountTest(TestCase):
    def count_queries(self):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get("/products/")
        self.assertEqual(response.status_code, 200)
        return len(captured.captured_queries)

    # 기능: 목록을 여는 쿼리 수가 상품 수와 무관하다 (G1) · F-CATALOG-012 · T-CATALOG-012-REG-001
    # 경우: 상품 5개, 이어서 25개로 /products/ 열기 → 쿼리 수가 같고 8개 이하
    def test_g1_query_count_does_not_grow(self):
        category = make_category("대량", "bulk", display_order=1)
        stores = [make_store(), make_store(), make_store(is_open=False)]

        make_products(5, category, stores)
        small = self.count_queries()
        make_products(20, category, stores)
        large = self.count_queries()

        message = f"상품 5개 → 쿼리 {small}개, 상품 25개 → 쿼리 {large}개({large - small}개 증가)"
        self.assertEqual(large, small, message)
        self.assertLessEqual(large, 8, message)
