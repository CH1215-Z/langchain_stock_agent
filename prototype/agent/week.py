"""한 주 재생: 주문 흐름과 아침 점검을 한 재고·한 시간 줄로 (통합).

- 원판 재고는 두께별 대표 규격 하나 (현재고, 하루 사용량, 승인된 발주 = 입고 예정).
- 주문이 들어오면 그 주문이 쓸 원판(어림)이 전망의 '주문 보정'에 바로 들어간다 (이중 차감 '섞기', outlook.py).
- 알릴지 말지는 코드 관문 하나: 신호등 단계 + '더 나빠질 때만 다시 알림'(outlook.should_wake). 주문 이벤트에서도 같다.
- 주문 이벤트는 작업표 때문에 늘 에이전트를 깨우지만, 발주는 관문이 '알림'이라고 한 두께만 요청한다.
- 발주는 반장 승인(interrupt) 뒤에만. 승인되면 입고 예정으로 잡히고, 납기 n일 = n일 뒤 08:30(아침 점검 전) 입고 (A 확정 ⑥).
"""
from __future__ import annotations

import json
from datetime import datetime, time, timedelta
from pathlib import Path

from deepagents import create_deep_agent
from langchain_core.tools import tool
from langchain_core.tracers.context import collect_runs
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from . import build, shop
from . import outlook as ol
from . import plan as pl
from .console import tracing_scope
from .trace import trace_of

ARRIVE_AT = time(8, 30)

SYSTEM = """당신은 유리 공장 현장 반장의 개인 비서입니다.
사용자: {대상}
반장 성향: {성향} — 재고 여유 {여유_일}일, 공급처는 {공급처_선호} 우선, 작업표는 {선호}

두 가지 때에 깨워집니다. 둘 다 같은 원판 재고를 봅니다.
[주문 파일 도착]
1. read_order_file, read_previous_order 로 원문과 이전 상태를, 이전 상태가 있으면 compare_with_previous 로 바뀐 점을 봅니다.
2. check_outlook 으로 이 주문까지 넣은 원판 전망(소진까지 남은 날, 공급처별 마감)을 봅니다.
3. write_worksheet 로 작업표를 만듭니다. notes 에는 바뀐 점, 원판 전망 단계, 그리고 read_order_file 결과에 '확인할 줄'이 있을 때만 그 행 번호를 짧게 씁니다.
4. plan_purchase 를 봅니다. '알림'이 true 인 원판만 request_purchase 로 발주를 요청합니다(반장 승인 후 실행).
[아침 점검]
1. check_outlook 으로 원판 전망을 봅니다.
2. plan_purchase 를 보고 '알림'이 true 인 원판만 request_purchase 로 발주를 요청합니다.
공통:
- request_purchase 의 공급처·두께·수량은 plan_purchase 의 '추천' 그대로, reason 은 반장이 읽는 한두 문장으로 하루 사용량·가용 재고·소진까지 남은 날·마감을 도구 결과 숫자 그대로 쓰고 추천 이유 문장을 붙입니다.
- '알림'이 false 이면(충분, 이미 알린 단계, 거절 후 같은 단계) 발주를 요청하지 않고, 왜 안 하는지는 '판정' 글귀 그대로 씁니다(예: 거절 후 같은 단계).
- 이유는 지어내지 않습니다: 공급처를 고른 이유는 plan_purchase '추천'의 이유, 다른 곳을 안 고른 이유는 후보마다 적힌 이유 문장만 씁니다. 금액은 '금액_표시' 그대로(예: 1,150,000원) 씁니다.
- 도구 결과의 필드 이름(밑줄이 든 이름)과 계산식·근거 수식은 글에 옮기지 않습니다. 반장이 읽는 말로만 씁니다.
- true/false 같은 값도 그대로 쓰지 않고 말로 씁니다(예: '알림 없음'). '판정'이 '거절 후 같은 단계'라고 하면 그것이 거절 기록입니다 — 다른 도구에 기록이 없다고 덧붙이지 않습니다.
- 발주가 거절되면 다시 요청하지 말고 record_hold 로 보류 사유를 남깁니다.
- 단계가 '바닥'이면 check_outlook 의 '조치'(작업 계획 조정 필요)를 reason 과 마지막 답에 그대로 씁니다.
- read_order_file 결과에 '확인할 줄'이 없으면 확인할 줄 이야기는 notes 와 마지막 답에 아예 쓰지 않습니다('확인할 줄 없음'처럼 없다는 말도 쓰지 않음).
마지막 답은 반장에게 보내는 두세 줄입니다. 추측한 숫자를 쓰지 말고 도구 결과의 숫자만 씁니다."""


