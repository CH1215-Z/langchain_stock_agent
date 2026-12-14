"""② 관문 + 아침 점검 시험(키 없이): python tests/test_morning.py  또는  pytest tests

B의 3일 시연(demo/morning_check)을 대본 모델로 재생해 B의 기대값과 맞는지 본다.
"""
import csv
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import morning  # noqa: E402
from agent.offline_model import OfflineModel  # noqa: E402
from agent.outlook import Supplier, order_adjustment, outlook, should_wake  # noqa: E402

DEMO = ROOT.parent / "demo" / "morning_check"
SPEC = json.loads((DEMO / "scenario_input.json").read_text("utf-8"))
SAVE = json.loads((ROOT / "profile_절약형.json").read_text("utf-8"))     # 절약형
SAFE = json.loads((ROOT / "profile_안정형.json").read_text("utf-8"))             # 안정형
CHEAP, FAST = Supplier("standard", "일반 납품처", 3, 46000), Supplier("express", "긴급 납품처", 1, 52000)


def play(profile, decide=lambda check, req: True):
    return morning.replay(SPEC, profile, OfflineModel(), Path(tempfile.mkdtemp()), decide)


def matches_b_expected(profile, name):
    """B의 기대 결과 csv(demo/morning_check)와 코드 결과가 같은지. 발주가 있는 줄은 공급처·수량·금액까지."""
    recs = {r["이벤트"]["id"]: r for r in play(profile)}
    names = {"standard": "일반 납품처", "express": "긴급 납품처"}
    for row in csv.DictReader((DEMO / name).open(encoding="utf-8")):
        g, r = recs[row["check_id"]]["관문"], recs[row["check_id"]]
        got = (g["현재고"], g["입고_예정_반영"], g["소진까지_일"], g["싼_곳_마감까지_일"], int(g["깨움"]), len(r["승인"]))
        want = (float(row["on_hand_sheets"]), float(row["approved_incoming_sheets"]), float(row["days_to_stockout"]),
                float(row["days_to_order"]), int(row["expected_alert_count"]), int(row["expected_approval_request_count"]))
        assert got == want, (name, row["check_id"], got, want)
        if row.get("order_quantity_sheets"):
            acts = [(a["공급처"], a["수량"], a["금액"]) for a in r["행동"] if a["행동"] == "발주 요청 보냄"]
            assert acts == [(names[row["supplier_id"]], int(row["order_quantity_sheets"]), int(row["order_total_krw"]))], acts
    return recs


def test_safe_profile_matches_b_expected():
    matches_b_expected(SAFE, "expected_results_안정형.csv")


def test_saving_profile_matches_b_expected():
    recs = matches_b_expected(SAVE, "expected_results.csv")
    d3 = recs["D3"]
    assert d3["관문"]["단계"] == "곧 주문"
    assert [(a["공급처"], a["수량"], a["금액"]) for a in d3["행동"]] == [("일반 납품처", 29, 1334000)]
    assert "29" in d3["최종"] and "일반 납품처" in d3["최종"]


def test_safe_profile_orders_fast_on_d1_then_silent():
    recs = play(SAFE)
    d1, d2, d3 = recs
    assert d1["관문"]["단계"] == "곧 주문" and d1["관문"]["깨움"]
    assert [(a["공급처"], a["수량"], a["금액"]) for a in d1["행동"]] == [("긴급 납품처", 15, 780000)]
    assert not d2["관문"]["깨움"] and not d3["관문"]["깨움"]            # D1 발주가 들어와 충분해짐
    assert d3["관문"]["현재고"] > 26                                     # 비서 발주 15장 입고 반영


def test_rejection_records_hold_and_does_not_order():
    recs = play(SAFE, decide=lambda check, req: False)
    d1 = recs[0]
    assert [x["결정"] for x in d1["승인"]] == ["거절"]
    assert [a["행동"] for a in d1["행동"]] == ["보류"]
    assert not recs[1]["관문"]["깨움"]                                   # D2: 거절 후 같은 단계 → 침묵
    assert recs[2]["관문"]["깨움"] and recs[2]["관문"]["단계"] == "지금 주문"   # D3: 더 나빠져 다시 알림
    assert not any(a["행동"] == "발주 요청 보냄" for r in recs for a in r["행동"])


