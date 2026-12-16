"""Deep Agent: 주문 이벤트 하나를 받아 원문·이전 상태를 읽고, 작업표를 만들고, 모자라면 발주를 (승인 받고) 요청한다."""
from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from deepagents import create_deep_agent
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver

from . import plan as pl
from . import shop

SYSTEM = """당신은 유리 공장 현장 반장의 개인 비서입니다.
사용자: {대상}
목표: {목표}
반장 성향: {성향} — {설명}
작업표 순서: {선호}. 원판 여유: 사용 기록이 있으면 {여유_일}일치, 없으면 {재고_여유_장}장 (check_stock 결과의 '여유')

주문서 변환기가 저장한 주문 파일이 도착하면 다음 순서로 일합니다.
1. read_order_file 로 원문을, read_previous_order 로 같은 주문의 이전 상태를 확인합니다.
2. 이전 상태가 있으면 compare_with_previous 로 무엇이 바뀌었는지 확인합니다.
3. check_stock 으로 진행 중인 모든 주문 기준 두께별 원판이 모자라는지 확인합니다.
4. write_worksheet 로 현장에서 바로 쓸 작업표를 만듭니다. notes 에는 반장이 알아야 할 것만 짧게 씁니다(바뀐 점, 모자라는 원판, 확인할 것).
   read_order_file 에 '확인할 줄'이 있으면 몇 행을 확인해야 하는지 notes 와 마지막 답에 꼭 씁니다(행 번호는 도구 결과 그대로). 없으면 확인할 줄 이야기는 아예 쓰지 않습니다.
5. 원판이 모자라면 plan_purchase 로 발주안(두께별 더 필요한 장수 = 부족 − 이미 승인된 발주, 공급처별 도착·금액, 추천)을 봅니다.
   '더_필요'가 0보다 큰 두께만 request_purchase 로 발주를 요청합니다(사람 승인 후 실행).
   공급처·두께·수량은 plan_purchase 의 '추천' 그대로 씁니다.
   이유는 지어내지 않습니다: 공급처를 고른 이유는 plan_purchase '추천'의 이유, 다른 곳을 안 고른 이유는 후보의 '안_고른_이유'만 씁니다. 금액은 '금액_표시' 그대로(예: 1,150,000원) 씁니다.
6. 할 일이 없으면 record_hold 로 이유만 남기고 끝냅니다. 발주가 거절되면 다시 요청하지 말고 record_hold 로 보류 사유를 남깁니다.
마지막 답은 반장에게 보내는 두세 줄 요약입니다. 추측한 숫자를 쓰지 말고 도구 결과의 숫자만 씁니다."""


class Run:
    """이벤트 하나를 처리하는 동안 도구들이 같이 쓰는 것."""

    def __init__(self, root: Path, event: dict, state: shop.State, profile: dict, stock: dict | None = None):
        self.root, self.event, self.state, self.profile = root, event, state, profile
        self.path = root / "samples" / event["파일"]
        self.rows, self.problems, self.sheet = shop.read_order_checked(self.path)
        self.oid = shop.order_id(self.rows, self.path)
        self.stock = stock or shop.read_stock(root / "data" / "stock.csv")
        self.out = root / "output"
        self.suppliers_path = root / "data" / "suppliers.json"
        self.actions: list[dict] = []     # 기록용: 실제로 실행된 바깥 행동 / 보류
        self.margin = shop.margins(profile, self.stock)   # 두께별 여유 장수
        self.problems += shop.too_big(self.rows, self.stock)


def card(profile: dict) -> str:
    """반장 카드: 이 비서가 어떤 기준으로 판단하는지 한 줄 (실행 첫 화면·작업표 맨 위)."""
    return (f"👷 반장 성향: {profile.get('성향', '-')} — 여유 {profile.get('여유_일', 1)}일"
            f"(사용 기록 없는 원판은 {profile.get('재고_여유_장', 0)}장), 공급처 {profile.get('공급처_선호', '싼 곳')} 우선, "
            f"작업표 {profile.get('선호', '-')}")


