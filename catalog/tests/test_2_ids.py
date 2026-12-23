"""문제 2 ID 검사 — 고유 ID와 매핑(notes/FEATURE_MAP.md), 테스트 주석이 서로 맞는지 본다."""

from django.test import SimpleTestCase

from catalog.tests import ids


class IdTest(SimpleTestCase):
    # ID 형식 · 중복이 없고, 매핑과 테스트 주석이 어긋나지 않는다
    def test_map_matches_tests(self):
        errors = ids.map_errors(ids.read_map(), ids.read_tests())
        self.assertEqual(errors, [], "\n".join(errors))

    # 문제 2의 테스트는 모두 주석에 ID가 있고 매핑에 적혀 있다
    def test_problem_2_tests_have_ids(self):
        errors = ids.problem_errors(2, ids.read_map(), ids.read_tests())
        self.assertEqual(errors, [], "\n".join(errors))
