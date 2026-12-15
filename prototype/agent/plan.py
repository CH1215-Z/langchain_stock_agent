"""③ 발주안: 공급처별 후보(수량·도착·금액·제때 오는지)와 추천 1개. 모두 코드가 계산하고, LLM은 근거만 설명한다.

두 곳에서 쓴다.
- 아침 점검(outlook.py): 하루 사용량으로 소진일을 보고, 공급처마다 R5 수량 = 올림((납기 + 여유 + 보충) × 하루 − 가용)
- 주문 흐름(build.py): 들어온 주문 때문에 모자라는 장수 − 이미 승인된 발주 = 더 필요한 장수 (공급처와 상관없이 같음)

추천 공급처 (A 정리안 4장, R4)
- 바닥      : 빠른 곳 (빠른 곳도 소진 전에 못 옴 → 작업 계획 조정도 필요)
- 지금 주문 : 빠른 곳 (싼 곳 마감이 지남)
- 그 밖     : 성향의 '공급처_선호' (절약형 싼 곳, 안정형 빠른 곳)
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path


@dataclass(frozen=True)
class Supplier:
    id: str
    name: str
    lead_days: float
    unit_price: int


def cheap_and_fast(suppliers: list[Supplier]) -> tuple[Supplier, Supplier]:
    cheap = min(suppliers, key=lambda s: (s.unit_price, s.lead_days))
    fast = min(suppliers, key=lambda s: (s.lead_days, s.unit_price))
    return cheap, fast


def round_up(raw: float, pack: int) -> int:
    """모자라는 장수를 발주 묶음 단위로 올림 (0 이하면 0)."""
    if raw <= 0:
        return 0
    pack = max(1, int(pack))
    return math.ceil(math.ceil(round(raw, 6)) / pack) * pack


def choose(suppliers: list[Supplier], prefer: str, stage: str | None = None) -> tuple[Supplier, str]:
    """추천 공급처와 그 이유."""
    cheap, fast = cheap_and_fast(suppliers)
    if stage == "바닥":
        return fast, f"바닥 — 가장 빨리 오는 {fast.name}(그래도 소진 전 도착은 어려움, 작업 계획 조정 필요)"
    if stage == "지금 주문":
        return fast, f"{cheap.name} 마감이 지나 빠른 {fast.name}(으)로 바꿈"
    if prefer == "싼 곳":
        return cheap, f"싼 곳 우선 성향이라 {cheap.name}" + ("(마감 안)" if stage else "")
    return fast, f"빠른 곳 우선 성향이라 {fast.name}"


def won(n: float) -> str:
    """금액 표기 (반장에게 보여 줄 글자 그대로): 1150000 → '1,150,000원'."""
    return f"{int(round(n)):,}원"


def not_chosen(s: Supplier, pick: Supplier, prefer: str, stage: str | None, left: float | None = None, unit: str = "장") -> str:
    """추천하지 않은 공급처를 왜 안 골랐는지 (LLM 이 이유를 지어내지 않게 코드가 씀)."""
    if stage == "바닥":
        return f"{pick.name}보다 늦게 옴 (바닥이라 가장 빨리 오는 곳)"
    if stage == "지금 주문" and left is not None and left < 0:
        return f"발주 마감이 지남 (마감까지 {left:.2f}일)"
    cheaper = s.unit_price < pick.unit_price
    if prefer == "싼 곳" and not cheaper:
        return f"{unit}당 {s.unit_price - pick.unit_price:,}원 더 비쌈 (싼 곳 우선 성향)"
    if prefer != "싼 곳" and cheaper:
        return (f"{unit}당 {pick.unit_price - s.unit_price:,}원 싸지만 {s.lead_days - pick.lead_days:g}일 늦게 옴 "
                f"(빠른 곳 우선 성향)")
    return f"추천({pick.name})과 다른 곳"


def arrival(now: datetime | None, lead_days: float) -> str:
    """납기 n일 = n일 뒤 아침 점검 전 도착 (A 확정 ⑥)."""
    if now is None:
        return f"{lead_days:g}일 뒤"
    return f"{now + timedelta(days=lead_days):%m/%d} 아침 점검 전"


def for_outlook(daily: float, available: float, days_left: float, suppliers: list[Supplier], p: dict,
                stage: str, now: datetime | None = None) -> dict:
    """아침 점검용 발주안. p = outlook.settings(profile)."""
    safety, refill, pack = float(p["여유_일"]), float(p["보충_일"]), int(p["발주_묶음_장"])
    pick, why = choose(suppliers, p["공급처_선호"], stage)
    rows = []
    for s in suppliers:
        qty = round_up((s.lead_days + safety + refill) * daily - available, pack)
        left = days_left - s.lead_days - safety
        rows.append({"공급처": s.name, "공급처_id": s.id, "납기_일": s.lead_days, "도착": arrival(now, s.lead_days),
                     "수량": qty, "단가": s.unit_price, "금액": qty * s.unit_price,
                     "마감까지_일": round(left, 2), "마감_지남": left < 0, "소진_전_도착": s.lead_days <= days_left,
                     "금액_표시": won(qty * s.unit_price), "추천": s.id == pick.id,
                     "근거": f"(납기 {s.lead_days:g} + 여유 {safety:g} + 보충 {refill:g}일) × {daily:.3f} − 가용 {available:.2f}"})
        if s.id != pick.id:
            rows[-1]["안_고른_이유"] = not_chosen(s, pick, p["공급처_선호"], stage, left, p.get("단위", "장"))
    return {"후보": rows, "추천": next(r for r in rows if r["추천"]), "추천_이유": why}


def for_shortage(short: int, suppliers: list[Supplier], prefer: str) -> dict:
    """주문 흐름용 발주안: 수량은 공급처와 상관없이 더 필요한 장수 그대로."""
    pick, why = choose(suppliers, prefer)
    rows = [{"공급처": s.name, "공급처_id": s.id, "납기_일": s.lead_days, "도착": arrival(None, s.lead_days),
             "수량": short, "단가": s.unit_price, "금액": short * s.unit_price, "금액_표시": won(short * s.unit_price),
             "추천": s.id == pick.id} | ({} if s.id == pick.id else {"안_고른_이유": not_chosen(s, pick, prefer, None)})
            for s in suppliers]
    return {"후보": rows, "추천": next(r for r in rows if r["추천"]), "추천_이유": why}


def load_suppliers(path: Path, thickness: float) -> list[Supplier]:
    """data/suppliers.json 에서 두께별 단가로 공급처 목록."""
    d = json.loads(path.read_text("utf-8"))
    out = []
    for s in d["공급처"]:
        price = s["단가"].get(f"{thickness:g}")
        if price is not None:
            out.append(Supplier(s["id"], s["이름"], s["납기_일"], int(price)))
    return out
