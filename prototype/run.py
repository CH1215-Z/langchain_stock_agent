"""이벤트 재생: scenario.json 의 이벤트를 차례로 넣고, 관문 → Deep Agent → 승인 → 기록.

    python run.py                          # 오프라인 대본 모델(키 없이 흐름 확인)
    python run.py --model anthropic:claude-haiku-5-5    # 진짜 LLM (.env 의 ANTHROPIC_API_KEY, 클라우드는 AGENT_API_KEY)
    python run.py --profile 안정형        # 성향을 바꿔 다시 (기본 절약형, 파일 이름도 됨)
    python run.py --ask                    # 승인을 터미널에서 직접 (scenario 의 '승인' 대신)
    python run.py --scenario 아침점검 --profile 절약형   # B의 3일 아침 점검 시연 (demo/morning_check)
    python run.py --scenario 아침점검 --compare          # 같은 3일을 성향별로 돌려 나란히 비교
    python run.py --scenario 아침점검4일 --compare       # + D4: D3 거절 → 하루 뒤 더 나빠져 다시 알림
    python run.py --scenario 아침점검 --usage-log 작업기록.csv   # 하루 사용량을 작업 기록(①)에서 계산
    python run.py --scenario 한주 --profile 절약형      # 주문 흐름 + 아침 점검 통합 (한 재고, 한 주)
    python run.py --scenario 한주 --compare             # 같은 한 주를 성향별로 나란히
    python run.py --scenario 매장 --compare             # 서브 시연(가상): 아이스크림 가게 재료 2개, 같은 엔진

LANGSMITH_TRACING=true, LANGSMITH_API_KEY 를 두면 LangSmith 에도 같은 실행이 남는다.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from langchain_core.tracers.context import collect_runs
from langgraph.types import Command

from agent import morning, shop, store, usage, week
from agent.console import Tracing, setup_console, tracing_scope
from agent.build import Run, build, card, note_decision
from agent.trace import trace_of

ROOT = Path(__file__).resolve().parent
KST = ZoneInfo("Asia/Seoul")
SCENARIOS = {"아침점검": ROOT.parent / "demo" / "morning_check" / "scenario_input.json",
             "아침점검4일": ROOT / "scenario_morning_4days.json",
             "한주": ROOT / "scenario_week.json",
             "매장": ROOT / "scenario_store.json"}

try:  # .env 가 있으면 키를 읽음 (prototype 폴더 또는 저장소 루트). 이미 설정된 환경 변수는 덮어쓰지 않음
    from dotenv import load_dotenv
    for env in (ROOT / ".env", ROOT.parent / ".env"):
        if env.exists():
            load_dotenv(env)
            break
except ImportError:
    pass
# 클라우드 세션은 ANTHROPIC_API_KEY 라는 이름을 넘기지 않으므로, 환경 변수 AGENT_API_KEY 로 넣은 키도 받는다
if not os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("AGENT_API_KEY"):
    os.environ["ANTHROPIC_API_KEY"] = os.environ["AGENT_API_KEY"]


# 짧은 모델 이름. 기본 모델은 .env 의 AGENT_MODEL (setup_keys.py 가 써 줌), 없으면 대본
MODELS = {"haiku": "anthropic:claude-haiku-5-5", "sonnet": "anthropic:claude-sonnet-5-5"}
OFFLINE = {"대본", "offline", "none", ""}


def pick_model(arg: str | None) -> tuple[str | None, str]:
    """--model 값(없으면 AGENT_MODEL)을 (진짜 모델 이름 또는 None=대본, 어디서 정했는지) 로."""
    raw, src = (arg, "--model") if arg is not None else (os.environ.get("AGENT_MODEL", ""), ".env 의 AGENT_MODEL")
    name = raw.strip()
    if name.lower() in OFFLINE:
        return None, src if name else "기본값"
    return MODELS.get(name.lower(), name), src


def handle(event: dict, state: shop.State, profile: dict, model, ask: bool, tr: Tracing) -> dict:
    margin = int(profile.get("재고_여유_장", 0))
    stock_path = ROOT / "data" / "stock.csv"
    g = shop.gate(event, state, ROOT / "samples", stock_path, margin)
    rec = {"이벤트": event, "관문": {k: v for k, v in g.items() if k != "새재고"}, "시각": datetime.now().isoformat(timespec="seconds")}

    if event["종류"] == "재고":
        shutil.copy(ROOT / "samples" / event["파일"], stock_path)   # 재고 파일은 반영
        rec["최종"] = "재고 갱신 — " + ("새로 모자라는 원판이 생김, 반장 확인 필요" if g["깨움"] else g["사유"])
        state.save()
        return rec
    if not g["깨움"]:
        rec["최종"] = g["판정"] + ": " + g["사유"]
        return rec

    run = Run(ROOT, event, state, profile)
    agent = build(run, model)
    cfg = {"configurable": {"thread_id": f"{event['id']}-{profile['선호']}"}, "run_name": f"이벤트 {event['id']}",
           "tags": tr.tags(g["판정"], profile["선호"], profile.get("성향", "")),
           "metadata": tr.metadata(event=event, gate=g["판정"], 성향=profile.get("성향", ""))}
    with collect_runs() as runs, tracing_scope(tr):   # LangSmith 실행 id (승인 전·후로 두 번 부르면 두 건)
        msg = (f"[이벤트 {event['id']} {event['시각']}] 주문 파일 도착: {event['파일']} "
               f"(관문 판정: {g['판정']}, 주문 {g['주문']}). 처리해 주세요.")
        result = agent.invoke({"messages": [{"role": "user", "content": msg}]}, cfg)
        rec["승인"] = []
        pending = []
        while result.get("__interrupt__"):
            req = result["__interrupt__"][0].value
            decisions = []
            for a in req["action_requests"]:
                if ask:
                    ans = input(f"\n승인 요청: {a['name']} {json.dumps(a['args'], ensure_ascii=False)}\n승인할까요? [y/N] ").strip().lower()
                    ok = ans in ("y", "yes", "ㅇ", "예")
                else:
                    ok = event.get("승인", "승인") == "승인"
                decisions.append({"type": "approve"} if ok else
                                 {"type": "reject", "message": "반장이 발주를 거절함. 다시 요청하지 말고 보류 사유를 기록할 것."})
                rec["승인"].append({"요청": a["name"], "인자": a["args"], "결정": "승인" if ok else "거절"})
                if not ok:
                    state.d["purchases"][f"{a['args']['thickness']:g}"] = {"상태": "거절", "수량": a["args"]["quantity"], "주문": run.oid,
                                                                         "공급처": a["args"].get("supplier")}
                pending.append((a["args"], ok, datetime.now(KST).strftime("%m/%d %H:%M")))
            result = agent.invoke(Command(resume={"decisions": decisions}), cfg)
            for args, ok, when in pending:          # 승인이면 요청서를 쓴 뒤에, 작업표에 처리 결과 1줄 (A 결정 '가')
                rec.setdefault("작업표_기록", []).append(note_decision(run, args, ok, when))
            pending.clear()
    ids = [str(r.id) for r in runs.traced_runs if r.name == cfg["run_name"]]   # 이벤트 단위 실행만 (승인 전·후 각 1건)
    rec["LangSmith"] = {"프로젝트": tr.project if tr.on else None, "실행": ids, "링크": tr.links(ids)}
    rec["도구"] = trace_of(result["messages"])
    rec["행동"] = run.actions
    rec["최종"] = result["messages"][-1].text   # 생각(thinking) 블록 빼고 글만
    state.put_order(run.oid, event["파일"], run.rows)
    state.save()
    return rec


def profiles() -> dict[str, Path]:
    """성향 이름 → 프로필 파일."""
    out = {}
    for f in sorted(ROOT.glob("profile*.json")):
        name = json.loads(f.read_text("utf-8")).get("성향")
        if name:
            out[name] = f
    return out


def load_profile(name: str) -> dict:
    f = ROOT / name
    if not f.exists():
        f = profiles().get(name)
        if f is None:
            raise SystemExit(f"프로필을 찾을 수 없음: {name} (파일 이름 또는 성향: {', '.join(profiles())})")
    return json.loads(f.read_text("utf-8"))


def morning_line(r: dict) -> str:
    g = r["관문"]
    appr = ", ".join(x["결정"] for x in r.get("승인", [])) or "-"
    acts = ", ".join(x["행동"] for x in r.get("행동", [])) or "-"
    return (f"{r['이벤트']['id']} {r['이벤트']['시각'][5:16].replace('T', ' ')} {g['신호']} {g['단계']:<5} "
            f"| 현재고 {g['현재고']:g} 입고예정 {g['입고_예정_반영']:g} | 소진까지 {g['소진까지_일']}일 "
            f"싼 곳 마감까지 {g['싼_곳_마감까지_일']}일 | 승인 {appr} | 행동 {acts}\n     → {r['최종']}")


def run_morning(spec: dict, a, model, profile: dict, tr: Tracing):
    """B의 3일 아침 점검 시연 재생 (--compare 면 성향별로)."""
    def decide(check, req):
        if a.ask:
            ans = input(f"\n승인 요청: {req['name']} {json.dumps(req['args'], ensure_ascii=False)}\n승인할까요? [y/N] ")
            return ans.strip().lower() in ("y", "yes", "ㅇ", "예")
        return check.get("승인", "승인") == "승인"

    targets = [load_profile(str(f.name)) for f in profiles().values()] if a.compare else [profile]
    (ROOT / "runs").mkdir(exist_ok=True)
    results = {}
    for prof in targets:
        name = prof.get("성향", prof["선호"]).replace(" ", "")
        print("\n" + card(prof))
        use = None
        if a.usage_log:
            it = spec["item"]
            use = usage.rate_for(usage.read_job_log(Path(a.usage_log)), prof, it["thickness_mm"], it["width_mm"], it["height_mm"],
                                 a.machine)
            if use is None:
                raise SystemExit(f"{a.usage_log} 에 {it['id']} 사용 기록이 없습니다.")
            print(f"   하루 사용량 {use['하루_평균']:.2f}장 — 작업 기록 {a.usage_log} ("
                  + ", ".join(f"{m} {r['기간_사용']}장/{r['기간_일수']}일" for m, r in use["기계"].items()) + ")")
        recs = morning.replay(spec, prof, model, ROOT / "output", decide, use, tr)
        log = ROOT / "runs" / f"trace_{spec.get('짧은_이름') or '아침점검'}_{name}.jsonl"
        log.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in recs), "utf-8")
        for r in recs:
            print(morning_line(r))
            for link in (r.get("LangSmith") or {}).get("링크", [])[:1]:
                print(f"     LangSmith: {link}")
        print(f"기록: {log.relative_to(ROOT)}")
        results[name] = recs
    if a.compare:
        days = sum(e["type"] == "morning_check" for e in spec["demo_inputs"]["events"])
        print(f"\n같은 {days}일, 성향만 다름 — " + spec["item"]["id"])
        names = list(results)
        print("점검 | " + " | ".join(names))
        for i, r0 in enumerate(results[names[0]]):
            cells = []
            for n in names:
                g = results[n][i]["관문"]
                act = next((x for x in results[n][i]["행동"] if x["행동"] == "발주 요청 보냄"), None)
                no = any(x["결정"] == "거절" for x in results[n][i]["승인"])
                cells.append(f"{g['신호']} {g['단계']}" + (f" → {act['공급처']} {act['수량']}장 {act['금액']:,}원" if act
                                                            else " → 거절" if no else ""))
            print(f"{r0['이벤트']['id']} | " + " | ".join(cells))
    return results


def run_store(spec: dict, a, model, profile: dict, tr):
    """서브 시연 — 매장: 품목마다 아침 점검 (--compare 면 성향별로)."""
    def decide(check, req):
        if a.ask:
            ans = input(f"\n승인 요청({check['item']}): {req['name']} {json.dumps(req['args'], ensure_ascii=False)}\n승인할까요? [y/N] ")
            return ans.strip().lower() in ("y", "yes", "ㅇ", "예")
        return check["승인"] == "승인"

    targets = [load_profile(str(f.name)) for f in profiles().values()] if a.compare else [profile]
    (ROOT / "runs").mkdir(exist_ok=True)
    results = {}
    for prof in targets:
        name = prof.get("성향", prof["선호"]).replace(" ", "")
        print("\n" + card({**prof, **spec.get("사용자", {})}))
        recs = store.replay(spec, prof, model, ROOT / "output", decide, tr)
        log = ROOT / "runs" / f"trace_매장_{name}.jsonl"
        log.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in recs), "utf-8")
        for r in recs:
            for sub in r["품목별"]:
                print(morning_line(sub).replace(f"{sub['이벤트']['id']} ", f"{sub['이벤트']['id']} [{sub['관문']['원판']}] ", 1))
        print(f"기록: {log.relative_to(ROOT)}")
        results[name] = recs
    if a.compare:
        names = list(results)
        print("\n같은 4일, 성향만 다름 — " + " · ".join(i["name"] for i in spec["품목"]))
        print("점검 | 품목 | " + " | ".join(names))
        for i, r0 in enumerate(results[names[0]]):
            for j, sub0 in enumerate(r0["품목별"]):
                cells = []
                for n in names:
                    sub = results[n][i]["품목별"][j]
                    g = sub["관문"]
                    act = next((x for x in sub["행동"] if x["행동"] == "발주 요청 보냄"), None)
                    no = any(x["결정"] == "거절" for x in sub["승인"])
                    cells.append(f"{g['신호']} {g['단계']}" + (f" → {act['공급처']} {act['수량']}{g['단위']} {act['금액']:,}원" if act
                                                                else " → 거절" if no else ""))
                print(f"{r0['이벤트']['id']} | {sub0['관문']['원판']} | " + " | ".join(cells))
    return results


def week_line(r: dict) -> str:
    ev = r["이벤트"]
    head = f"{ev['id']:<4} {ev['시각'][5:16].replace('T', ' ')} {ev['종류']:<5} {ev.get('설명', ''):<22}"
    gate = " ".join(f"{g['신호']} {g['단계']} 소진 {g['소진까지_일']}일" + (" → 알림" if g["알림"] else "")
                    for g in r.get("관문", {}).values())
    appr = ", ".join(x["결정"] for x in r.get("승인", []))
    acts = ", ".join(x["행동"] for x in r.get("행동", []))
    extra = " | ".join(x for x in (gate, appr and f"승인 {appr}", acts and f"행동 {acts}") if x)
    lines = [head + (f" | {extra}" if extra else "")]
    if r.get("입고"):
        lines.append("     입고: " + ", ".join(r["입고"]))
    lines.append(f"     → {r['최종']}")
    return "\n".join(lines)


def run_week(spec: dict, a, model, profile: dict, tr):
    """주문 흐름 + 아침 점검 통합 재생 (--compare 면 성향별로)."""
    def decide(ev, req):
        if a.ask:
            ans = input(f"\n승인 요청: {req['name']} {json.dumps(req['args'], ensure_ascii=False)}\n승인할까요? [y/N] ")
            return ans.strip().lower() in ("y", "yes", "ㅇ", "예")
        return ev.get("승인", "승인") == "승인"

    targets = [load_profile(str(f.name)) for f in profiles().values()] if a.compare else [profile]
    (ROOT / "runs").mkdir(exist_ok=True)
    results = {}
    for prof in targets:
        name = prof.get("성향", prof["선호"]).replace(" ", "")
        print("\n" + card(prof))
        use = None
        if a.usage_log:
            jobs = usage.read_job_log(Path(a.usage_log))
            use = {}
            for s in spec["원판"]:
                r = usage.rate_for(jobs, prof, s["두께"], s["폭"], s["높이"], a.machine)
                if r:
                    use[float(s["두께"])] = r["하루_평균"]
                    print(f"   {s['두께']:g}T {s['폭']:g}x{s['높이']:g} 하루 {r['하루_평균']:.2f}장 — 작업 기록 {a.usage_log}")
        out = ROOT / "output" / name if a.compare else ROOT / "output"
        recs = week.replay(spec, prof, model, ROOT, out, decide, use, tr)
        log = ROOT / "runs" / f"trace_한주_{name}.jsonl"
        log.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in recs), "utf-8")
        for r in recs:
            print(week_line(r))
            for link in (r.get("LangSmith") or {}).get("링크", [])[:1]:
                print(f"     LangSmith: {link}")
        print(f"기록: {log.relative_to(ROOT)}   작업표·발주서: {out.relative_to(ROOT)}/")
        results[name] = recs
    if a.compare:
        names = list(results)
        print("\n같은 한 주, 성향만 다름 (알림·발주가 있었던 이벤트)")
        print("이벤트 | " + " | ".join(names))
        for i, r0 in enumerate(results[names[0]]):
            cells, any_ = [], False
            for n in names:
                r = results[n][i]
                g = next(iter(r.get("관문", {}).values()), None)
                act = next((x for x in r.get("행동", []) if x["행동"] == "발주 요청 보냄"), None)
                dec = ", ".join(x["결정"] for x in r.get("승인", []))
                any_ |= bool(r.get("승인"))
                cell = f"{g['신호']} {g['단계']}" if g else "-"
                if act:
                    cell += f" → {act['공급처']} {act['수량']}장 {act['금액']:,}원"
                elif dec:
                    cell += f" → {dec}"
                cells.append(cell)
            if any_:
                print(f"{r0['이벤트']['id']} {r0['이벤트'].get('설명', '')} | " + " | ".join(cells))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", help="haiku (개발), sonnet (최종 비교만), 대본 (오프라인), 또는 전체 이름 anthropic:claude-haiku-5-5. "
                                    "없으면 .env 의 AGENT_MODEL (python setup_keys.py 로 정함), 그것도 없으면 대본")
    ap.add_argument("--profile", default="절약형", help="성향 이름(절약형, 안정형) 또는 파일 이름. 기본 절약형 (A 확정 ③)")
    ap.add_argument("--scenario", default="scenario.json", help="파일 경로, 또는 '아침점검'(B의 3일 시연), '아침점검4일'(+D4), '한주', '매장'(서브 시연)")
    ap.add_argument("--compare", action="store_true", help="아침 점검을 성향별로 돌려 나란히 비교")
    ap.add_argument("--usage-log", help="아침 점검: 하루 사용량을 이 작업 기록(csv/xlsx)에서 계산 (없으면 시연 입력의 과거 사용량)")
    ap.add_argument("--machine", help="--usage-log 에서 이 기계만 (다른 공장 기계가 섞인 기록일 때)")
    ap.add_argument("--only", help="이 이벤트 id 까지만 (예: E3)")
    ap.add_argument("--ask", action="store_true", help="승인을 터미널에서 묻기")
    ap.add_argument("--keep", action="store_true", help="이전 상태를 지우지 않고 이어서")
    ap.add_argument("--langsmith", action="store_true", help="대본 모델 실행도 LangSmith 에 올림 (프로젝트 '<이름>-대본')")
    a = ap.parse_args()
    setup_console()
    a.model, src = pick_model(a.model)
    if a.model and not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit(f"모델 {a.model} ({src}) 을 쓰려면 Claude 키가 필요합니다. 먼저 python setup_keys.py 를 실행하세요. "
                 "(키 없이 돌리려면 --model 대본)")
    tr = Tracing(a.model, force=a.langsmith)

    if not a.keep:   # 깨끗한 상태에서 재생
        for p in (ROOT / "data" / "state.json", ROOT / "output"):
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
        shutil.copy(ROOT / "samples" / "stock_처음.csv", ROOT / "data" / "stock.csv")

    if a.model:
        from langchain.chat_models import init_chat_model
        model = init_chat_model(a.model)
        print(f"(모델: {a.model} — {src} 에서 정함)")
    else:
        from agent.offline_model import OfflineModel
        model = OfflineModel()
        print(f"(오프라인 대본 모델로 실행 — {src} 기준. 진짜 LLM은 --model haiku, 또는 python setup_keys.py 로 기본 모델 정하기)")

    profile = load_profile(a.profile)
    spath = SCENARIOS.get(a.scenario) or (ROOT / a.scenario)
    events = json.loads(spath.read_text("utf-8"))
    events = morning.extend_spec(events, spath) if isinstance(events, dict) else events
    print(tr.note())
    if week.is_week_spec(events):
        run_week(events, a, model, profile, tr)
        tr.flush()
        return
    if store.is_store_spec(events):
        run_store(events, a, model, profile, tr)
        tr.flush()
        return
    if morning.is_morning_spec(events):
        run_morning(events, a, model, profile, tr)
        tr.flush()
        return
    print(card(profile))
    state = shop.State(ROOT / "data" / "state.json")
    (ROOT / "runs").mkdir(exist_ok=True)
    log = ROOT / "runs" / f"trace_{profile['선호'].replace(' ', '')}.jsonl"
    with open(log, "w", encoding="utf-8") as f:
        for ev in events:
            rec = handle(ev, state, profile, model, a.ask, tr)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            acts = ", ".join(x["행동"] for x in rec.get("행동", [])) or "-"
            appr = ", ".join(x["결정"] for x in rec.get("승인", [])) or "-"
            print(f"{ev['id']} {ev['시각']} {ev['설명']:<26} | {rec['관문']['판정']:<12} | 승인 {appr:<4} | 행동 {acts}\n"
                  f"     → {rec['최종']}")
            for link in (rec.get("LangSmith") or {}).get("링크", [])[:1]:
                print(f"     LangSmith: {link}")
            if a.only and ev["id"] == a.only:
                break
    print(f"\n기록: {log.relative_to(ROOT)}   작업표·발주서: output/")
    tr.flush()


if __name__ == "__main__":
    sys.exit(main())
