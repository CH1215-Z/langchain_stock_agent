"""사용량 예측 오차(되짚어 보기) 시험(키 없이): python tests/test_forecast.py  또는  pytest tests"""
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import forecast as fc  # noqa: E402
from agent.usage import Job, read_any  # noqa: E402

DB_DATA = ROOT.parent / "db" / "02_data.sql"
NOW_RULE = "14일 가동일 평균 × n (지금 규칙)"
WEEKDAY = "14일 가동일 평균 × 평일 수"


def weekdays_only(per_day=10, days=28, start=date(2026, 11, 2)):   # 11/2 = 월요일
    return [Job(start + timedelta(days=i), "m", (5.0, 3353.0, 2134.0), False, False)
            for i in range(days) if (start + timedelta(days=i)).weekday() < 5 for _ in range(per_day)]


def test_weekday_factory():
    jobs = weekdays_only()
    s = fc.score(fc.cases(jobs, "m", None, 3, WEEKDAY))
    assert s["오차율"] == 0 and s["모자람>1일"] == 0                          # 평일만 일정하게 쓰면 평일 수 방식은 딱 맞음
    now = fc.score(fc.cases(jobs, "m", None, 3, NOW_RULE))
    assert now["치우침"] > 0 and now["모자람>1일"] == 0                       # 지금 규칙은 주말도 쓴다고 봐서 많이 잡음(안전 쪽)


def test_prediction_uses_only_past_and_needs_history():
    jobs = weekdays_only()
    cs = fc.cases(jobs, "m", None, 1, NOW_RULE)
    assert min(c["기준일"] for c in cs) == date(2026, 11, 5)                  # 앞선 가동일 3일(월~수)부터
    assert all(c["하루_평균"] == 10 for c in cs)                              # 그날 기록은 예측에 안 씀
    more = jobs + [Job(date(2026, 11, 20), "m", (5.0, 3353.0, 2134.0), False, False)] * 30
    c = next(c for c in fc.cases(more, "m", None, 1, NOW_RULE) if c["기준일"] == date(2026, 11, 20))
    assert (c["예측"], c["실제"]) == (10, 40)


def test_simulation_rows_and_sheet_filter():
    jobs = weekdays_only() + [Job(date(2026, 11, 10), "m", (5.0, 3353.0, 2134.0), True, False)] * 50
    assert fc.score(fc.cases(jobs, "m", None, 1, WEEKDAY))["오차율"] == 0          # 시뮬레이션은 뺌
    other = [Job(date(2026, 11, 10), "m", (8.0, 2134.0, 3353.0), False, False)] * 5
    assert fc.score(fc.cases(jobs + other, "m", (5.0, 3353.0, 2134.0), 1, WEEKDAY))["오차율"] == 0
    assert fc.norm((8.0, 2134.0, 3353.0)) == (8.0, 3353.0, 2134.0)


def test_real_db_report():
    if not DB_DATA.exists():
        print("  (db/02_data.sql 없음 — 건너뜀)")
        return
    jobs = read_any(DB_DATA)
    assert len(jobs) == 589 and sum(j.real for j in jobs) == 455
    text = fc.report(jobs, "02_data.sql")
    assert "## 기계 cuttingpro-987eecaf" in text and "### 5T 3353x2134" in text
    assert "cuttingpro-18248c4a" not in text                                  # 가동 7일 미만 기계는 뺌
    s = fc.score(fc.cases(jobs, "cuttingpro-987eecaf", None, 3, NOW_RULE))
    assert s["건수"] == 20 and s["치우침"] > 0                                 # 전 규격: 지금 규칙은 많이 잡음


TESTS = [test_weekday_factory, test_prediction_uses_only_past_and_needs_history, test_simulation_rows_and_sheet_filter,
         test_real_db_report]

if __name__ == "__main__":
    for t in TESTS:
        t()
    print("forecast ok")
