"""② 재고 전망 관문: 소진일 · 공급처별 발주 마감 · 신호등 단계 · 발주 수량 (모두 코드가 계산, LLM 없음).

규칙은 기획(A) 정리안(12/14, docs/기획(A) 규칙 정리안_검토용.pdf)과 C 답변(docs/09_A_정리안_답변.md)을 따른다.
값은 profile 설정으로만 바꾼다. A 확인 전인 값은 '잠정'이라고 적어 둔다.

    가용 재고  = 현재고 + 소진 전에 도착할 승인된 입고 − (주문 보정)
    소진까지   = 가용 재고 ÷ 하루 사용량                       (일, 연속 가동일 가정)
    발주 마감  = 소진까지 − 공급처 납기 − 여유 일수               (공급처마다)

    신호등     🟢 충분     : 싼 곳 마감까지 '알림_마감_일' 초과  → 침묵
               🟡 곧 주문  : 싼 곳 마감까지 '알림_마감_일' 이하  → 알림 (공급처는 선호대로)
               🔴 지금 주문: 싼 곳 마감이 지남                   → 빠른 곳으로 바꿔 알림
               ⚫ 바닥     : 소진까지 < 빠른 곳 납기 (잠정, C 추천) → 주문으로는 못 막음, 작업 계획 조정

    발주 수량  = 올림((납기 + 여유 일수 + 보충_일) × 하루 사용량 − 가용 재고) 을 '발주_묶음_장' 단위로 올림

    주문 보정 (잠정, C 추천 '섞기'): 볼 기간 = 싼 곳 납기 + 여유 일수
      평소 크기 주문(그 규격 '큰_주문_기준_일' 일치 이하): 평균 × 볼 기간 과 주문 합 중 큰 쪽 → 평균보다 넘는 만큼만 뺌
      큰 주문(기준 초과): 평소 일과 별개로 보고 전부 뺌
"""
from __future__ import annotations

import math
from dataclasses import dataclass

STAGES = ["충분", "곧 주문", "지금 주문", "바닥"]
LIGHT = {"충분": "🟢", "곧 주문": "🟡", "지금 주문": "🔴", "바닥": "⚫"}

DEFAULTS = {
    "여유_일": 1,             # A: 절약형 1일, 안정형 2일
    "알림_마감_일": 1,        # A R3: 싼 곳 마감까지 1일 이하면 알림
    "공급처_선호": "싼 곳",   # 절약형 "싼 곳", 안정형 "빠른 곳"
    "보충_일": 5,             # A R5: 주 1회 발주 관행, 작업일 5일분
    "발주_묶음_장": 1,        # 잠정 (C 추천 1장 단위)
    "큰_주문_기준_일": 3,     # 잠정 (C 추천, 값은 A)
}


@dataclass(frozen=True)
class Supplier:
    id: str
    name: str
    lead_days: float
    unit_price: int


def settings(profile: dict) -> dict:
    return {**DEFAULTS, **{k: v for k, v in profile.items() if k in DEFAULTS}}


def order_adjustment(daily: float, horizon: float, order_sheets: list[float], big_days: float | None) -> dict:
    """진행 중 주문 때문에 가용 재고에서 더 뺄 장수 (평균과 겹치지 않게)."""
    if not order_sheets:
        return {"뺄_장": 0.0, "평소_주문": 0.0, "큰_주문": 0.0}
    limit = math.inf if big_days is None else big_days * daily
    normal = sum(n for n in order_sheets if n <= limit)
    big = sum(n for n in order_sheets if n > limit)
    extra = max(0.0, normal - daily * horizon) + big
    return {"뺄_장": extra, "평소_주문": normal, "큰_주문": big}