def test_should_wake_only_when_worse():
    assert should_wake("충분", None) == (False, "침묵(충분)")
    assert should_wake("곧 주문", None)[0]
    assert not should_wake("곧 주문", {"단계": "곧 주문", "결정": "승인"})[0]
    assert should_wake("곧 주문", {"단계": "곧 주문", "결정": "거절"}) == (False, "침묵(거절 후 같은 단계: 곧 주문)")
    assert should_wake("지금 주문", {"단계": "곧 주문", "결정": "거절"})[0]          # 거절해도 나빠지면 다시
    assert not should_wake("곧 주문", {"단계": "지금 주문", "결정": "승인"})[0]      # 나아진 것은 침묵


def test_outlook_stages():
    daily = 55 / 9
    assert outlook(34, daily, [CHEAP, FAST], SAVE)["단계"] == "충분"
    now = outlook(20, daily, [CHEAP, FAST], SAVE)                       # 3.27일: 싼 곳 마감 지남
    assert now["단계"] == "지금 주문" and now["추천"]["공급처"] == "긴급 납품처"
    floor = outlook(5, daily, [CHEAP, FAST], SAVE)                      # 0.82일 < 빠른 곳 납기 1일
    assert floor["단계"] == "바닥" and floor["신호"] == "⚫"
    assert floor["조치"].startswith("작업 계획 조정")   # A 확정 ②: 바닥이면 알림 내용이 바뀜


def test_incoming_counts_only_before_stockout():
    daily = 55 / 9
    assert outlook(28, daily, [CHEAP, FAST], SAVE, incoming=[(4, 1)])["입고_예정_반영"] == 4
    assert outlook(28, daily, [CHEAP, FAST], SAVE, incoming=[(4, 10)])["입고_예정_반영"] == 0


def test_order_adjustment_mix():
    assert order_adjustment(6, 4, [10], 3)["뺄_장"] == 0                  # 평소 크기: 평균 24장 안에 들어감
    assert order_adjustment(6, 4, [40], 3)["뺄_장"] == 40                 # 큰 주문(18장 초과): 전부 뺌
    assert order_adjustment(6, 4, [15, 15], 3)["뺄_장"] == 6              # 평소 주문 합 30 > 평균 24: 넘는 6만


def test_four_days_d4_realert_after_rejection():
    """A 제안 D4: B의 3일 입력은 그대로, D3 거절 → 하루 뒤 싼 곳 마감이 지나 긴급 납품처로 다시 알림."""
    path = ROOT / "scenario_morning_4days.json"
    spec = morning.extend_spec(json.loads(path.read_text("utf-8")), path)
    assert len(SPEC["demo_inputs"]["events"]) == 7                      # B의 파일은 그대로
    decide = lambda check, req: check.get("승인", "승인") == "승인"
    save = {r["이벤트"]["id"]: r for r in morning.replay(spec, SAVE, OfflineModel(), Path(tempfile.mkdtemp()), decide)}
    assert [x["결정"] for x in save["D3"]["승인"]] == ["거절"] and [a["행동"] for a in save["D3"]["행동"]] == ["보류"]
    d4 = save["D4"]
    assert d4["관문"]["단계"] == "지금 주문" and d4["관문"]["현재고"] == 20 and d4["관문"]["깨움"]
    assert [(a["공급처"], a["수량"], a["금액"]) for a in d4["행동"]] == [("긴급 납품처", 23, 1196000)]
    safe = {r["이벤트"]["id"]: r for r in morning.replay(spec, SAFE, OfflineModel(), Path(tempfile.mkdtemp()), decide)}
    assert not safe["D3"]["승인"]                                       # 안정형은 D3 침묵이라 거절할 것도 없음
    assert [(a["공급처"], a["수량"], a["금액"]) for a in safe["D4"]["행동"]] == [("긴급 납품처", 14, 728000)]


TESTS = [test_four_days_d4_realert_after_rejection, test_saving_profile_matches_b_expected, test_safe_profile_matches_b_expected, test_safe_profile_orders_fast_on_d1_then_silent,
         test_rejection_records_hold_and_does_not_order, test_should_wake_only_when_worse, test_outlook_stages,
         test_incoming_counts_only_before_stockout, test_order_adjustment_mix]

if __name__ == "__main__":
    for t in TESTS:
        t()
    print("ok")
