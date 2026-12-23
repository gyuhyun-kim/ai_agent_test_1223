"""문제 1 ID 검사와 검사기(catalog/tests/ids.py)의 자체 테스트 — 잡아야 하는 경우와 통과해야 하는 경우."""

from django.test import SimpleTestCase

from catalog.tests import ids

NAME = "test_r4_x"
FEATURE = "# 기능: 재고 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-001"
CASE = "# 경우: 재고 0개 → 「품절」"
ENTRY = "T-CATALOG-004-FUNC-001 → test_r4_x (재고 0개 → 「품절」)"


def make_tests(*comments, name=NAME):
    body = "".join(f"    {line}\n" for line in comments)
    return ids.parse_source("catalog.tests.test_1_features", f"class T:\n{body}    def {name}(self):\n        pass\n")


def make_rows(entry=ENTRY, title="재고", number="R4", feature="F-CATALOG-004"):
    return ids.read_map(f"| {feature} | {title} | 코드 | {entry} | {number} |\n")


class IdTest(SimpleTestCase):
    # ID 형식 · 중복이 없고, 매핑과 테스트 주석 · 함수 이름이 어긋나지 않는다
    def test_map_matches_tests(self):
        errors = ids.map_errors(ids.read_map(), ids.read_tests())
        self.assertEqual(errors, [], "\n".join(errors))

    # 문제 1의 테스트는 모두 매핑에 있고 「기능」 · 「경우」 두 줄이 있다
    def test_problem_1_tests_have_ids(self):
        errors = ids.problem_errors(1, ids.read_map(), ids.read_tests())
        self.assertEqual(errors, [], "\n".join(errors))


class CheckerTest(SimpleTestCase):
    def assert_caught(self, expected, rows, tests):
        errors = "\n".join(ids.map_errors(rows, tests))
        self.assertIn(expected, errors)

    # 통과: 세 곳이 맞으면 오류가 없다
    def test_matching_passes(self):
        tests = make_tests(FEATURE, CASE)
        self.assertEqual(ids.map_errors(make_rows(), tests), [])
        self.assertEqual(ids.problem_errors(1, make_rows(), tests), [])

    # 통과: 번호가 없는 공통 테스트, 테스트 칸이 빈 행
    def test_no_number_and_empty_row_pass(self):
        tests = make_tests(FEATURE.replace(" (R4)", ""), CASE)
        self.assertEqual(ids.map_errors(make_rows(number=ids.NO_NUMBER), tests), [])
        self.assertEqual(ids.map_errors(make_rows(entry=""), {}), [])

    # 잡음: 「경우」 줄이 없다
    def test_missing_case_line(self):
        tests = make_tests(FEATURE)
        self.assert_caught("「# 기능:」 줄이 없거나", make_rows(), tests)
        self.assert_caught("「# 경우: 입력 → 정답」 줄이 없음", make_rows(), tests)
        self.assertNotEqual(ids.problem_errors(1, make_rows(), tests), [])

    # 잡음: 주석 ID · 기능 이름 · 검증 기준 번호 · 경우가 매핑과 다르다
    def test_comment_differs_from_map(self):
        for expected, feature, case in [
            ("테스트 ID 어긋남", FEATURE.replace("FUNC-001", "FUNC-002"), CASE),
            ("기능 ID 어긋남", FEATURE.replace("F-CATALOG-004", "F-CATALOG-005"), CASE),
            ("기능 이름 어긋남", FEATURE.replace("재고", "별점"), CASE),
            ("검증 기준 번호 어긋남", FEATURE.replace("R4", "R5"), CASE),
            ("경우 어긋남", FEATURE, CASE.replace("0개", "1개")),
        ]:
            with self.subTest(expected):
                self.assert_caught(expected, make_rows(), make_tests(feature, case))

    # 잡음: 함수 이름이 바뀌었거나 테스트가 매핑에 없다
    def test_name_and_listing(self):
        renamed = make_tests(FEATURE, CASE, name="test_r4_renamed")
        self.assert_caught("test_r4_x인 테스트가 0개", make_rows(), renamed)
        self.assert_caught("매핑에 없는 테스트", make_rows(), renamed)
        self.assertNotEqual(ids.problem_errors(1, make_rows(), renamed), [])

    # 잡음: ID 형식 · 중복 · 다른 기능의 테스트 ID · 읽을 수 없는 테스트 칸
    def test_bad_ids_and_cells(self):
        tests = make_tests(FEATURE, CASE)
        self.assert_caught("기능 ID 중복", make_rows() + make_rows(entry=""), tests)
        self.assert_caught("기능 ID 형식", make_rows(feature="F-STOCK-4"), tests)
        self.assert_caught("테스트 ID가 아님", make_rows(feature="F-PICKUP-001"), tests)
        self.assert_caught("읽을 수 없음", make_rows(entry="T-CATALOG-004-FUNC-001 → test_r4_x"), tests)
