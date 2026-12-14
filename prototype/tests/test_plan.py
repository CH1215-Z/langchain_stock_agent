"""③ 발주안 시험(키 없이): python tests/test_plan.py  또는  pytest tests"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import plan as pl  # noqa: E402
from agent.outlook import outlook, settings  # noqa: E402

CHEAP, FAST = pl.Supplier("standard", "일반 납품처", 3, 46000), pl.Supplier("express", "긴급 납품처", 1, 52000)
SAVE = {"여유_일": 1, "공급처_선호": "싼 곳"}
SAFE = {"여유_일": 2, "공급처_선호": "빠른 곳"}
DAILY = 55 / 9


def test_outlook_plan_lists_every_supplier():
    v = outlook(26, DAILY, [CHEAP, FAST], SAVE)                        # B 시연 D3 (절약형)
    rows = {r["공급처"]: r for r in v["발주안"]}
    assert (rows["일반 납품처"]["수량"], rows["일반 납품처"]["금액"]) == (29, 1334000)
    assert (rows["긴급 납품처"]["수량"], rows["긴급 납품처"]["금액"]) == (17, 884000)   # (1+1+5)×6.111−26 = 16.8 → 17
    assert [r["공급처"] for r in v["발주안"] if r["추천"]] == ["일반 납품처"] == [v["추천"]["공급처"]]
    assert "싼 곳 우선" in v["추천"]["이유"]
    assert all(r["소진_전_도착"] for r in v["발주안"])


def test_recommendation_by_stage_and_profile():
    assert pl.choose([CHEAP, FAST], "싼 곳", "곧 주문")[0] == CHEAP
    assert pl.choose([CHEAP, FAST], "빠른 곳", "곧 주문")[0] == FAST
    assert pl.choose([CHEAP, FAST], "싼 곳", "지금 주문")[0] == FAST            # 싼 곳 마감 지남
    pick, why = pl.choose([CHEAP, FAST], "싼 곳", "바닥")
    assert pick == FAST and "작업 계획" in why
    v = outlook(5, DAILY, [CHEAP, FAST], SAVE)                         # 바닥: 빠른 곳도 소진 전에 못 옴
    assert v["단계"] == "바닥" and not any(r["소진_전_도착"] for r in v["발주안"])
    assert outlook(34, DAILY, [CHEAP, FAST], SAFE)["추천"]["공급처"] == "긴급 납품처"   # 안정형 D1


def test_pack_rounding():
    assert pl.round_up(16.8, 1) == 17 and pl.round_up(16.8, 5) == 20 and pl.round_up(-3, 5) == 0
    assert pl.round_up(29.0000000001, 1) == 29                       # 부동소수 찌꺼기로 한 장 더 사지 않음
    v = outlook(26, DAILY, [CHEAP, FAST], {**SAVE, "발주_묶음_장": 5})
    assert v["추천"]["수량"] == 30


def test_shortage_plan_and_suppliers_file():
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump({"공급처": [{"id": "a", "이름": "가", "납기_일": 3, "단가": {"5": 100}},
                         {"id": "b", "이름": "나", "납기_일": 1, "단가": {"5": 120, "8": 200}}]}, f)
    f.close()
    assert [s.name for s in pl.load_suppliers(Path(f.name), 8)] == ["나"]       # 단가 없는 두께는 그 공급처 빼고
    sups = pl.load_suppliers(Path(f.name), 5)
    p = pl.for_shortage(4, sups, "싼 곳")
    assert p["추천"]["공급처"] == "가" and p["추천"]["금액"] == 400
    assert [r["수량"] for r in p["후보"]] == [4, 4]                    # 주문 흐름은 공급처와 상관없이 더 필요한 장수
    assert pl.for_shortage(4, sups, "빠른 곳")["추천"]["공급처"] == "나"
    assert {s.name for s in pl.load_suppliers(ROOT / "data" / "suppliers.json", 8)} == {"일반 납품처", "긴급 납품처"}


def test_settings_defaults():
    assert settings({})["공급처_선호"] == "싼 곳" and settings({"여유_일": 2})["여유_일"] == 2


def test_reason_text_from_code():
    """이유·금액 글자는 코드가 만든다 (LLM 이 지어내지 않게). docs/11 의 Haiku 흠 3개."""
    safe = {"여유_일": 2, "보충_일": 5, "발주_묶음_장": 1, "공급처_선호": "빠른 곳"}
    rows = {r["공급처"]: r for r in pl.for_outlook(DAILY, 36, 36 / DAILY, [CHEAP, FAST], safe, "곧 주문")["후보"]}
    assert "빠른 곳 우선" in rows["일반 납품처"]["안_고른_이유"] and "안_고른_이유" not in rows["긴급 납품처"]
    save = {"여유_일": 1, "보충_일": 5, "발주_묶음_장": 1, "공급처_선호": "싼 곳"}
    rows = {r["공급처"]: r for r in pl.for_outlook(DAILY, 30, 30 / DAILY, [CHEAP, FAST], save, "곧 주문")["후보"]}
    assert rows["일반 납품처"]["금액_표시"] == "1,150,000원" and "더 비쌈" in rows["긴급 납품처"]["안_고른_이유"]
    rows = {r["공급처"]: r for r in pl.for_outlook(DAILY, 10, 10 / DAILY, [CHEAP, FAST], save, "지금 주문")["후보"]}
    assert rows["일반 납품처"]["안_고른_이유"].startswith("발주 마감이 지남")


TESTS = [test_reason_text_from_code, test_outlook_plan_lists_every_supplier, test_recommendation_by_stage_and_profile, test_pack_rounding,
         test_shortage_plan_and_suppliers_file, test_settings_defaults]

if __name__ == "__main__":
    for t in TESTS:
        t()
    print("plan ok")
