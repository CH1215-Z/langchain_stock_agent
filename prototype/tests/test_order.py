"""④ 주문서 읽기(csv·xlsx)·입력 확인·원판 수 어림 시험(키 없이): python tests/test_order.py  또는  pytest tests"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import shop  # noqa: E402

SAMPLES = ROOT / "samples"
DEMO_XLSX = ROOT.parent / "demo" / "주문서예제_변환후.xlsx"
HEAD = "수량,폭,높이,두께,고객,주문,재질,비고,랙,조각번호\n"


def write(text: str, suffix=".csv", encoding="utf-8") -> Path:
    f = tempfile.NamedTemporaryFile("wb", suffix=suffix, delete=False)
    f.write(text.encode(encoding))
    f.close()
    return Path(f.name)


def test_xlsx_sample_reports_rows_to_check():
    rows, problems, sheet = shop.read_order_checked(SAMPLES / "세움빌라_C.xlsx")
    assert sheet == "주문"                                             # 활성 시트, 제목 줄 아래 칸 이름도 찾음
    assert [(r.qty, r.w, r.h, r.t) for r in rows] == [(4, 800, 1200, 5), (2, 1000, 1500, 5), (1, 700, 900, 5), (2, 500, 500, None)]
    assert [(p["행"], p["처리"]) for p in problems] == [(6, "건너뜀"), (8, "원판 계산에서 빠짐"), (10, "건너뜀")]
    assert shop.order_id(rows, SAMPLES / "세움빌라_C.xlsx") == "SW-3"


def test_same_order_csv_and_xlsx_same_fingerprint():
    from openpyxl import Workbook
    csv_rows = shop.read_order(SAMPLES / "한빛아파트_A.csv")
    wb = Workbook()
    for line in (SAMPLES / "한빛아파트_A.csv").read_text("utf-8-sig").splitlines():
        wb.active.append([float(c) if c.replace(".", "").isdigit() else c for c in line.split(",")])
    p = Path(tempfile.mkdtemp()) / "같은주문.xlsx"
    wb.save(p)
    assert shop.fingerprint(shop.read_order(p)) == shop.fingerprint(csv_rows)   # 형식만 다르면 중복(침묵)


def test_demo_converted_xlsx():
    if not DEMO_XLSX.exists():
        print("  (demo 변환 후 xlsx 없음 — 건너뜀)")
        return
    rows, problems, sheet = shop.read_order_checked(DEMO_XLSX)
    assert sheet == "주문" and not problems
    assert sum(r.qty for r in rows) == 16 and {r.t for r in rows} == {5.0}
    pieces = [(r.w, r.h) for r in rows for _ in range(r.qty)]
    assert shop.sheets_needed(pieces, 3048, 2438) == 3                 # 한 장에 6개씩 → 3장 (예전 어림은 4장)


def test_csv_rules_and_errors():
    rows, problems, _ = shop.read_order_checked(write(HEAD + "2.5,600,800,5\n,600,800,8\n3,0,800,5\n", encoding="cp949"))
    assert [(r.qty, r.t) for r in rows] == [(1, 5.0), (1, 8.0)]       # 수량 이상·빈 칸은 1장 (Cutting Pro 규칙)
    assert [p["행"] for p in problems] == [2, 4]
    for text, why in (("이름,메모\n가,나\n", "폭·높이 칸 이름이 없습니다"), (HEAD + ",,,\n", "가져올 줄이 없습니다")):
        try:
            shop.read_order(write(text))
            raise AssertionError("오류가 나야 함")
        except ValueError as e:
            assert why in str(e)
    try:
        shop.read_order(write("x", suffix=".xls"))
        raise AssertionError("오류가 나야 함")
    except ValueError as e:
        assert ".xlsx 로 다시 저장" in str(e)


def test_gate_reports_unreadable_file():
    d = Path(tempfile.mkdtemp())
    (d / "깨진.csv").write_text("이름,메모\n가,나\n", "utf-8")
    g = shop.gate({"종류": "주문", "파일": "깨진.csv"}, shop.State(d / "state.json"), d, d / "stock.csv", 0)
    assert g["깨움"] is False and g["판정"] == "읽기 실패" and "폭·높이" in g["사유"]


def test_sheets_needed_one_estimate():
    assert shop.sheets_needed([], 2440, 3660) == 0
    assert shop.sheets_needed([(1500, 2200)] * 20 + [(700, 700)] * 4, 2440, 3660) == 11   # 눕히면 한 장에 2개
    assert shop.sheets_needed([(1500, 2200)] * 20, 2440, 3660, rotate=False) == 20        # 무늬 방향 때문에 못 돌리면
    assert shop.sheets_needed([(600, 800)] * 4, 1220, 1640, trim=10) == 1
    assert shop.sheets_needed([(600, 800)] * 4, 1220, 1640, trim=10, gap=3) == 2           # 간격 3mm면 두 개씩 안 들어감
    try:
        shop.sheets_needed([(3000, 3000)], 2440, 3660)
        raise AssertionError("오류가 나야 함")
    except ValueError as e:
        assert "안 들어갑니다" in str(e)


TESTS = [test_xlsx_sample_reports_rows_to_check, test_same_order_csv_and_xlsx_same_fingerprint, test_demo_converted_xlsx,
         test_csv_rules_and_errors, test_gate_reports_unreadable_file, test_sheets_needed_one_estimate]

if __name__ == "__main__":
    for t in TESTS:
        t()
    print("order ok")
