"""기록(jsonl)에 남길 도구 호출·결과 뽑기. run.py(주문 흐름)와 morning.py(아침 점검)가 같이 쓴다."""
from __future__ import annotations


def trace_of(messages) -> list[dict]:
    """메시지에서 도구 호출과 결과만 뽑는다."""
    out, calls = [], {}
    for m in messages:
        for tc in getattr(m, "tool_calls", None) or []:
            calls[tc["id"]] = {"도구": tc["name"], "인자": tc["args"]}
        if m.type == "tool":
            c = calls.get(m.tool_call_id, {"도구": m.name})
            out.append({**c, "결과": str(m.content)[:300], **({"상태": m.status} if m.status != "success" else {})})
    return out
