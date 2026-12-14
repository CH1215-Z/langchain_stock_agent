"""주문 흐름 + 아침 점검 통합(한 주) 시험(키 없이): python tests/test_week.py  또는  pytest tests"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import week  # noqa: E402
from agent.offline_model import OfflineModel  # noqa: E402

SPEC = json.loads((ROOT / "scenario_week.json").read_text("utf-8"))
SAVE = json.loads((ROOT / "profile_절약형.json").read_text("utf-8"))     # 절약형
SAFE = json.loads((ROOT / "profile_안정형.json").read_text("utf-8"))             # 안정형


def play(profile, decide=lambda ev, req: ev.get("승인", "승인") == "승인"):
    out = Path(tempfile.mkdtemp())
    recs = {r["이벤트"]["id"]: r for r in week.replay(SPEC, profile, OfflineModel(), ROOT, out, decide)}
    return recs, out


def gate(r):
    return next(iter(r["관문"].values()))


def sent(r):
    return [(a["공급처"], a["수량"], a["금액"]) for a in r.get("행동", []) if a["행동"] == "발주 요청 보냄"]


def test_saving_week_story():
    r, out = play(SAVE)
    assert gate(r["W1"])["단계"] == "충분" and "도구" not in r["W1"]                       # 월: 충분 → 에이전트 안 깨움
    assert gate(r["W2"])["주문_보정"] == 0 and not r["W2"]["승인"]                          # 평소 크기 주문: 평균 안 → 발주 없음
    assert (out / "작업표_GR-11.md").exists()
    assert r["W3"]["주문_관문"]["판정"] == "침묵(중복)" and "도구" not in r["W3"]
    assert gate(r["W5"])["단계"] == "곧 주문" and [a["결정"] for a in r["W5"]["승인"]] == ["거절"]
    assert [a["행동"] for a in r["W5"]["행동"]] == ["보류"]
    assert gate(r["W6"])["판정"] == "침묵(거절 후 같은 단계: 곧 주문)" and not r["W6"]["승인"]   # 수정 주문: 다시 안 물음
    w7 = gate(r["W7"])
    assert (w7["단계"], w7["주문_보정"], w7["가용"]) == ("지금 주문", 20, 10.0)            # 큰 주문은 전부 뺌 → 더 나빠짐
    assert sent(r["W7"]) == [("긴급 납품처", 33, 1716000)]                                  # 싼 곳 마감 지나 빠른 곳
    assert "5T 33장 발주 (긴급 납품처) — 승인됨 12/15 14:00" in (out / "작업표_NR-7.md").read_text("utf-8")
    assert r["W9"]["입고"] == ["PO-W7-5T 5T 33장 입고"]                                      # 12/16 08:30 입고, 한 번만
    assert (gate(r["W9"])["현재고"], gate(r["W9"])["가용"], gate(r["W9"])["단계"]) == (57, 37.0, "충분")
    assert "20장 씀" in r["W10"]["최종"]                                                     # 작업 끝난 큰 주문은 보정에서 빠짐
    assert (gate(r["W12"])["현재고"], gate(r["W12"])["주문_보정"], gate(r["W12"])["단계"]) == (31, 0, "충분")


def test_safe_week_orders_early():
    r, _ = play(SAFE)
    assert gate(r["W1"])["단계"] == "곧 주문" and sent(r["W1"]) == [("긴급 납품처", 13, 676000)]   # 여유 2일 → 월요일에 먼저
    assert gate(r["W5"])["단계"] == "충분" and not r["W5"].get("승인")
    assert sent(r["W7"]) == [("긴급 납품처", 26, 1352000)]


def test_rejected_then_worse_asks_again():
    r, _ = play(SAVE, decide=lambda ev, req: False)
    assert [a["결정"] for a in r["W5"]["승인"]] == ["거절"]
    assert not r["W6"]["승인"]                                                                # 같은 단계 → 침묵
    assert [a["결정"] for a in r["W7"]["승인"]] == ["거절"]                                   # 더 나빠짐 → 다시 물음
    assert not any(sent(x) for x in r.values())


TESTS = [test_saving_week_story, test_safe_week_orders_early, test_rejected_then_worse_asks_again]

if __name__ == "__main__":
    for t in TESTS:
        t()
    print("week ok")