def t(s: str) -> datetime:
    return datetime.fromisoformat(s)


def is_week_spec(data) -> bool:
    return isinstance(data, dict) and "원판" in data and "이벤트" in data


class Week:
    """한 주 동안의 재고·주문·발주 상태."""

    def __init__(self, spec: dict, profile: dict, root: Path, out: Path, usage: dict[float, float] | None = None):
        self.spec, self.profile, self.root, self.out = spec, profile, root, out
        self.sheets: dict[float, dict] = {}
        for s in spec["원판"]:
            th = float(s["두께"])
            daily = (usage or {}).get(th) or s["하루_사용"]["장"] / s["하루_사용"]["일"]
            self.sheets[th] = {"폭": float(s["폭"]), "높이": float(s["높이"]), "현재고": float(s["현재고"]), "하루": daily}
        self.suppliers_path = root / spec.get("공급처", "data/suppliers.json")
        self.state = shop.State(out / "_한주_상태_저장안함.json")   # 메모리에서만 씀
        self.pos: dict[str, dict] = {}                 # 발주 id → {두께, 수량, 도착, 받음, 공급처}
        self.memory: dict[float, dict | None] = {th: None for th in self.sheets}
        self.pending: tuple[str, list] | None = None   # 지금 처리 중인 주문 (아직 state 에 안 넣음)

    def label(self, th: float) -> str:
        s = self.sheets[th]
        return f"{th:g}T {s['폭']:g}x{s['높이']:g}"

    def suppliers(self, th: float) -> list[pl.Supplier]:
        return pl.load_suppliers(self.suppliers_path, th)

    def stock(self) -> dict[float, dict]:
        """작업표·build.Run 이 쓰는 모양 (두께 → 폭, 높이, 수량, 하루 사용량 — 여유 장수 계산용)."""
        return {th: {"폭": s["폭"], "높이": s["높이"], "수량": int(s["현재고"]), "하루": s["하루"]}
                for th, s in self.sheets.items()}

    def order_sheets(self, th: float) -> dict[str, int]:
        """진행 중 주문마다 이 두께 원판이 몇 장 필요한지 (어림). 작업 완료한 주문은 뺌."""
        s = self.sheets[th]
        orders = {oid: self.state.order_rows(oid) for oid, o in self.state.d["orders"].items() if not o.get("완료")}
        if self.pending:
            orders[self.pending[0]] = self.pending[1]
        out = {}
        for oid, rows in orders.items():
            pieces = [(r.w, r.h) for r in rows if r.t == th and shop.fits(r.w, r.h, s["폭"], s["높이"])   # 큰 조각은 확인할 줄로
                      for _ in range(r.qty)]
            if pieces:
                out[oid] = shop.sheets_needed(pieces, s["폭"], s["높이"])
        return out

    def receive_due(self, now: datetime) -> list[str]:
        got = []
        for pid, p in self.pos.items():
            if not p["받음"] and p["도착"] <= now:
                self.sheets[p["두께"]]["현재고"] += p["수량"]
                p["받음"] = True
                got.append(f"{pid} {p['두께']:g}T {p['수량']:g}장 입고")
        return got

    def view(self, th: float, now: datetime) -> dict:
        s = self.sheets[th]
        incoming = [(p["수량"], (p["도착"] - now).total_seconds() / 86400)
                    for p in self.pos.values() if p["두께"] == th and not p["받음"]]
        v = ol.outlook(s["현재고"], s["하루"], self.suppliers(th), self.profile, incoming,
                       list(self.order_sheets(th).values()), now)
        v["주문별_원판"] = self.order_sheets(th)
        return v

    def gate(self, now: datetime) -> dict[float, dict]:
        """두께마다 전망과 알림 판단."""
        out = {}
        for th in self.sheets:
            v = self.view(th, now)
            wake, why = ol.should_wake(v["단계"], self.memory[th])
            out[th] = {"전망": v, "알림": wake, "판정": why}
        return out


