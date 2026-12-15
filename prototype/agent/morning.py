"""아침 점검: B의 3일 시연 데이터(demo/morning_check/scenario_input.json)를 재생한다.

이벤트마다 재고를 바꾸고(사용·입고·기존 발주), 아침 점검 때 관문(outlook.py)이 신호등 단계를 계산해
깨울 때만 Deep Agent 를 부른다. 발주는 반장 승인(interrupt) 뒤에만 실행된다.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from deepagents import create_deep_agent
from langchain_core.tools import tool
from langchain_core.tracers.context import collect_runs
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from . import outlook as ol
from .console import tracing_scope
from .trace import trace_of

SYSTEM = """당신은 {업종} {호칭}의 개인 비서입니다.
사용자: {대상}
{부름} 성향: {성향} — 재고 여유 {여유_일}일, 공급처는 {공급처_선호} 우선

매일 아침 재고 점검에서 {품목}이 곧 떨어질 것 같을 때만 깨워집니다. 다음 순서로 일합니다.
1. check_outlook 으로 재고 전망(소진까지 남은 날, 공급처별 마감·단가, 신호등 단계)을 확인합니다.
2. plan_purchase 로 발주안(공급처별 수량·도착·금액, 추천과 이유)을 봅니다.
3. request_purchase 를 바로 부릅니다. 이 도구를 부르면 시스템이 {부름}에게 승인을 받고, 승인돼야만 실제로 나갑니다 — 글로 먼저 묻지 말고 도구를 부릅니다. 공급처와 수량은 plan_purchase 의 '추천' 그대로 씁니다.
   reason 은 {부름}이 읽는 한두 문장으로, 하루 사용량, 가용 재고, 소진까지 남은 날, 마감까지 남은 날을 도구 결과의 숫자 그대로 쓰고 추천 이유 문장을 붙입니다.
   단계가 '바닥'이면 check_outlook 의 '조치'(작업 계획 조정 필요)를 reason 과 마지막 답에 그대로 씁니다.
