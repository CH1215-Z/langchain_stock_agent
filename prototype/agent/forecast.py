"""사용량 예측 오차 (되짚어 보기): 실제 작업 기록으로 '그날 아침에 했을 예측'과 '실제로 쓴 양'을 비교한다.

    python -m agent.forecast ../db/02_data.sql                     # 표 (기계별 전체 + 많이 쓴 규격)
    python -m agent.forecast 작업기록.csv --horizon 1 3 --out 보고서.md

방법
- 기준일 D 의 아침(그 전날까지 기록만 앎)에 예측 → D 부터 n일(달력일) 동안 실제 사용과 비교.
- n = 1 (빠른 곳 납기), 3 (싼 곳 납기). 아침 점검이 실제로 보는 기간.
- 예측 방법
  · 지금 규칙(R1): 최근 14일, 기계가 돈 날 평균 × n일   ← outlook.py 가 쓰는 것 (매일 가동한다고 봄)
  · 14일 달력일 평균 × n일
  · 14일 기계가 돈 날 평균 × (앞으로 n일 중 평일 수)   ← 주말은 안 쓴다고 봄
  · 7일 / 28일 기계가 돈 날 평균 × n일
- 지표
  · 오차율 = Σ|예측 − 실제| ÷ Σ실제
  · 치우침 = Σ(예측 − 실제) ÷ Σ실제   (+ 면 많이 잡음 = 일찍 알림, − 면 적게 잡음 = 늦게 알림)
  · 모자람 > 여유 k일 = 실제가 예측보다 '하루 평균 × k' 넘게 많았던 날의 비율 — 여유 k일로도 못 막았을 경우
    (절약형 여유 1일, 안정형 여유 2일)
- 기준일은 앞선 기록이 가동일 3일 이상 있고, n일 뒤까지 기록 기간 안인 날만.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from .usage import Job, read_any

Key = tuple[float, float, float]   # (두께, 긴 변, 짧은 변)


def norm(sheet) -> Key:
    t, w, h = sheet
    return (t, max(w, h), min(w, h))


def label(k: Key | None) -> str:
    return "전 규격" if k is None else f"{k[0]:g}T {k[1]:g}x{k[2]:g}"


METHODS = {
    "14일 가동일 평균 × n (지금 규칙)": (14, "work", "all"),
    "14일 달력일 평균 × n": (14, "calendar", "all"),
    "14일 가동일 평균 × 평일 수": (14, "work", "weekday"),
    "7일 가동일 평균 × n": (7, "work", "all"),
    "28일 가동일 평균 × n": (28, "work", "all"),
}


def daily(jobs: list[Job], machine: str, sheet: Key | None) -> tuple[Counter, Counter]:
    """(이 규격 날짜별 장수, 기계 날짜별 장수 = 가동일 판단용)."""
    real = [j for j in jobs if j.real and j.machine == machine]
    ran = Counter(j.day for j in real)
    use = Counter(j.day for j in real if sheet is None or norm(j.sheet) == sheet)
    return use, ran


def predict(use: Counter, ran: Counter, day: date, n: int, window: int, basis: str, days: str) -> tuple[float, float] | None:
    """기준일 아침의 (n일 예측, 하루 평균). 앞선 가동일이 3일 미만이면 None."""
    start = day - timedelta(days=window)
    worked = [d for d in ran if start <= d < day]
    if len(worked) < 3:
        return None
    used = sum(v for d, v in use.items() if start <= d < day)
    avg = used / (len(worked) if basis == "work" else window)
    k = n if days == "all" else sum((day + timedelta(days=i)).weekday() < 5 for i in range(n))
    return avg * k, avg


def cases(jobs: list[Job], machine: str, sheet: Key | None, n: int, method: str) -> list[dict]:
    window, basis, days = METHODS[method]
    use, ran = daily(jobs, machine, sheet)
    if not ran:
        return []
    first, last = min(ran), max(ran)
    out, d = [], first + timedelta(days=1)
    while d + timedelta(days=n - 1) <= last:
        p = predict(use, ran, d, n, window, basis, days)
        if p:
            actual = sum(use.get(d + timedelta(days=i), 0) for i in range(n))
            out.append({"기준일": d, "예측": p[0], "하루_평균": p[1], "실제": actual})
        d += timedelta(days=1)
    return out


def score(cs: list[dict], safety: tuple[int, ...] = (1, 2)) -> dict:
    if not cs:
        return {"건수": 0}
    act = sum(c["실제"] for c in cs)
    err = sum(abs(c["예측"] - c["실제"]) for c in cs)
    bias = sum(c["예측"] - c["실제"] for c in cs)
    out = {"건수": len(cs), "실제_평균": act / len(cs), "예측_평균": sum(c["예측"] for c in cs) / len(cs),
           "오차율": err / act if act else None, "치우침": bias / act if act else None}
    for k in safety:
        out[f"모자람>{k}일"] = sum(c["실제"] > c["예측"] + k * c["하루_평균"] for c in cs) / len(cs)
    return out


def pct(x) -> str:
    return "-" if x is None else f"{x * 100:+.0f}%" if x < 0 or x > 0 else "0%"


def table(jobs: list[Job], machine: str, sheet: Key | None, horizons: tuple[int, ...]) -> list[str]:
    lines = ["| n일 | 예측 방법 | 기준일 수 | 실제 평균(장) | 예측 평균(장) | 오차율 | 치우침 | 모자람 > 여유 1일 | > 여유 2일 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for n in horizons:
        for m in METHODS:
            s = score(cases(jobs, machine, sheet, n, m))
            if not s["건수"]:
                continue
            lines.append(f"| {n} | {m} | {s['건수']} | {s['실제_평균']:.1f} | {s['예측_평균']:.1f} | "
                         f"{s['오차율'] * 100:.0f}% | {pct(s['치우침'])} | {s['모자람>1일'] * 100:.0f}% | {s['모자람>2일'] * 100:.0f}% |")
    return lines


def report(jobs: list[Job], source: str, horizons=(1, 3), top: int = 2, min_days: int = 7) -> str:
    real = [j for j in jobs if j.real]
    out = [f"# 사용량 예측 오차 (되짚어 보기)", "",
           f"- 기록: `{source}` — 실제 {len(real)}장 (시뮬레이션·시험 {len(jobs) - len(real)}줄 뺌), 같은 기계 번호 합침",
           "- 방법·지표: `prototype/agent/forecast.py` 맨 위 설명. 치우침 + 는 많이 잡음(일찍 알림), − 는 적게 잡음(늦게 알림)",
           "- 모자람 > 여유 k일: 실제가 예측보다 '하루 평균 × k일' 넘게 많았던 기준일 비율 (절약형 여유 1일, 안정형 2일로도 못 막았을 경우)", ""]
    for m in sorted({j.machine for j in real}):
        ran = {j.day for j in real if j.machine == m}
        if len(ran) < min_days:
            continue
        mine = [j for j in real if j.machine == m]
        out += [f"## 기계 {m}", "",
                f"- 기록 {min(ran)} ~ {max(ran)}, 가동 {len(ran)}일, {len(mine)}장. 날마다 "
                + ", ".join(f"{d:%m/%d}({'월화수목금토일'[d.weekday()]}) {n}" for d, n in sorted(Counter(j.day for j in mine).items())), ""]
        sizes = [k for k, _ in Counter(norm(j.sheet) for j in mine).most_common(top)]
        for k in [None, *sizes]:
            out += [f"### {label(k)}", "", *table(jobs, m, k, horizons), ""]
    return "\n".join(out)


def main():
    from .console import setup_console
    setup_console()
    ap = argparse.ArgumentParser(description="사용량 예측 오차 (되짚어 보기)")
    ap.add_argument("log", help="작업 기록 csv/xlsx 또는 db/02_data.sql")
    ap.add_argument("--horizon", type=int, nargs="+", default=[1, 3], help="n일 (기본 1 3)")
    ap.add_argument("--top", type=int, default=2, help="기계마다 많이 쓴 규격 몇 개 (기본 2)")
    ap.add_argument("--out", help="보고서를 이 md 파일로도 저장")
    a = ap.parse_args()
    text = report(read_any(Path(a.log)), Path(a.log).name, tuple(a.horizon), a.top)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", "utf-8")


if __name__ == "__main__":
    sys.exit(main())