def shown(run: Run, p: Path) -> str:
    """사람에게 보여 줄 파일 경로 (prototype 폴더 기준)."""
    return str(p.relative_to(run.root)) if p.is_relative_to(run.root) else str(p)


def purchase_plan(run: Run) -> dict:
    """두께별 발주안. 더 필요 = 부족 − 이미 승인된 같은 두께 발주(아직 입고 전) 수량."""
    rows = run.state.active_rows((run.oid, run.rows))
    short = shop.shortage(rows, run.stock, run.margin)
    prefer = run.profile.get("공급처_선호", "싼 곳")
    out = {}
    for t, v in short.items():
        if not v["부족"]:
            continue
        bought = run.state.d["purchases"].get(f"{t:g}", {})
        have = bought["수량"] if bought.get("상태") == "승인" else 0
        more = max(0, v["부족"] - have)
        item = {"부족": v["부족"], "승인된_발주": have, "더_필요": more, "원판": v["원판"]}
        sups = pl.load_suppliers(run.suppliers_path, t)
        if more and sups:
            item |= pl.for_shortage(more, sups, prefer)
        elif more:
            item["메모"] = "이 두께의 공급처 단가가 data/suppliers.json 에 없음"
        out[f"{t:g}T"] = item
    return out


def note_decision(run: Run, args: dict, ok: bool, when: str) -> str:
    """A 결정 '가': 승인·거절 직후 코드가 작업표 맨 아래에 처리 결과 1줄을 덧붙인다 (LLM 관여 없음)."""
    p = run.out / f"작업표_{run.oid}.md"
    line = (f"- {args.get('thickness', 0):g}T {args.get('quantity')}장 발주 ({args.get('supplier', '공급처 미정')}) — "
            f"{'승인됨' if ok else '거절됨(보류)'} {when}")
    run.out.mkdir(exist_ok=True)
    text = p.read_text("utf-8") if p.exists() else f"# 재단 작업표 — {run.oid}\n"
    if "## 발주 처리 기록" not in text:
        text = text.rstrip("\n") + "\n\n## 발주 처리 기록\n\n"
    p.write_text(text + line + "\n", "utf-8")
    return line