def outlook(on_hand: float, daily: float, suppliers: list[Supplier], profile: dict,
            incoming: list[tuple[float, float]] = (), order_sheets: list[float] = ()) -> dict:
    """원판 한 규격의 전망.
    incoming = [(장수, 도착까지 일수)]: 승인된 발주. 소진 전에 도착하는 것만 가용 재고에 넣는다.
    order_sheets = 진행 중 주문마다 필요한 장수."""
    if daily <= 0:
        raise ValueError("하루 사용량이 0이라 소진일을 계산할 수 없습니다 (사용 기록이 없는 규격).")
    p = settings(profile)
    safety = float(p["여유_일"])
    cheap = min(suppliers, key=lambda s: (s.unit_price, s.lead_days))
    fast = min(suppliers, key=lambda s: (s.lead_days, s.unit_price))
    horizon = cheap.lead_days + safety
    adj = order_adjustment(daily, horizon, list(order_sheets), p["큰_주문_기준_일"])

    base = on_hand - adj["뺄_장"]
    days_without = base / daily
    counted = sum(q for q, at in incoming if at < days_without)   # 소진 전에 도착하는 승인 입고
    available = base + counted
    days_left = available / daily

    deadlines = {s.id: days_left - s.lead_days - safety for s in suppliers}
    to_cheap = deadlines[cheap.id]
    if days_left < fast.lead_days:
        stage = "바닥"
    elif to_cheap < 0:
        stage = "지금 주문"
    elif to_cheap <= float(p["알림_마감_일"]):
        stage = "곧 주문"
    else:
        stage = "충분"

    if stage == "곧 주문" and p["공급처_선호"] == "싼 곳":
        pick = cheap
    else:
        pick = fast            # 빠른 곳 선호, 또는 싼 곳 마감이 지남·바닥
    raw = (pick.lead_days + safety + float(p["보충_일"])) * daily - available
    pack = max(1, int(p["발주_묶음_장"]))
    qty = 0 if raw <= 0 else math.ceil(math.ceil(round(raw, 6)) / pack) * pack

    return {
        "단계": stage, "신호": LIGHT[stage],
        "하루_사용": round(daily, 3), "현재고": on_hand, "입고_예정_반영": counted,
        "주문_보정": {k: round(v, 2) for k, v in adj.items()},
        "가용": round(available, 2), "소진까지_일": round(days_left, 2),
        "공급처": [{"이름": s.name, "납기_일": s.lead_days, "단가": s.unit_price,
                    "마감까지_일": round(deadlines[s.id], 2), "마감_지남": deadlines[s.id] < 0} for s in suppliers],
        "추천": None if stage == "충분" else {
            "공급처": pick.name, "공급처_id": pick.id, "수량": qty, "금액": qty * pick.unit_price,
            "근거": f"(납기 {pick.lead_days:g} + 여유 {safety:g} + 보충 {float(p['보충_일']):g}일) × {daily:.3f} − 가용 {available:.2f}"},
        "설정": {k: p[k] for k in ("여유_일", "알림_마감_일", "공급처_선호", "보충_일", "발주_묶음_장", "큰_주문_기준_일")},
    }


def should_wake(stage: str, memory: dict | None) -> tuple[bool, str]:
    """신호등 단계로 깨울지 (R6·R7). memory = 이 규격에 마지막으로 알린 단계·결정.
    - 충분이면 침묵 (그리고 다음에 나빠지면 다시 알릴 수 있게 기억을 지운다 → 호출한 쪽에서)
    - 이미 알린 단계와 같거나 나아지면 침묵 (날짜만 지나 숫자가 줄어든 것은 변화가 아님)
    - 더 나빠지면 알림 — 거절한 뒤에도 '더 나빠질 때만' 다시"""
    if stage == "충분":
        return False, "침묵(충분)"
    if not memory:
        return True, f"알림({stage})"
    last = memory["단계"]
    if STAGES.index(stage) > STAGES.index(last):
        return True, f"알림({last} → {stage}, 더 나빠짐)"
    why = "거절 후 같은 단계" if memory.get("결정") == "거절" else "이미 알린 단계"
    return False, f"침묵({why}: {stage})"