def summary_of(g: dict, w: Week) -> dict:
    """기록용: 두께마다 관문 숫자."""
    out = {}
    for th, x in g.items():
        v = x["전망"]
        cheap = min(v["공급처"], key=lambda s: (s["단가"], s["납기_일"]))
        out[w.label(th)] = {"단계": v["단계"], "신호": v["신호"], "알림": x["알림"], "판정": x["판정"],
                            "현재고": v["현재고"], "입고_예정_반영": v["입고_예정_반영"], "주문_보정": v["주문_보정"]["뺄_장"],
                            "가용": v["가용"], "소진까지_일": v["소진까지_일"], "싼_곳_마감까지_일": cheap["마감까지_일"],
                            "추천": v["추천"] if x["알림"] else None}
    return out


def make_tools(w: Week, ev: dict, now: datetime, g: dict, actions: list, run: build.Run | None):
    @tool
    def check_outlook() -> str:
        """원판 재고 전망(코드 계산): 하루 사용량, 현재고, 입고 예정, 진행 중 주문 보정, 가용, 소진까지 남은 날, 공급처별 마감·단가, 신호등 단계.
        주문별_원판 = 진행 중 주문마다 그 조각들을 놓는 데 드는 원판 장수(어림, 조각 수가 아님)."""
        keep = ("단계", "신호", "조치", "하루_사용", "현재고", "입고_예정_반영", "주문_보정", "주문별_원판", "가용", "소진까지_일", "공급처")
        return json.dumps({w.label(th): {k: x["전망"][k] for k in keep} for th, x in g.items()}, ensure_ascii=False)

    @tool
    def plan_purchase() -> str:
        """발주안(코드 계산): 원판마다 알릴지(알림, 판정)와, 알릴 때만 공급처별 후보·추천과 이유."""
        out = {}
        for th, x in g.items():
            v = x["전망"]
            out[w.label(th)] = {"두께": th, "단계": v["단계"], "알림": x["알림"], "판정": x["판정"],
                                "추천": v["추천"] if x["알림"] else None, "후보": v["발주안"] if x["알림"] else None}
        return json.dumps(out, ensure_ascii=False)

    @tool
    def request_purchase(supplier: str, thickness: float, quantity: int, reason: str) -> str:
        """원판 발주 요청서를 공급처로 보낸다(바깥 행동 — 실행 전 반장 승인 필요). supplier=공급처 이름, thickness=두께(mm), quantity=장수."""
        th = float(thickness)
        if th not in w.sheets:
            return f"재고 목록에 없는 두께: {thickness}"
        s = next((x for x in w.suppliers(th) if x.name == supplier or x.id == supplier), None)
        if s is None:
            return f"모르는 공급처: {supplier}. plan_purchase 의 공급처 이름을 쓰세요."
        pid = f"PO-{ev['id']}-{th:g}T"
        arrive = datetime.combine(now.date() + timedelta(days=s.lead_days), ARRIVE_AT, now.tzinfo)
        w.pos[pid] = {"두께": th, "수량": float(quantity), "도착": arrive, "받음": False, "공급처": s.name}
        w.out.mkdir(parents=True, exist_ok=True)
        p = w.out / f"발주요청_{ev['id']}_{th:g}T.md"
        p.write_text(f"# 원판 발주 요청\n\n- 원판: {w.label(th)}\n- 공급처: {s.name} (납기 {s.lead_days:g}일, 장당 {s.unit_price:,}원)\n"
                     f"- 수량: {quantity}장 (약 {quantity * s.unit_price:,}원)\n- 도착 예정: {arrive:%m/%d %H:%M}\n"
                     f"- 이벤트: {ev['id']} {now:%m/%d %H:%M} {ev.get('설명', '')}\n- 사유: {reason}\n", "utf-8")
        shown = p.relative_to(w.root) if p.is_relative_to(w.root) else p
        actions.append({"행동": "발주 요청 보냄", "두께": th, "공급처": s.name, "수량": quantity,
                        "금액": quantity * s.unit_price, "도착": f"{arrive:%m/%d %H:%M}", "파일": f"{shown}"})
        return f"승인되어 발주 요청서 보냄({shown}), {arrive:%m/%d %H:%M} 도착 예정"

    @tool
    def record_hold(reason: str) -> str:
        """할 일이 없거나 보류할 때 이유를 기록한다."""
        actions.append({"행동": "보류", "사유": reason})
        return "기록함"

    tools = [check_outlook, plan_purchase, request_purchase, record_hold]
    if run is not None:     # 주문 이벤트: 주문 읽기·비교·작업표 도구는 주문 흐름(build.py) 것을 그대로
        keep = {"read_order_file", "read_previous_order", "compare_with_previous", "write_worksheet"}
        tools = [x for x in build.make_tools(run) if x.name in keep] + tools
    return tools


