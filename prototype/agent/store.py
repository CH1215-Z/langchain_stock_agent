"""서브 시연 — 매장 (가상): 아이스크림 가게의 재료 여러 개를 아침마다 점검한다.

품목마다 유리 원판과 같은 아침 점검(morning.py: 관문 → 깨울 때만 Deep Agent → 승인 후 발주)을 그대로 쓰고,
데이터(하루 판매·재고·공급처)와 말(업종·호칭·단위)만 바꾼다. 시연 입력: scenario_store.json
"""
from __future__ import annotations

from pathlib import Path

from . import morning
from . import outlook as ol
from .console import tracing_scope


class Store:
    def __init__(self, spec: dict, profile: dict, out: Path):
        self.spec = spec
        self.profile = {**profile, **spec.get("사용자", {})}      # 대상·목표는 매장 것으로
        self.items: dict[str, morning.Morning] = {}
        for it in spec["품목"]:
            h = it["과거_판매"]
            sub = {"item": {k: it[k] for k in ("id", "name", "unit", "kind")}, "말": spec.get("말", {}),
                   "historical_usage": {"source_type": "synthetic", "working_days": h["영업일"], "sheets_used": h["사용"]},
                   "demo_inputs": {"initial_on_hand_sheets": it["현재고"], "suppliers": it["공급처"], "events": []}}
            self.items[it["id"]] = morning.Morning(sub, self.profile, out)


def apply(s: Store, ev: dict, model, decide, tr=None) -> dict | None:
    """이벤트 하나. 판매면 재고만 줄이고 None, 아침 점검이면 품목마다 점검한 기록을 하나로 묶어 돌려준다.
    decide(check, action_request) 의 check 에는 'item'(품목 id)과 그 품목의 '승인'(시연 입력의 결정)이 들어 있다."""
    now = morning.t(ev["at"])
    if ev["type"] == "sold":
        for iid, n in ev["판매"].items():
            s.items[iid].on_hand -= n
        return None
    if ev["type"] != "morning_check":
        raise ValueError(f"모르는 이벤트 종류: {ev['type']}")
    subs = []
    for iid, m in s.items.items():
        check = {**ev, "item": iid, "승인": (ev.get("승인") or {}).get(iid, "승인")}
        r = morning.run_check(m, check, now, model, decide, tr)
        r["관문"].update({"원판": m.size, "단위": m.unit})        # 품목 이름·단위 (원판 키 이름은 유리 시연과 같게)
        subs.append((m, r))
    return {
        "이벤트": {"id": ev["id"], "시각": ev["at"], "종류": "아침 점검"},
        "관문": {m.size: r["관문"] for m, r in subs},
        "승인": [{**a, "품목": m.size, "단위": m.unit} for m, r in subs for a in r["승인"]],
        "행동": [{**a, "품목": m.size} for m, r in subs for a in r["행동"]],
        "도구": [x for _, r in subs for x in r.get("도구", [])],
        "LangSmith": {"링크": [x for _, r in subs for x in (r.get("LangSmith") or {}).get("링크", [])]},
        "최종": "\n".join(f"{m.size}: {r['최종']}" for m, r in subs),
        "품목별": [r for _, r in subs],
    }


def worst(rec: dict) -> dict:
    """묶은 기록에서 가장 나쁜 단계의 관문."""
    return max(rec["관문"].values(), key=lambda g: ol.STAGES.index(g["단계"]))


def events_of(spec: dict) -> list[dict]:
    return sorted(spec["이벤트"], key=lambda e: e["at"])


def replay(spec: dict, profile: dict, model, out: Path, decide, tr=None) -> list[dict]:
    with tracing_scope(tr):
        s = Store(spec, profile, out)
        recs = [apply(s, ev, model, decide, tr) for ev in events_of(spec)]
        return [r for r in recs if r is not None]


def is_store_spec(data) -> bool:
    return isinstance(data, dict) and "품목" in data and "이벤트" in data