def make_tools(run: Run):
    def table(rows):
        return "\n".join(f"- {r.qty}장 {r.w:g}x{r.h:g} {r.t or '?'}T {r.material} {r.note}".rstrip() for r in rows)

    @tool
    def read_order_file() -> str:
        """지금 도착한 주문 파일(주문서 변환기 출력, csv 또는 xlsx)의 줄과, 읽다가 확인이 필요했던 줄(행 번호)을 읽는다."""
        where = f" ({run.sheet} 시트)" if run.sheet else ""
        text = f"파일 {run.path.name}{where}, 주문 {run.oid}, 고객 {run.rows[0].customer}\n" + table(run.rows)
        if run.problems:
            text += f"\n확인할 줄 {len(run.problems)}개:\n" + "\n".join(
                f"- {p['행']}행: {p['내용']} → {p['처리']}" for p in run.problems)
        return text

    @tool
    def read_previous_order() -> str:
        """같은 주문번호로 이전에 처리한 주문 줄과, 두께별 발주 건 상태를 읽는다."""
        prev = run.state.order_rows(run.oid)
        p = json.dumps(run.state.d["purchases"], ensure_ascii=False)
        if prev is None:
            return f"주문 {run.oid}: 이전 기록 없음(신규). 발주 건: {p}"
        return f"주문 {run.oid} 이전 기록({run.state.d['orders'][run.oid]['file']}):\n{table(prev)}\n발주 건: {p}"

    @tool
    def compare_with_previous() -> str:
        """이전 주문과 지금 주문의 줄 단위 변경점(추가·수량·삭제)."""
        return json.dumps(shop.diff(run.state.order_rows(run.oid), run.rows), ensure_ascii=False)

    @tool
    def check_stock() -> str:
        """진행 중인 모든 주문(지금 주문 포함) 기준으로 두께별 필요 원판 수(어림), 재고, 부족 수(여유 장수 포함)."""
        rows = run.state.active_rows((run.oid, run.rows))
        s = shop.shortage(rows, run.stock, run.margin)
        return json.dumps({f"{t:g}T": v for t, v in s.items()}, ensure_ascii=False)

    @tool
    def write_worksheet(notes: str) -> str:
        """현장용 작업표(md)를 output/ 에 쓴다. 바뀐 줄 표시, 선호에 맞춘 순서, 두께별 원판. notes = 반장에게 알릴 것."""
        changes = {tuple(d["줄"][k] for k in ("w", "h", "t", "material", "note")): d
                   for d in shop.diff(run.state.order_rows(run.oid), run.rows)}
        rows = list(run.rows)
        if run.profile.get("선호") == "긴급 우선":
            rows.sort(key=lambda r: ("긴급" not in r.note, r.t or 0, -(r.w * r.h)))
            how = "긴급 먼저, 그 다음 두께·큰 조각 순"
        else:   # 원판 절약: 두께별로 모아 큰 조각부터 (같은 원판에 같이 놓이게)
            rows.sort(key=lambda r: (r.t or 0, -(r.w * r.h)))
            how = "두께별로 모아 큰 조각부터 (원판 절약)"
        stock = shop.shortage(run.state.active_rows((run.oid, run.rows)), run.stock, run.margin)
        lines = [f"# 재단 작업표 — {run.oid} ({rows[0].customer})", "",
                 f"- 받은 파일: `{run.path.name}` · 이벤트 {run.event['id']} {run.event['시각']}",
                 f"- {card(run.profile)}",
                 f"- 순서: {how}", "",
                 "| 순서 | 수량 | 폭 | 높이 | 두께 | 재질 | 비고 | 랙 | 변경 |", "|---|---|---|---|---|---|---|---|---|"]
        for i, r in enumerate(rows, 1):
            d = changes.get(r.key())
            mark = "" if not d or d["변경"] == "신규" else ("★ 추가" if d["변경"] == "추가" else f"★ 수량 {d['이전']}→{d['지금']}")
            lines.append(f"| {i} | {r.qty} | {r.w:g} | {r.h:g} | {format(r.t, 'g') if r.t else '?'} | {r.material} | {r.note} | {r.rack} | {mark} |")
        gone = [d for d in changes.values() if d["변경"] == "삭제"]
        for d in gone:
            r = d["줄"]
            lines.append(f"| - | ~~{r['qty']}~~ | ~~{r['w']:g}~~ | ~~{r['h']:g}~~ | {r['t']} | {r['material']} | {r['note']} | | ★ 삭제 |")
        lines += ["", "## 원판 (진행 중 주문 전체 기준, 어림)", "", "| 두께 | 원판 | 필요 | 여유 | 재고 | 부족 |", "|---|---|---|---|---|---|"]
        for t, v in stock.items():
            lines.append(f"| {t:g}T | {v['원판']} | {v['필요']} | {v.get('여유', 0)} | {v['재고']} | {'**' + str(v['부족']) + '**' if v['부족'] else 0} |")
        if run.problems:     # 입력 오류는 코드가 그대로 적는다 (LLM 이 빠뜨려도 남게)
            lines += ["", f"## 확인할 줄 (`{run.path.name}`" + (f" {run.sheet} 시트" if run.sheet else "") + ")", "",
                      "| 행 | 내용 | 처리 |", "|---|---|---|"]
            lines += [f"| {p['행']} | {p['내용']} | {p['처리']} |" for p in run.problems]
        lines += ["", "## 알릴 것", "", notes.strip(), "",
                  f"> 원판 수는 어림입니다. 실제 배치·절단선은 재단 프로그램의 최적화로 만드세요(같이 만든 `주문_{run.oid}.csv`를 재단 프로그램의 주문서 가져오기로 읽으면 다시 입력할 필요가 없습니다)."]
        run.out.mkdir(exist_ok=True)
        p = run.out / f"작업표_{run.oid}.md"
        p.write_text("\n".join(lines), "utf-8")
        # 같은 순서로 Cutting Pro '주문서 가져오기'가 읽는 csv (주문서 변환기와 같은 칸 이름)
        c = run.out / f"주문_{run.oid}.csv"
        with open(c, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["수량", "폭", "높이", "두께", "고객", "주문", "재질", "비고", "랙", "조각번호"])
            for r in rows:
                w.writerow([r.qty, f"{r.w:g}", f"{r.h:g}", f"{r.t:g}" if r.t else "", r.customer, r.order, r.material, r.note, r.rack, r.piece])
        return f"작업표 저장: {shown(run, p)}, 재단 프로그램용 파일: {shown(run, c)}"

    @tool
    def plan_purchase() -> str:
        """발주안(코드 계산): 두께별 부족, 이미 승인된 발주, 더 필요한 장수, 공급처별 도착·단가·금액, 추천 공급처와 이유."""
        return json.dumps(purchase_plan(run), ensure_ascii=False)

    @tool
    def request_purchase(supplier: str, thickness: float, quantity: int, reason: str) -> str:
        """원판 발주 요청서를 공급처로 보낸다(바깥 행동 — 실행 전 반장 승인 필요). supplier=공급처 이름, thickness=두께(mm), quantity=장수."""
        sups = pl.load_suppliers(run.suppliers_path, float(thickness))
        sp = next((x for x in sups if x.name == supplier or x.id == supplier), None)
        if sp is None:
            return f"모르는 공급처: {supplier}. plan_purchase 의 공급처 이름을 쓰세요."
        s = run.stock.get(float(thickness), {})
        size = f'{s.get("폭", 0):g}x{s.get("높이", 0):g}' if s else "확인 필요"
        run.out.mkdir(exist_ok=True)
        p = run.out / f"발주요청_{run.oid}_{thickness:g}T.md"
        p.write_text(f"# 원판 발주 요청\n\n- 두께: {thickness:g}T\n- 원판: {size}\n- 수량: {quantity}장\n"
                     f"- 공급처: {sp.name} (납기 {sp.lead_days:g}일, 장당 {sp.unit_price:,}원)\n"
                     f"- 금액: 약 {quantity * sp.unit_price:,}원\n- 도착 예정: {pl.arrival(None, sp.lead_days)}\n"
                     f"- 관련 주문: {run.oid}\n- 사유: {reason}\n", "utf-8")
        run.state.d["purchases"][f"{thickness:g}"] = {"상태": "승인", "수량": quantity, "주문": run.oid, "공급처": sp.name}
        run.actions.append({"행동": "발주 요청 보냄", "두께": thickness, "공급처": sp.name, "수량": quantity,
                            "금액": quantity * sp.unit_price, "파일": f"output/{p.name}"})
        return f"승인되어 발주 요청서 보냄(output/{p.name}), {sp.name} {pl.arrival(None, sp.lead_days)} 도착 예정"

    @tool
    def record_hold(reason: str) -> str:
        """할 일이 없거나 보류할 때 이유를 기록한다."""
        run.actions.append({"행동": "보류", "사유": reason})
        return "기록함"

    return [read_order_file, read_previous_order, compare_with_previous, check_stock, write_worksheet, plan_purchase,
            request_purchase, record_hold]


def build(run: Run, model):
    return create_deep_agent(
        model=model,
        tools=make_tools(run),
        system_prompt=SYSTEM.format(**{"성향": "-", "설명": "-", "여유_일": 1, "재고_여유_장": 0, **run.profile}),
        interrupt_on={"request_purchase": {"allowed_decisions": ["approve", "reject"]}},
        checkpointer=MemorySaver(),
        name="glass-shop-assistant",
    )
