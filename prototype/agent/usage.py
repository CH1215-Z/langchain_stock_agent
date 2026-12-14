"""① 실제 사용량 계산: Cutting Pro 작업 기록 → 원판 종류별 하루 사용량.

계산은 db/03_views.sql 의 V_DAILY_USAGE → V_USAGE_RATE 와 같다.
- 작업 기록 한 줄 = 원판 한 장
- 시뮬레이션·시험 모드 줄은 원판을 쓰지 않으므로 뺀다 (12/10 사용자 확인)
- 기간: 기계별 마지막 기록일부터 거꾸로 N일 (마지막 날 포함)
- 하루 평균 = 기간 안 사용 장수 ÷ 기간 안 기계가 돈 날 수 (기준 "기계가 돈 날")
                                  ÷ N             (기준 "달력일")

- 재설치로 번호만 바뀐 기계는 data/machines.json 의 "같은_기계" 표로 하나로 합친다

기간(N), 기준, 잔재 기준은 판단 규칙(R1, R8)이라 기획(A)이 정한다 → profile 의 값으로만 바꾼다.
기본값은 지금 db 뷰와 같은 동작(14일, 기계가 돈 날, 잔재 안 뺌).

    python -m agent.usage samples/작업기록_예시.csv           # 표로 보기 (data/machines.json 이 있으면 기계 번호 합침)
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .io import flag, measure, read_table, to_day

LOG_COLUMNS = ("start", "simulation", "glass_x", "glass_y", "thickness")
WORK_DAY, CALENDAR = "기계가 돈 날", "달력일"
DEFAULTS = {"사용량_기간_일": 14, "사용량_기준": WORK_DAY, "잔재_짧은변_mm": 0}

MACHINES = Path(__file__).resolve().parents[1] / "data" / "machines.json"

Sheet = tuple[float, float, float]   # (두께, 폭, 높이) — 작업 기록의 thickness, glass_x, glass_y 그대로


@dataclass(frozen=True)
class Job:
    day: date
    machine: str
    sheet: Sheet
    simulation: bool
    test_mode: bool

    @property
    def real(self) -> bool:
        """실제로 원판을 쓴 작업인가 (시뮬레이션·시험 모드 아님)."""
        return not (self.simulation or self.test_mode)


def load_aliases(path: Path = MACHINES) -> dict[str, str]:
    """옛 기계 번호 → 지금 번호 (data/machines.json 의 "같은_기계"). 파일이 없으면 빈 표."""
    path = Path(path)
    return json.loads(path.read_text("utf-8")).get("같은_기계", {}) if path.exists() else {}


def same_machine(machine: str, aliases: dict[str, str]) -> str:
    """번호가 여러 번 바뀌었어도(가→나→다) 지금 번호까지 따라간다."""
    seen = set()
    while machine in aliases and machine not in seen:
        seen.add(machine)
        machine = aliases[machine]
    return machine


def read_job_log(path: Path, machine: str = "", aliases: dict[str, str] | None = None) -> list[Job]:
    """Cutting Pro 작업 기록(csv/xlsx). 필수 칸: start, simulation, glass_x, glass_y, thickness.
    test_mode, machine 칸은 있으면 쓴다 (없으면 시험 모드 아님, 기계 이름은 인자 또는 파일 이름).
    aliases(옛 번호 → 지금 번호)를 주면 같은 기계로 합친다. None 이면 data/machines.json 을 읽는다."""
    path = Path(path)
    aliases = load_aliases() if aliases is None else aliases
    jobs, errors = [], []
    for n, r in enumerate(read_table(path, LOG_COLUMNS), start=2):   # 2 = 칸 이름 다음 줄
        try:
            jobs.append(Job(
                day=to_day(r["start"]),
                machine=same_machine(str(r.get("machine") or machine or path.stem), aliases),
                sheet=(measure(r["thickness"]), measure(r["glass_x"]), measure(r["glass_y"])),
                simulation=flag(r["simulation"]),
                test_mode=flag(r.get("test_mode")),
            ))
        except (TypeError, ValueError) as e:
            errors.append(f"{n}행: {e}")
    if errors:
        raise ValueError(f"{path.name}: 읽을 수 없는 줄 {len(errors)}개 — " + "; ".join(errors[:5]))
    return jobs


def read_db_sql(path: Path, aliases: dict[str, str] | None = None) -> list[Job]:
    """db/02_data.sql (Oracle INSERT 문)의 실제 작업 기록. 같은 기계 번호는 합친다 (aliases None 이면 data/machines.json)."""
    sql = Path(path).read_text("utf-8")
    aliases = load_aliases() if aliases is None else aliases
    types = {int(i): (float(t), float(w), float(h)) for i, t, w, h in
             re.findall(r"INSERT INTO SHEET_TYPE .*?VALUES \((\d+), ([\d.]+), (\d+), (\d+)\)", sql)}
    return [Job(date.fromisoformat(d), same_machine(m, aliases), types[int(s)], sim == "1", tm == "1")
            for m, s, d, sim, tm in re.findall(
                r"INSERT INTO JOB_LOG .*?VALUES \(\d+, '([^']+)', (\d+), TO_DATE\('(\d{4}-\d\d-\d\d)[^)]*\), "
                r".*, (\d), (\d)\);", sql)]


def read_any(path: Path, aliases: dict[str, str] | None = None) -> list[Job]:
    """작업 기록 csv/xlsx 또는 db/02_data.sql."""
    return read_db_sql(path, aliases) if Path(path).suffix.lower() == ".sql" else read_job_log(path, aliases=aliases)


def is_remnant(sheet: Sheet, min_short_side: float) -> bool:
    """잔재(짧은 변이 기준보다 짧은 조각)인가. 기준 0 이면 잔재를 따로 보지 않는다."""
    return min_short_side > 0 and min(sheet[1], sheet[2]) < min_short_side


def counted(jobs: list[Job], machine: str | None = None, min_short_side: float = 0) -> list[Job]:
    """사용량에 넣을 작업만: 실제 작업, (주면) 그 기계, 잔재 아님."""
    return [j for j in jobs if j.real and (machine is None or j.machine == machine)
            and not is_remnant(j.sheet, min_short_side)]


def daily_usage(jobs: list[Job], machine: str | None = None, min_short_side: float = 0) -> Counter:
    """(기계, 원판, 날짜) → 장수.  V_DAILY_USAGE 와 같다."""
    return Counter((j.machine, j.sheet, j.day) for j in counted(jobs, machine, min_short_side))


def usage_rate(jobs: list[Job], machine: str | None = None, *, window_days: int = 14,
               basis: str = WORK_DAY, min_short_side: float = 0) -> dict[tuple[str, Sheet], dict]:
    """(기계, 원판) → {기간_사용, 기간_일수, 하루_평균, 마지막_날}.  V_USAGE_RATE 와 같다 (반올림 전 값)."""
    if basis not in (WORK_DAY, CALENDAR):
        raise ValueError(f"사용량_기준은 '{WORK_DAY}' 또는 '{CALENDAR}': {basis}")
    use = counted(jobs, machine, min_short_side)
    last = {}
    for j in use:
        last[j.machine] = max(last.get(j.machine, j.day), j.day)
    recent = [j for j in use if j.day > last[j.machine] - timedelta(days=window_days)]
    work_days = Counter()
    for m, d in {(j.machine, j.day) for j in recent}:
        work_days[m] += 1
    used = Counter((j.machine, j.sheet) for j in recent)
    out = {}
    for (m, sheet), n in used.items():
        days = work_days[m] if basis == WORK_DAY else window_days
        out[(m, sheet)] = {"기간_사용": n, "기간_일수": days, "하루_평균": n / days, "마지막_날": last[m]}
    return out


def usage_from_profile(jobs: list[Job], profile: dict, machine: str | None = None) -> dict[tuple[str, Sheet], dict]:
    """profile 의 사용량 설정(없으면 DEFAULTS)으로 usage_rate."""
    p = {**DEFAULTS, **{k: v for k, v in profile.items() if k in DEFAULTS}}
    return usage_rate(jobs, machine, window_days=int(p["사용량_기간_일"]), basis=p["사용량_기준"],
                      min_short_side=float(p["잔재_짧은변_mm"]))


def rate_for(jobs: list[Job], profile: dict, thickness: float, width: float, height: float,
             machine: str | None = None) -> dict | None:
    """원판 한 규격의 하루 사용량 (가로·세로 방향은 따지지 않음). 기록이 없으면 None.
    machine 을 안 주면 기록의 기계를 모두 더한다 — 한 공장의 기록일 때만 맞음 (다른 공장 기계가 섞였으면 machine 을 줄 것)."""
    want = (float(thickness), *sorted((float(width), float(height))))
    per: dict[str, dict] = {}
    for (m, (t, w, h)), r in usage_from_profile(jobs, profile, machine).items():
        if (t, *sorted((w, h))) == want:            # 같은 기계에서 가로·세로만 바뀐 기록은 더한다 (일수는 기계마다 같음)
            x = per.setdefault(m, {"기간_사용": 0, "기간_일수": r["기간_일수"], "마지막_날": str(r["마지막_날"])})
            x["기간_사용"] += r["기간_사용"]
    if not per:
        return None
    return {"하루_평균": sum(x["기간_사용"] / x["기간_일수"] for x in per.values()), "기계": per}


def summary(jobs: list[Job], profile: dict | None = None) -> str:
    """사람이 보는 표 (하루 평균이 큰 순)."""
    p = {**DEFAULTS, **(profile or {})}
    rate = usage_from_profile(jobs, p)
    real = [j for j in jobs if j.real]
    rem = [j for j in real if is_remnant(j.sheet, float(p["잔재_짧은변_mm"]))]
    lines = [f"작업 기록 {len(jobs)}줄 — 실제 {len(real)}장, 시뮬레이션·시험 {len(jobs) - len(real)}줄 뺌"
             + (f", 잔재 {len(rem)}장 뺌" if rem else ""),
             f"기준: 마지막 기록일부터 {p['사용량_기간_일']}일, {p['사용량_기준']}",
             "", "| 기계 | 원판 (두께 폭x높이) | 기간 사용 | 일수 | 하루 평균 |", "|---|---|---|---|---|"]
    for (m, (t, w, h)), r in sorted(rate.items(), key=lambda kv: (kv[0][0], -kv[1]["하루_평균"])):
        lines.append(f"| {m} | {t:g}T {w:g}x{h:g} | {r['기간_사용']} | {r['기간_일수']} | {r['하루_평균']:.2f} |")
    return "\n".join(lines)


if __name__ == "__main__":
    from .console import setup_console
    setup_console()
    if len(sys.argv) < 2:
        sys.exit("사용법: python -m agent.usage <작업 기록 csv/xlsx> [profile.json]")
    prof = json.loads(Path(sys.argv[2]).read_text("utf-8")) if len(sys.argv) > 2 else {}
    print(summary(read_job_log(Path(sys.argv[1])), prof))
