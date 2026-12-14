"""API 키 없이 흐름을 확인하는 대본 모델(시험·오프라인 시연용). 실제 제출은 --model 로 진짜 LLM을 쓴다.

정해진 순서로 도구를 부르고, check_stock 결과를 보고 발주 여부만 고른다.
"""
from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

ORDER = ["read_order_file", "read_previous_order", "compare_with_previous", "check_stock"]


class OfflineModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "offline-script"

    def bind_tools(self, tools: Any, **kw: Any):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kw) -> ChatResult:
        last_h = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        done = [m for m in messages[last_h:] if isinstance(m, ToolMessage)]
        names = [m.name for m in done]
        res = {m.name: str(m.content) for m in done}

        def call(name, **args):
            n = len(messages)
            return ChatResult(generations=[ChatGeneration(message=AIMessage(
                content="", tool_calls=[{"name": name, "args": args, "id": f"c{n}_{name}"}]))])

        def say(text):
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

        if str(messages[last_h].content).startswith("[아침 점검"):
            return self._morning(messages, last_h, done, names, res, call, say)

        for step in ORDER:
            if step not in names:
                return call(step)

        stock = json.loads(res["check_stock"])
        m = re.search(r"발주 건: (\{.*\})", res["read_previous_order"])
        bought = json.loads(m.group(1)) if m else {}
        short = {t: v for t, v in stock.items() if v["부족"]}
        todo = {t: v for t, v in short.items()
                if not (bought.get(t[:-1], {}).get("상태") == "승인" and bought[t[:-1]]["수량"] >= v["부족"])}

        if "write_worksheet" not in names:
            changes = json.loads(res["compare_with_previous"])
            ch = [c for c in changes if c["변경"] != "신규"]
            notes = []
            if ch:
                notes.append("바뀐 줄 " + str(len(ch)) + "개(★ 표시).")
            for t, v in short.items():
                notes.append(f"{t} 원판 {v['부족']}장 부족(필요 {v['필요']}, 재고 {v['재고']}).")
            return call("write_worksheet", notes=" ".join(notes) or "재고 안에서 진행 가능.")

        rejected = [m for m in done if m.name == "request_purchase" and m.status == "error"]
        asked = {json.dumps(tc["args"].get("thickness")) for m in messages[last_h:] if isinstance(m, AIMessage)
                 for tc in m.tool_calls if tc["name"] == "request_purchase"}
        if rejected and "record_hold" not in names:
            return call("record_hold", reason="발주 거절됨 — 부족한 원판 없이 진행할 수 있는 줄부터 작업, 재고 입고 기다림")
        if not rejected:
            for t, v in todo.items():
                th = float(t[:-1])
                if json.dumps(th) not in asked:
                    return call("request_purchase", thickness=th, quantity=v["부족"],
                                reason=f"진행 중 주문 기준 {t} 필요 {v['필요']}장, 재고 {v['재고']}장")
        summary = "작업표를 만들었습니다(output 폴더)."
        if short:
            summary += " 모자라는 원판: " + ", ".join(f"{t} {v['부족']}장" for t, v in short.items()) + "."
        if rejected:
            summary += " 발주는 거절되어 보류했습니다."
        return say(summary)

    def _morning(self, messages, last_h, done, names, res, call, say):
        """아침 점검: 전망 확인 → 추천 그대로 발주 요청 → 거절이면 보류 → 알림."""
        if "check_outlook" not in names:
            return call("check_outlook")
        v = json.loads(res["check_outlook"])
        rec = v["추천"]
        rejected = [m for m in done if m.name == "request_purchase" and m.status == "error"]
        asked = any(tc["name"] == "request_purchase" for m in messages[last_h:] if isinstance(m, AIMessage)
                    for tc in m.tool_calls)
        cheap = min(v["공급처"], key=lambda s: (s["단가"], s["납기_일"]))
        if rec and not asked:
            reason = (f"{v['원판']} 하루 {v['하루_사용']}장 사용, 가용 {v['가용']}장, 소진까지 {v['소진까지_일']}일, "
                      f"{cheap['이름']} 마감까지 {cheap['마감까지_일']}일 ({v['단계']})")
            if v["단계"] == "바닥":
                reason += " — 발주로는 생산 중단을 막을 수 없음, 작업 계획 조정 필요"
            return call("request_purchase", supplier=rec["공급처"], quantity=rec["수량"], reason=reason)
        if rejected and "record_hold" not in names:
            return call("record_hold", reason=f"{v['원판']} 발주 거절됨 — 다시 묻지 않고, 단계가 더 나빠지면 다시 알림")
        sup = ", ".join(f"{s['이름']} 마감까지 {s['마감까지_일']}일·장당 {s['단가']:,}원" for s in v["공급처"])
        head = f"{v['신호']} {v['원판']} 소진까지 {v['소진까지_일']}일 ({sup})."
        if rejected:
            return say(head + " 발주는 거절되어 보류했습니다.")
        if rec:
            return say(head + f" {rec['공급처']} {rec['수량']}장(약 {rec['금액']:,}원) 발주를 보냈습니다.")
        return say(head)
