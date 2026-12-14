"""① 사용량 계산 시험(키 없이): python tests/test_usage.py  또는  pytest tests"""
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dataclasses import replace  # noqa: E402

from agent.usage import (CALENDAR, Job, load_aliases, rate_for, read_job_log, same_machine, summary,  # noqa: E402
                         usage_from_profile, usage_rate)

SAMPLE = ROOT / "samples" / "작업기록_예시.csv"
DB_DATA = ROOT.parent / "db" / "02_data.sql"
SHEET5, SHEET8, REMNANT = (5.0, 2440.0, 3660.0), (8.0, 2440.0, 3660.0), (5.0, 450.0, 400.0)


def write(text: str, suffix=".csv", encoding="utf-8") -> Path:
    f = tempfile.NamedTemporaryFile("wb", suffix=suffix, delete=False)
    f.write(text.encode(encoding))
    f.close()
    return Path(f.name)


def test_sample_excludes_simulation_and_test_mode():
    jobs = read_job_log(SAMPLE)
    assert len(jobs) == 53 and sum(j.real for j in jobs) == 49                     # 시뮬레이션 3 + 시험 1 뺌
    r = usage_rate(jobs)
    assert r[("기계1", SHEET5)]["기간_사용"] == 27 and r[("기계1", SHEET5)]["기간_일수"] == 10
    assert round(r[("기계1", SHEET5)]["하루_평균"], 2) == 2.70
    assert r[("기계1", SHEET8)]["기간_사용"] == 2                                     # 12/09 시험 모드 8T 는 안 셈


def test_profile_settings_change_result():
    jobs = read_job_log(SAMPLE)
    assert ("기계1", REMNANT) in usage_from_profile(jobs, {})                        # 기본: 잔재도 셈 (db 뷰와 같음)
    r = usage_from_profile(jobs, {"잔재_짧은변_mm": 1000, "사용량_기준": CALENDAR})
    assert ("기계1", REMNANT) not in r                                               # 잔재 뺌
    assert r[("기계1", SHEET5)]["기간_일수"] == 14 and round(r[("기계1", SHEET5)]["하루_평균"], 2) == 1.93
    assert usage_from_profile(jobs, {"사용량_기간_일": 7})[("기계1", SHEET5)]["기간_사용"] < 27
    assert "하루 평균" in summary(jobs)


def test_window_is_last_n_days_including_last_day():
    log = "start,simulation,glass_x,glass_y,thickness\n" + "".join(
        f"2026-12-{d:02d},0,2440,3660,5\n" for d in (1, 2, 15))                      # 12/15 기준 14일 → 12/02~12/15
    r = usage_rate(read_job_log(write(log), machine="m"), window_days=14)
    assert r[("m", SHEET5)]["기간_사용"] == 2 and r[("m", SHEET5)]["기간_일수"] == 2


def test_reads_xlsx_cp949_and_reports_bad_rows():
    from openpyxl import Workbook
    wb, p = Workbook(), Path(tempfile.mkstemp(suffix=".xlsx")[1])
    wb.active.append(["No", "start", "simulation", "glass_x", "glass_y", "thickness"])
    wb.active.append([1, date(2026, 12, 10), 0, 2440, 3660, 5])
    wb.active.append([None] * 6)                                                     # 빈 줄 건너뜀
    wb.save(p)
    assert [j.sheet for j in read_job_log(p)] == [SHEET5]
    cp = write("start,simulation,glass_x,glass_y,thickness,비고\n261210,0,2440,3660,5,원판\n", encoding="cp949")
    assert read_job_log(cp)[0].day == date(2026, 12, 10)
    try:
        read_job_log(write("start,simulation,glass_x,glass_y,thickness\n2026-12-10,0,,3660,5\n"))
        raise AssertionError("빈 치수를 통과시킴")
    except ValueError as e:
        assert "2행" in str(e)
    try:
        read_job_log(write("start,glass_x,glass_y\n2026-12-10,1,1\n"))
        raise AssertionError("필수 칸 없음을 통과시킴")
    except ValueError as e:
        assert "simulation" in str(e) and "thickness" in str(e)


