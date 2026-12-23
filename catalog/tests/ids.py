"""ID 검사의 공통 로직 — 테스트 주석 ↔ 매핑(notes/FEATURE_MAP.md) ↔ 함수 이름이 어긋나는 곳을 찾는다.

규칙은 CLAUDE.md 「이름 규칙」의 「고유 ID」에 있다. 테스트 파일은 불러오지 않고 글자로 읽는다(ast).
테스트 바로 위 두 줄과 매핑의 테스트 칸은 다음 꼴이다.

    # 기능: 기능 이름 (R4) · F-… · T-…
    # 경우: 입력 → 정답

    T-… → test_… (입력 → 정답)        여러 개면 <br>로 잇는다
"""

import ast
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAP_FILE = ROOT / "notes" / "FEATURE_MAP.md"
APPS = ("catalog", "reservations")
NO_NUMBER = "—"  # 검증 기준에 번호가 없는 기능(공통 테스트)

_DOMAIN = r"(?:CATALOG|PRICING|PICKUP|COMMON)"
FEATURE_ID = re.compile(rf"F-{_DOMAIN}-(?!000)\d{{3}}")
TEST_ID = re.compile(rf"T-{_DOMAIN}-(?!000)\d{{3}}-(?:FUNC|REG|INT|PERF)-(?!000)\d{{3}}")
FEATURE_LINE = re.compile(
    r"# 기능: (?P<title>.+?)(?: \((?P<number>[A-Z]+\d*)\))? · (?P<feature>F-[\w-]+) · (?P<test>T-[\w-]+)"
)
CASE_LINE = re.compile(r"# 경우: (?P<case>.+ → .+)")
ENTRY = re.compile(r"(?P<test>T-[\w-]+) → (?P<name>test_\w+) \((?P<case>.+ → .+)\)")


def read_map(text=None):
    """매핑 표의 기능 행 목록. 테스트 칸에서 읽지 못한 조각은 bad에 담는다."""
    if text is None:
        text = MAP_FILE.read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("| F-"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        row = {"feature": cells[0], "title": "", "number": "", "tests": [], "bad": []}
        if len(cells) != 5:
            row["bad"].append(line)
        else:
            row["title"], row["number"] = cells[1], cells[4]
            for part in filter(None, (p.strip() for p in cells[3].split("<br>"))):
                match = ENTRY.fullmatch(part)
                if match:
                    row["tests"].append((match["test"], match["name"], match["case"]))
                else:
                    row["bad"].append(part)
        rows.append(row)
    return rows


def parse_source(module, source):
    """테스트 파일 글자 → {라벨: 바로 위 두 주석 줄에서 읽은 것}. 줄이 없거나 꼴이 다르면 None."""
    lines = source.splitlines()
    found = {}
    for cls in (n for n in ast.parse(source).body if isinstance(n, ast.ClassDef)):
        for node in cls.body:
            if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
                continue
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            above = [line.strip() for line in lines[max(start - 3, 0):start - 1]]
            above = [""] * (2 - len(above)) + above
            feature = FEATURE_LINE.fullmatch(above[0])
            case = CASE_LINE.fullmatch(above[1])
            found[f"{module}.{cls.name}.{node.name}"] = {
                "feature": feature.groupdict() if feature else None,
                "case": case["case"] if case else None,
            }
    return found


def read_tests():
    found = {}
    for app in APPS:
        for file in sorted((ROOT / app / "tests").glob("test*.py")):
            found.update(parse_source(f"{app}.tests.{file.stem}", file.read_text(encoding="utf-8")))
    return found


def map_errors(rows, tests):
    """매핑 전체: 형식 · 중복 · 없는 테스트 · 주석과의 어긋남. 테스트 칸이 빈 행은 건너뛴다."""
    errors = []
    entries = [entry for row in rows for entry in row["tests"]]
    for kind, values in (("기능 ID", [r["feature"] for r in rows]), ("테스트 ID", [e[0] for e in entries]),
                         ("테스트 이름", [e[1] for e in entries])):
        errors += [f"{kind} 중복: {v}" for v, n in Counter(values).items() if n > 1]

    by_name = {}
    for label in tests:
        by_name.setdefault(label.rsplit(".", 1)[1], []).append(label)

    listed = set()
    for row in rows:
        feature = row["feature"]
        if not FEATURE_ID.fullmatch(feature):
            errors.append(f"기능 ID 형식: {feature}")
        errors += [f"{feature}: 테스트 칸을 「T-… → test_… (입력 → 정답)」으로 읽을 수 없음 — {bad}" for bad in row["bad"]]
        for test_id, name, case in row["tests"]:
            if not TEST_ID.fullmatch(test_id):
                errors.append(f"테스트 ID 형식: {test_id}")
            elif not test_id.startswith(f"T-{feature[2:]}-"):
                errors.append(f"{test_id}: 기능 {feature}의 테스트 ID가 아님")
            labels = by_name.get(name, [])
            if len(labels) != 1:
                errors.append(f"{test_id}: 이름이 {name}인 테스트가 {len(labels)}개(1개여야 함)")
                continue
            listed.add(labels[0])
            comment, comment_case = tests[labels[0]]["feature"], tests[labels[0]]["case"]
            if comment is None:
                errors.append(f"{name}: 「# 기능:」 줄이 없거나 꼴이 다름")
            else:
                for what, in_map, in_file in (
                    ("기능 이름", row["title"], comment["title"]),
                    ("검증 기준 번호", row["number"], comment["number"] or NO_NUMBER),
                    ("기능 ID", feature, comment["feature"]),
                    ("테스트 ID", test_id, comment["test"]),
                ):
                    if in_map != in_file:
                        errors.append(f"{name}: {what} 어긋남 — 매핑 「{in_map}」 / 주석 「{in_file}」")
            if comment_case is None:
                errors.append(f"{name}: 「# 경우: 입력 → 정답」 줄이 없음")
            elif comment_case != case:
                errors.append(f"{name}: 경우 어긋남 — 매핑 「{case}」 / 주석 「{comment_case}」")

    errors += [f"ID 주석은 있는데 매핑에 없는 테스트: {label}"
               for label, info in tests.items() if info["feature"] and label not in listed]
    return errors


def problem_errors(problem, rows, tests):
    """문제 N의 회귀 · 재현 테스트(문제 1은 공통 테스트 test_smoke 포함)는 모두 매핑에 있고 두 줄이 있어야 한다."""
    modules = {f"test_{problem}_features", f"test_{problem}_problem"}
    if problem == 1:
        modules.add("test_smoke")
    listed = {name for row in rows for _, name, _ in row["tests"]}
    errors = []
    for label, info in tests.items():
        if label.split(".")[2] not in modules:
            continue
        if label.rsplit(".", 1)[1] not in listed:
            errors.append(f"매핑에 없는 테스트: {label}")
        if not info["feature"] or not info["case"]:
            errors.append(f"「# 기능:」 · 「# 경우:」 두 줄이 없음: {label}")
    return errors