4. 발주가 거절되면 다시 요청하지 말고 record_hold 로 보류 사유를 남깁니다.
이유는 지어내지 않습니다: 공급처를 고른 이유는 plan_purchase '추천'의 이유, 다른 곳을 안 고른 이유는 후보마다 적힌 이유 문장만 씁니다. 도구 결과의 필드 이름(밑줄이 든 이름)과 계산식·근거 수식은 글에 옮기지 않습니다. 금액은 '금액_표시' 그대로(예: 1,150,000원) 씁니다.
마지막 답은 {부름}에게 보내는 두세 줄 알림입니다. 두 공급처의 마감까지 남은 날과 단가, 추천 이유를 함께 적습니다.
추측한 숫자를 쓰지 말고 도구 결과의 숫자만 씁니다."""


def t(s: str) -> datetime:
    return datetime.fromisoformat(s)


class Morning:
    """3일 시연의 재고 상태: 현재고, 발주(예정 입고), 마지막으로 알린 단계."""

    def __init__(self, spec: dict, profile: dict, out: Path, usage: dict | None = None):
        h, d = spec["historical_usage"], spec["demo_inputs"]
        self.spec, self.profile, self.out = spec, profile, out
        self.item = spec["item"]
        # 유리 원판은 두께·크기로 부르고, 매장 시연(store.py)은 품목 이름·단위를 준다
        self.size = self.item.get("name") or f"{self.item['thickness_mm']:g}T {self.item['width_mm']:g}x{self.item['height_mm']:g}"
        self.unit, self.kind = self.item.get("unit", "장"), self.item.get("kind", "원판")
        self.words = {"업종": "유리 공장", "호칭": "현장 반장", "품목": "원판", "부름": "반장", **spec.get("말", {})}
        if usage:                           # ① 작업 기록에서 계산한 하루 사용량
            self.daily, self.usage_source = usage["하루_평균"], "작업 기록"
        else:                               # 시연 입력의 과거 사용량
            self.daily, self.usage_source = h["sheets_used"] / h["working_days"], "시연 입력"
        self.on_hand = float(d["initial_on_hand_sheets"])
        self.suppliers = [ol.Supplier(s["id"], s["name"], s["lead_days"], s["unit_price_krw"]) for s in d["suppliers"]]
        self.orders: list[float] = [float(d.get("open_order_demand_sheets", 0))] if d.get("open_order_demand_sheets") else []
        self.pos: dict[str, dict] = {}      # 발주 id → {수량, 도착, 받음, 출처}
        self.memory: dict | None = None     # 마지막으로 알린 {단계, 결정}

    def incoming(self, now: datetime) -> list[tuple[float, float]]:
        return [(p["수량"], (p["도착"] - now).total_seconds() / 86400) for p in self.pos.values() if not p["받음"]]

    def receive(self, pid: str):
        p = self.pos.get(pid)
        if p and not p["받음"]:            # 입고는 한 번만 현재고에 더한다
            self.on_hand += p["수량"]
            p["받음"] = True

    def view(self, now: datetime) -> dict:
        p = self.profile if self.unit == "장" else {**self.profile, "단위": self.unit}
        return ol.outlook(self.on_hand, self.daily, self.suppliers, p, self.incoming(now), self.orders, now)


def make_tools(m: Morning, check: dict, now: datetime, actions: list):
    @tool
    def check_outlook() -> str:
        """오늘 아침 재고 전망: 하루 사용량, 가용 재고, 소진까지 남은 날, 공급처별 마감까지 남은 날·단가, 신호등 단계, 추천 발주."""
        v = m.view(now)
        return json.dumps({"원판": m.size, "단위": m.unit, "사용량_출처": m.usage_source, **{k: x for k, x in v.items() if k != "발주안"}},
                          ensure_ascii=False)

    @tool
    def plan_purchase() -> str:
        """발주안: 공급처마다 발주 수량·도착 예정·금액·마감까지 남은 날·소진 전에 오는지, 그리고 추천 1개와 이유 (코드 계산)."""
        v = m.view(now)
        if v["발주안"] is None:
            return json.dumps({"원판": m.size, "단계": v["단계"], "발주안": "필요 없음(충분)"}, ensure_ascii=False)
        return json.dumps({"원판": m.size, "단계": v["단계"], "후보": v["발주안"], "추천": v["추천"]}, ensure_ascii=False)

    @tool
    def request_purchase(supplier: str, quantity: int, reason: str) -> str:
        """발주 요청서를 공급처로 보낸다(바깥 행동 — 실행 전 사용자 승인 필요). supplier=공급처 이름, quantity=수량(check_outlook 의 단위)."""
        s = next((x for x in m.suppliers if x.name == supplier or x.id == supplier), None)
        if s is None:
            return f"모르는 공급처: {supplier}. check_outlook 의 공급처 이름을 쓰세요."
        pid = f"PO-{check['id']}"
        arrive = now + timedelta(days=s.lead_days) - timedelta(minutes=1)   # 납기 n일 = n일 뒤 아침 점검 전 도착 (A 확정 ⑥)
        m.pos[pid] = {"수량": float(quantity), "도착": arrive, "받음": False, "출처": "비서 발주"}
        m.out.mkdir(exist_ok=True)
        p = m.out / f"발주요청_{check['id']}_{m.item['id']}.md"
        u = m.unit
        p.write_text(f"# {m.kind} 발주 요청\n\n- {m.kind}: {m.size}\n- 공급처: {s.name} (납기 {s.lead_days:g}일, {u}당 {s.unit_price:,}원)\n"
                     f"- 수량: {quantity}{u} (약 {quantity * s.unit_price:,}원)\n- 도착 예정: {arrive:%m/%d} 아침 점검 전\n"
                     f"- 점검: {check['id']} {now:%m/%d %H:%M}\n- 사유: {reason}\n", "utf-8")
        actions.append({"행동": "발주 요청 보냄", "공급처": s.name, "수량": quantity, "금액": quantity * s.unit_price,
                        "파일": f"output/{p.name}"})
        return f"승인되어 발주 요청서 보냄(output/{p.name}), {arrive:%m/%d} 아침 점검 전 도착 예정"

    @tool
    def record_hold(reason: str) -> str:
        """할 일이 없거나 보류할 때 이유를 기록한다."""
        actions.append({"행동": "보류", "사유": reason})
        return "기록함"

    return [check_outlook, plan_purchase, request_purchase, record_hold]


def run_check(m: Morning, check: dict, now: datetime, model, decide, tr=None) -> dict:
    """아침 점검 한 번: 관문 → (깨우면) 에이전트 → 승인 → 기록."""
    for pid, p in m.pos.items():                     # 비서가 낸 발주는 도착 시각이 지나면 입고
        if p["출처"] == "비서 발주" and p["도착"] <= now:
            m.receive(pid)
    v = m.view(now)
    wake, why = ol.should_wake(v["단계"], m.memory)
    if v["단계"] == "충분":
        m.memory = None                              # 충분해지면 잊음 → 다음에 나빠지면 다시 알림
    rec = {"이벤트": {"id": check["id"], "시각": check["at"], "종류": "아침 점검"},
           "관문": {"판정": why, "깨움": wake, **{k: v[k] for k in ("단계", "신호", "현재고", "입고_예정_반영", "가용", "소진까지_일")},
                    "싼_곳_마감까지_일": min(v["공급처"], key=lambda s: (s["단가"], s["납기_일"]))["마감까지_일"],
                    "공급처": v["공급처"], "추천": v["추천"]},
           "승인": [], "행동": []}
    if not wake:
        rec["최종"] = f"{why} — 소진까지 {v['소진까지_일']}일, 싼 곳 마감까지 {rec['관문']['싼_곳_마감까지_일']}일"
        return rec

    actions: list = []
    agent = create_deep_agent(model=model, tools=make_tools(m, check, now, actions),
                              system_prompt=SYSTEM.format(**{**ol.settings(m.profile), **m.profile, **m.words}),
                              interrupt_on={"request_purchase": {"allowed_decisions": ["approve", "reject"]}},
                              checkpointer=MemorySaver(), name="glass-morning-check")
    cfg = {"configurable": {"thread_id": f"{check['id']}-{m.item['id']}-{m.profile.get('성향', '')}"}, "run_name": f"아침 점검 {check['id']}",
           "tags": (tr.tags if tr else lambda *x: ["glass-agent", *x])("아침 점검", v["단계"], m.profile.get("성향", "")),
           "metadata": (tr.metadata if tr else dict)(check=check, gate=why, 성향=m.profile.get("성향", ""))}
    msg = (f"[아침 점검 {check['id']} {now:%m/%d %H:%M}] {m.kind} {m.size} 재고 전망이 '{v['단계']}' 단계입니다 "
           f"(관문: {why}). 확인하고 필요하면 발주를 요청해 주세요.")
    with collect_runs() as runs:
        result = agent.invoke({"messages": [{"role": "user", "content": msg}]}, cfg)
        decision = None
        while result.get("__interrupt__"):
            decisions = []
            for a in result["__interrupt__"][0].value["action_requests"]:
                ok = decide(check, a)
                decision = "승인" if ok else "거절"
                rec["승인"].append({"요청": a["name"], "인자": a["args"], "결정": decision})
                decisions.append({"type": "approve"} if ok else
                                 {"type": "reject", "message": f"{m.words['부름']}이 발주를 거절함. 다시 요청하지 말고 보류 사유를 기록할 것."})
            result = agent.invoke(Command(resume={"decisions": decisions}), cfg)
    ids = [str(r.id) for r in runs.traced_runs if r.name == cfg["run_name"]]   # 이벤트 단위 실행만 (승인 전·후 각 1건)
    rec["LangSmith"] = {"프로젝트": tr.project if tr and tr.on else None, "실행": ids, "링크": tr.links(ids) if tr else []}
    m.memory = {"단계": v["단계"], "결정": decision}
    rec["도구"] = trace_of(result["messages"])
    rec["행동"] = actions
    rec["최종"] = result["messages"][-1].text
    return rec


def apply(m: Morning, ev: dict, model, decide, tr=None) -> dict | None:
    """이벤트 하나를 반영. 아침 점검이면 기록(dict), 재고만 바뀌면 None. (화면 app.py 가 한 단계씩 부름)"""
    now = t(ev["at"])
    kind = ev["type"]
    if kind == "stock_consumed":
        m.on_hand -= ev["quantity_sheets"]
    elif kind == "existing_purchase_approved":
        m.pos[ev["purchase_id"]] = {"수량": float(ev["quantity_sheets"]), "도착": t(ev["expected_at"]),
                                    "받음": False, "출처": "기존 발주"}
    elif kind == "purchase_received":
        m.pos.setdefault(ev["purchase_id"], {"수량": float(ev["quantity_sheets"]), "도착": now, "받음": False, "출처": "기존 발주"})
        m.receive(ev["purchase_id"])
    elif kind == "morning_check":
        return run_check(m, ev, now, model, decide, tr)
    else:
        raise ValueError(f"모르는 이벤트 종류: {kind}")
    return None


def events_of(spec: dict) -> list[dict]:
    return sorted(spec["demo_inputs"]["events"], key=lambda e: e["at"])


def replay(spec: dict, profile: dict, model, out: Path, decide, usage: dict | None = None, tr=None) -> list[dict]:
    """시연 이벤트를 시간 순서대로 재생. decide(check, action_request) -> 승인 여부.
    usage = usage.rate_for(...) 결과를 주면 시연 입력의 과거 사용량 대신 그 하루 사용량을 쓴다."""
    with tracing_scope(tr):
        m = Morning(spec, profile, out, usage)
        recs = [apply(m, ev, model, decide, tr) for ev in events_of(spec)]
        return [r for r in recs if r is not None]


def extend_spec(spec: dict, path: Path) -> dict:
    """'기반' 시연 입력(B의 파일)을 고치지 않고 이벤트를 더하고 점검별 승인/거절을 정한 시연 입력을 만든다."""
    if "기반" not in spec:
        return spec
    base = json.loads((path.parent / spec["기반"]).read_text("utf-8"))
    d = dict(base["demo_inputs"])
    events = [dict(e) for e in d["events"]] + [dict(e) for e in spec.get("추가_이벤트", [])]
    for e in events:
        if e.get("id") in spec.get("결정", {}):
            e["승인"] = spec["결정"][e["id"]]
    d["events"] = events
    return {**base, "name": spec.get("설명", base.get("name")), "짧은_이름": spec.get("짧은_이름"), "demo_inputs": d}


def is_morning_spec(data) -> bool:
    return isinstance(data, dict) and "demo_inputs" in data and "historical_usage" in data