def run_event(w: Week, ev: dict, model, decide, tr=None) -> dict:
    now = t(ev["시각"])
    rec = {"이벤트": {k: ev[k] for k in ("id", "시각", "종류", "설명") if k in ev}}
    got = w.receive_due(now)
    if got:
        rec["입고"] = got
    kind = ev["종류"]

    if kind == "사용":
        th = float(ev.get("두께") or next(iter(w.sheets)))
        w.sheets[th]["현재고"] -= ev["장"]
        rec["최종"] = f"{w.label(th)} {ev['장']}장 사용 → 현재고 {w.sheets[th]['현재고']:g}장"
        return rec
    if kind == "입고":
        th = float(ev["두께"])
        w.sheets[th]["현재고"] += ev["장"]
        rec["최종"] = f"{w.label(th)} {ev['장']}장 입고 → 현재고 {w.sheets[th]['현재고']:g}장"
        return rec
    if kind == "작업 완료":
        oid = ev["주문"]
        used = {th: w.order_sheets(th).get(oid, 0) for th in w.sheets}
        for th, n in used.items():
            w.sheets[th]["현재고"] -= n
        w.state.d["orders"][oid]["완료"] = True
        rec["최종"] = f"주문 {oid} 작업 완료 — " + ", ".join(f"{w.label(th)} {n}장 씀(현재고 {w.sheets[th]['현재고']:g}장)"
                                                    for th, n in used.items() if n) + ", 진행 중 주문에서 뺌"
        return rec

    run = None
    if kind == "주문":
        og = shop.gate({**ev, "종류": "주문"}, w.state, w.root / "samples", w.root / "data" / "stock.csv", 0)
        rec["주문_관문"] = {k: og[k] for k in ("판정", "주문", "사유") if k in og}
        if not og["깨움"]:
            rec["관문"] = summary_of(w.gate(now), w)
            rec["최종"] = f"{og['판정']}: {og.get('사유', '')}"
            return rec
        run = build.Run(w.root, ev, w.state, w.profile, w.stock())
        run.out = w.out                              # 성향별 비교 때 작업표가 서로 덮어쓰지 않게
        w.pending = (run.oid, run.rows)
    elif kind != "아침 점검":
        raise ValueError(f"모르는 이벤트 종류: {kind}")

    g = w.gate(now)
    rec["관문"] = summary_of(g, w)
    for th, x in g.items():
        if x["전망"]["단계"] == "충분":
            w.memory[th] = None                      # 충분해지면 잊음 → 다음에 나빠지면 다시 알림
    wake = kind == "주문" or any(x["알림"] for x in g.values())
    if not wake:
        rec["최종"] = "침묵 — " + "; ".join(f"{w.label(th)} {x['판정']}, 소진까지 {x['전망']['소진까지_일']}일"
                                          for th, x in g.items())
        return rec

    actions: list = []
    agent = create_deep_agent(model=model, tools=make_tools(w, ev, now, g, actions, run),
                              system_prompt=SYSTEM.format(**{**ol.settings(w.profile), **w.profile}),
                              interrupt_on={"request_purchase": {"allowed_decisions": ["approve", "reject"]}},
                              checkpointer=MemorySaver(), name="glass-week")
    who = w.profile.get("성향", w.profile.get("선호", ""))
    cfg = {"configurable": {"thread_id": f"{ev['id']}-{who}"}, "run_name": f"한 주 {ev['id']} {kind}",
           "tags": (tr.tags if tr else lambda *x: ["glass-agent", *x])("한 주", kind, who,
                                                                         *{x['전망']['단계'] for x in g.values()}),
           "metadata": (tr.metadata if tr else dict)(event=ev, 성향=who)}
    gate_text = "; ".join(f"{w.label(th)} {x['전망']['단계']}({x['판정']})" for th, x in g.items())
    if run is not None:
        msg = (f"[한 주 {ev['id']} {now:%m/%d %H:%M}] 주문 파일 도착: {ev['파일']} "
               f"(주문 {run.oid}, {rec['주문_관문']['판정']}). 원판 전망 관문: {gate_text}. 처리해 주세요.")
    else:
        msg = f"[한 주 {ev['id']} {now:%m/%d %H:%M}] 아침 점검. 원판 전망 관문: {gate_text}. 확인하고 필요하면 발주를 요청해 주세요."
    rec["승인"] = []
    decided: dict[float, str] = {}
    with collect_runs() as runs:
        result = agent.invoke({"messages": [{"role": "user", "content": msg}]}, cfg)
        while result.get("__interrupt__"):
            decisions, notes = [], []
            for a in result["__interrupt__"][0].value["action_requests"]:
                ok = decide(ev, a)
                d = "승인" if ok else "거절"
                decided[float(a["args"].get("thickness", 0))] = d
                rec["승인"].append({"요청": a["name"], "인자": a["args"], "결정": d})
                decisions.append({"type": "approve"} if ok else
                                 {"type": "reject", "message": "반장이 발주를 거절함. 다시 요청하지 말고 보류 사유를 기록할 것."})
                notes.append((a["args"], ok))
            result = agent.invoke(Command(resume={"decisions": decisions}), cfg)
            if run is not None:                     # A 결정 '가': 작업표에 처리 결과 1줄
                when = f"{now:%m/%d %H:%M}"           # 재생 중에는 이벤트 시각 (실제 운영이면 결정한 시각)
                for args, ok in notes:
                    rec.setdefault("작업표_기록", []).append(build.note_decision(run, args, ok, when))
    ids = [str(r.id) for r in runs.traced_runs if r.name == cfg["run_name"]]
    rec["LangSmith"] = {"프로젝트": tr.project if tr and tr.on else None, "실행": ids, "링크": tr.links(ids) if tr else []}

    for th, x in g.items():                         # 알린 원판은 단계·결정을 기억 (같은 단계면 다시 안 물음)
        if x["알림"]:
            w.memory[th] = {"단계": x["전망"]["단계"], "결정": decided.get(th)}
    if run is not None:
        w.state.put_order(run.oid, ev["파일"], run.rows)
        w.pending = None
    rec["도구"] = trace_of(result["messages"])
    rec["행동"] = actions
    rec["최종"] = result["messages"][-1].text
    return rec


def replay(spec: dict, profile: dict, model, root: Path, out: Path, decide, usage: dict | None = None, tr=None) -> list[dict]:
    """한 주 이벤트를 시간 순서대로. decide(event, action_request) -> 승인 여부."""
    w = Week(spec, profile, root, out, usage)
    with tracing_scope(tr):
        return [run_event(w, ev, model, decide, tr) for ev in sorted(spec["이벤트"], key=lambda e: t(e["시각"]))]