def test_same_machine_after_reinstall():
    assert same_machine("가", {"가": "나", "나": "다"}) == "다"                         # 두 번 바뀌어도 지금 번호로
    assert same_machine("가", {"가": "나", "나": "가"}) in ("가", "나")                 # 표가 잘못 돌아도 멈춤
    log = ("start,machine,simulation,glass_x,glass_y,thickness\n"
           "2026-12-01,옛번호,0,2440,3660,5\n2026-12-02,새번호,0,2440,3660,5\n")
    jobs = read_job_log(write(log), aliases={"옛번호": "새번호"})
    assert {j.machine for j in jobs} == {"새번호"}
    assert usage_rate(jobs)[("새번호", SHEET5)]["기간_사용"] == 2
    assert {j.machine for j in read_job_log(write(log), aliases={})} == {"옛번호", "새번호"}   # 표 없으면 따로
    assert load_aliases()["cuttingpro-722c82a2"] == "cuttingpro-987eecaf"             # data/machines.json
    assert "cuttingpro-3cdfd62a" not in load_aliases()                                # 다른 공장은 안 합침


def test_matches_db_view():
    """db/02_data.sql 의 실제 작업 기록으로 V_USAGE_RATE(db/tools/check.py -v) 와 같은 숫자가 나오는지."""
    if not DB_DATA.exists():                                                         # 공개 전에 뺄 수도 있는 파일
        print("  (db/02_data.sql 없음 — 건너뜀)")
        return
    sql = DB_DATA.read_text("utf-8")
    types = {int(i): (float(t), float(w), float(h)) for i, t, w, h in
             re.findall(r"INSERT INTO SHEET_TYPE .*?VALUES \((\d+), ([\d.]+), (\d+), (\d+)\)", sql)}
    jobs = [Job(date.fromisoformat(d), m, types[int(s)], sim == "1", tm == "1") for m, s, d, sim, tm in
            re.findall(r"INSERT INTO JOB_LOG .*?VALUES \(\d+, '([^']+)', (\d+), TO_DATE\('(\d{4}-\d\d-\d\d)[^)]*\), "
                       r".*, (\d), (\d)\);", sql)]
    assert len(jobs) == 589 and sum(j.real for j in jobs) == 455
    r = usage_rate(jobs, "cuttingpro-987eecaf")
    expect = {2134: (55, 6.11), 1829: (34, 3.78), 1981: (32, 3.56), 2286: (24, 2.67)}
    for h, (used, avg) in expect.items():
        got = r[("cuttingpro-987eecaf", (5.0, 3353.0, float(h)))]
        assert (got["기간_사용"], got["기간_일수"], round(got["하루_평균"], 2)) == (used, 9, avg), (h, got)
    # 재설치로 번호가 바뀐 같은 기계를 합치면: 전체 251장/17일, 최근 14일 숫자는 그대로 (옛 번호는 11/23까지)
    aliases = load_aliases()
    merged = [replace(j, machine=same_machine(j.machine, aliases)) for j in jobs]
    m = "cuttingpro-987eecaf"
    real = [j for j in merged if j.real and j.machine == m]
    assert (len(real), len({j.day for j in real})) == (251, 17)
    assert usage_rate(merged, m) == r
    # ③ 아침 점검이 쓰는 한 규격 사용량: B 시연의 55장/9일과 같음 (가로·세로 바뀐 기록도 같은 규격)
    one = rate_for(merged, {}, 5, 2134, 3353, m)
    assert one["기계"][m]["기간_사용"] == 55 and round(one["하루_평균"], 2) == 6.11


def test_rate_for_merges_orientation():
    log = ("start,machine,simulation,glass_x,glass_y,thickness\n"
           "2026-12-01,가,0,3353,2134,5\n2026-12-01,가,0,2134,3353,5\n2026-12-02,가,0,3353,2134,5\n"
           "2026-12-02,가,1,3353,2134,5\n2026-12-02,다른공장,0,3353,2134,5\n")
    jobs = read_job_log(write(log), aliases={})
    assert rate_for(jobs, {}, 5, 3353, 2134, "가") == {"하루_평균": 1.5, "기계": {"가": {"기간_사용": 3, "기간_일수": 2,
                                                                                    "마지막_날": "2026-12-02"}}}
    assert rate_for(jobs, {}, 5, 3353, 2134)["하루_평균"] == 2.5                       # 기계를 안 주면 모두 더함
    assert rate_for(jobs, {}, 8, 3353, 2134) is None


TESTS = [test_sample_excludes_simulation_and_test_mode, test_profile_settings_change_result,
         test_window_is_last_n_days_including_last_day, test_reads_xlsx_cp949_and_reports_bad_rows, test_same_machine_after_reinstall,
         test_matches_db_view, test_rate_for_merges_orientation]

if __name__ == "__main__":
    for t in TESTS:
        t()
    print("usage ok")
