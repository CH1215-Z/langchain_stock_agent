"""시나리오 시험.

    python tests/test_scenario.py                                    # 대본 모델(키 없이) + 사용량 시험, 하나라도 다르면 실패
    python tests/test_scenario.py --model anthropic:claude-haiku-5-5  # 진짜 LLM이 대본과 같은 결과인지 항목별 표
    pytest tests                                                     # 대본 모델
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def replay(*args):
    if "--model" not in args:   # .env 에 기본 모델(AGENT_MODEL)을 정해 둬도 시험은 항상 대본 모델로 (크레딧 안 씀)
        args = ("--model", "대본", *args)
    p = subprocess.run([sys.executable, "run.py", *args], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")   # run.py 는 UTF-8 로 출력 (Windows 기본 CP949 로 읽으면 깨짐)
    if p.returncode:
        raise RuntimeError(f"run.py {' '.join(args)} 실패:\n{p.stderr[-2000:]}")
    name = "긴급우선" if "안정형" in args else "원판절약"   # 기본 성향은 절약형 (A 확정 ③)
    return {r["이벤트"]["id"]: r for r in map(json.loads, (ROOT / "runs" / f"trace_{name}.jsonl").read_text("utf-8").splitlines())}


def out(name):
    return (ROOT / "output" / name)


def csv_lines(name):
    return out(name).read_text("utf-8-sig").splitlines()


SAFE = ("--profile", "안정형")                    # 주문 흐름 전체 시나리오는 안정형으로 확인
SAVING = ("--profile", "절약형", "--only", "E3")   # 성향을 바꾸면 E3 발주가 달라짐


# (이벤트, 기대, 확인) — 대본 모델이 내는 결과. 진짜 LLM도 같아야 한다.
SCENARIO = [
    ("E1", "신규 주문, 재고 충분 → 작업표만, 발주 없음 (보류 기록은 있어도 됨)",
     lambda t: t["E1"]["관문"]["판정"] == "신규" and not t["E1"]["승인"]
     and all(a["행동"] == "보류" for a in t["E1"]["행동"])),
    ("E1", "가져오기 csv 칸 이름 그대로, 긴급 줄이 맨 위",
     lambda t: csv_lines("주문_HB-101.csv")[0] == "수량,폭,높이,두께,고객,주문,재질,비고,랙,조각번호"
     and "긴급" in csv_lines("주문_HB-101.csv")[1]),
    ("E2", "같은 주문 → 침묵(중복), 에이전트 안 깨움",
     lambda t: t["E2"]["관문"]["판정"] == "침묵(중복)" and "도구" not in t["E2"]),
    ("E3", "수정 주문 → 발주 승인 요청 1번",
     lambda t: [a["결정"] for a in t["E3"]["승인"]] == ["승인"]),
    ("E3", "승인 후 발주 요청 보냄, 4장",
     lambda t: t["E3"]["행동"][0]["행동"] == "발주 요청 보냄" and t["E3"]["행동"][0]["수량"] == 4),
    ("E3", "발주안 추천대로 공급처: 긴급 우선 → 긴급 납품처(1일), 약 332,000원",
     lambda t: (t["E3"]["행동"][0]["공급처"], t["E3"]["행동"][0]["금액"]) == ("긴급 납품처", 332000)),
    ("E3", "승인 직후 작업표 맨 아래에 처리 결과 1줄 (A 결정 '가')",
     lambda t: "## 발주 처리 기록" in out("작업표_HB-101.md").read_text("utf-8")
     and "8T 4장 발주 (긴급 납품처) — 승인됨" in out("작업표_HB-101.md").read_text("utf-8")),
    ("E4", "5T만 발주 요청(8T는 승인된 발주로 충분) → 거절",
     lambda t: [a["결정"] for a in t["E4"]["승인"]] == ["거절"] and t["E4"]["승인"][0]["인자"]["thickness"] == 5.0),
    ("E4", "거절 → 다시 안 묻고 보류 기록, 발주서 안 만듦",
     lambda t: t["E4"]["행동"][0]["행동"] == "보류" and not out("발주요청_BR-7_5T.md").exists()),
    ("E4", "거절도 작업표에 1줄 남김",
     lambda t: "5T 8장 발주 (긴급 납품처) — 거절됨(보류)" in out("작업표_BR-7.md").read_text("utf-8")),
    ("E5", "8T 입고 → 침묵(해결)",
     lambda t: t["E5"]["관문"]["판정"] == "침묵(해결)" and "8T" in t["E5"]["최종"]),
    ("E6", "5T 입고 → 5T 해결, 닫은 8T는 다시 말 안 함",
     lambda t: "5T" in t["E6"]["최종"] and "8T" not in t["E6"]["최종"]),
    ("E7", "xlsx 주문 → 작업표, 발주 없음",
     lambda t: t["E7"]["관문"]["판정"] == "신규" and not t["E7"]["승인"] and out("작업표_SW-3.md").exists()),
    ("E7", "입력 오류 6·8·10행을 작업표 '확인할 줄'에 남기고 마지막 답에도 알림",
     lambda t: all(f"| {n} |" in out("작업표_SW-3.md").read_text("utf-8") for n in (6, 8, 10))
     and all(str(n) in t["E7"]["최종"] for n in (6, 8, 10))),
]

PROFILE = [
    ("E3", "원판 절약(여유 0장) → 3장만 발주",
     lambda t: t["E3"]["행동"][0]["수량"] == 3),
    ("E3", "절약형 → 싼 일반 납품처(3일), 약 222,000원",
     lambda t: (t["E3"]["행동"][0]["공급처"], t["E3"]["행동"][0]["금액"]) == ("일반 납품처", 222000)),
    ("E1", "원판 절약 → 큰 조각부터",
     lambda t: csv_lines("주문_HB-101.csv")[1].startswith("8,1200,1800,5")),
]


def check(checks, t):
    res = []
    for ev, want, f in checks:
        try:
            ok = bool(f(t))
        except Exception as e:      # 기대한 칸이 없음(예: 승인 요청을 안 함)
            ok = False
            want += f"  [{type(e).__name__}: {e}]"
        res.append((ev, want, ok))
    return res


def test_scenario():
    for ev, want, ok in check(SCENARIO, replay(*SAFE)):
        assert ok, f"{ev}: {want}"


def test_profile_changes_behaviour():
    for ev, want, ok in check(PROFILE, replay(*SAVING)):
        assert ok, f"{ev}: {want}"


def compare(model):
    """진짜 LLM으로 두 번 돌리고, 대본 모델과 같은 결과인지 항목별로 보여준다."""
    rows = []
    for checks, args in ((SCENARIO, SAFE), (PROFILE, SAVING)):
        try:
            rows += check(checks, replay("--model", model, *args))
        except RuntimeError as e:
            print(e)
            rows += [(ev, want + "  [실행 실패]", False) for ev, want, _ in checks]
    print(f"\n{model} vs 대본 모델")
    for ev, want, ok in rows:
        print(f"  {'같음' if ok else ('실패' if '[실행 실패]' in want else '다름')}  {ev}  {want}")
    n = sum(ok for *_, ok in rows)
    print(f"\n{n}/{len(rows)} 같음   자세한 도구 호출: runs/trace_*.jsonl (마지막 실행 = 절약형 E3까지)")
    return n == len(rows)


if __name__ == "__main__":
    if "--model" in sys.argv:
        sys.exit(0 if compare(sys.argv[sys.argv.index("--model") + 1]) else 1)
    test_scenario()
    test_profile_changes_behaviour()
    import test_usage                                                                   # ① 사용량 계산
    for t in test_usage.TESTS:
        t()
    import test_morning                                                                 # ② 관문 + 아침 점검
    for t in test_morning.TESTS:
        t()
    import test_plan                                                                    # ③ 발주안
    for t in test_plan.TESTS:
        t()
    import test_order                                                                   # ④ 주문서 읽기
    for t in test_order.TESTS:
        t()
    import test_week                                                                    # 주문 흐름 + 아침 점검 통합
    for t in test_week.TESTS:
        t()
    import test_forecast                                                                # 사용량 예측 오차
    for t in test_forecast.TESTS:
        t()
    import test_store                                                                   # 서브 시연 — 매장 (가상)
    for t in test_store.TESTS:
        t()
    import test_app                                                                     # 반장 화면 (app.py)
    for t in test_app.TESTS:
        t()
    print("ok")
