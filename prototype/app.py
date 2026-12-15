"""반장 화면 — 브라우저에서 쓰는 '떨어지기 전에' 비서.

    python app.py                 # http://localhost:8000 이 열림 (모델은 .env 의 AGENT_MODEL, 없으면 대본)
    python app.py --port 8100 --no-browser

추가 설치 없음 (파이썬 표준 http.server). 판단·계산·승인 흐름은 run.py 와 같은 코드(agent/)를 그대로 쓴다:
  관문이 신호등 단계를 계산 → 알릴 때만 Deep Agent 를 깨움 → 발주는 화면의 [승인] 뒤에만 실행.
시연은 '다음 일 ▶'으로 시간을 한 칸씩 넘긴다. 한 주 시연에서는 주문서(csv·xlsx)를 직접 올릴 수 있다.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import re
import shutil
import threading
import traceback
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import run as cli                      # .env 읽기, 모델·성향 고르기는 run.py 와 같게
from agent import morning, store, week
from agent import outlook as ol
from agent import plan as pl
from agent.build import card
from agent.console import Tracing, tracing_scope

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
OUT = ROOT / "output" / "화면"
UPLOAD = ROOT / "samples" / "업로드"   # .gitignore — 올린 주문서는 git 에 안 올라감
SCENARIOS = {
    "한주": {"이름": "한 주 (주문 + 아침 점검)", "파일": "scenario_week.json", "올리기": True},
    "아침점검4일": {"이름": "아침 점검 4일", "파일": "scenario_morning_4days.json", "올리기": False},
    "매장": {"이름": "매장 — 아이스크림 가게 (서브, 가상)", "파일": "scenario_store.json", "올리기": False},
}
KIND_MORNING = {"stock_consumed": "사용", "existing_purchase_approved": "발주 확인", "purchase_received": "입고",
                "morning_check": "아침 점검", "sold": "판매"}
DAYS = "월화수목금토일"
USES = {   # 만든 파일을 반장이 어디에 바로 쓰는지
    "작업표": ("작업표", "현장에 출력해 재단 순서대로 작업. 바뀐 줄 ★, 원판 부족, 확인할 엑셀 행 표시"),
    "주문": ("Cutting Pro 가져오기", "Cutting Pro → 주문 편집 → 주문서 가져오기로 바로 읽음 (다시 입력할 필요 없음)"),
    "발주요청": ("발주 요청서", "승인한 발주 — 공급처·수량·금액·도착일. 그대로 공급처에 보냄"),
}


def why_now(v: dict, unit: str) -> str:
    """승인 카드의 '왜 지금' 한 줄 — 관문 숫자로 코드가 쓴다 (AI 글은 요청서의 사유로 남김)."""
    n = lambda x: f"{round(float(x), 1):g}"
    cheap = min(v["공급처"], key=lambda s: (s["단가"], s["납기_일"]))
    d = cheap["마감까지_일"]
    due = f"{cheap['이름']} 주문 마감까지 {n(d)}일" if d >= 0 else f"{cheap['이름']} 주문 마감이 {n(-d)}일 지남"
    return f"하루 {n(v['하루_사용'])}{unit}씩 쓰고 쓸 수 있는 재고는 {n(v['가용'])}{unit} — {n(v['소진까지_일'])}일 뒤 떨어집니다 ({v['단계']}). {due}."


def when(s: str | datetime) -> str:
    d = datetime.fromisoformat(s) if isinstance(s, str) else s
    return f"{d:%m/%d}({DAYS[d.weekday()]}) {d:%H:%M}"


class Session:
    """화면 하나의 시연 상태. 에이전트는 작업 스레드에서 돌고, 승인 요청이 오면 화면의 답을 기다린다."""

    def __init__(self, scenario: str, profile_name: str, model_arg: str | None):
        self.scenario, self.info = scenario, SCENARIOS[scenario]
        self.profile = cli.load_profile(profile_name)
        self.model_name, src = cli.pick_model(model_arg)
        if self.model_name and not cli.os.environ.get("ANTHROPIC_API_KEY"):
            raise ValueError(f"{self.model_name} 을(를) 쓰려면 Claude 키가 필요합니다 — python setup_keys.py 를 먼저 실행하거나 '대본'을 고르세요.")
        if self.model_name:
            from langchain.chat_models import init_chat_model
            self.model = init_chat_model(self.model_name)
        else:
            from agent.offline_model import OfflineModel
            self.model = OfflineModel()
        self.tr = Tracing(self.model_name)
        self.out = OUT / f"{scenario}_{self.profile['성향']}"
        shutil.rmtree(self.out, ignore_errors=True)
        self.out.mkdir(parents=True)

        path = ROOT / self.info["파일"]
        spec = json.loads(path.read_text("utf-8"))
        if scenario == "한주":
            self.w = week.Week(spec, self.profile, ROOT, self.out)
            self.events = sorted(spec["이벤트"], key=lambda e: week.t(e["시각"]))
            self.title = spec.get("설명", "")
        elif store.is_store_spec(spec):       # 서브 시연: 품목 여러 개, 같은 아침 점검 엔진
            self.st = store.Store(spec, self.profile, self.out)
            self.profile = self.st.profile
            self.events = store.events_of(spec)
            self.title = spec.get("설명", "")
        else:
            spec = morning.extend_spec(spec, path)
            self.m = morning.Morning(spec, self.profile, self.out)
            self.events = morning.events_of(spec)
            self.title = spec.get("name", "")
        self.intro = spec.get("화면_소개") if isinstance(spec, dict) else None
        self.words = {"호칭": "반장", "품목": "원판", **spec.get("말", {})} if isinstance(spec, dict) else {"호칭": "반장", "품목": "원판"}
        self.i = 0
        self.now = self.at(self.events[0]) - timedelta(minutes=1)
        self.timeline: list[dict] = []
        self.pending: dict | None = None
        self.answer: bool | None = None
        self.answered = threading.Event()
        self.busy, self.error, self.stopped = False, None, False
        self.thread: threading.Thread | None = None
        self.uploads = 0
        self.lock = threading.Lock()
        self.gauges = self.snapshot()

    # ---- 시간·이벤트 -------------------------------------------------------------
    def at(self, ev: dict) -> datetime:
        return datetime.fromisoformat(ev.get("시각") or ev["at"])

    def label(self, ev: dict) -> dict:
        if self.scenario == "한주":
            return {"id": ev["id"], "시각": when(ev["시각"]), "종류": ev["종류"], "설명": ev.get("설명", "")}
        kind = KIND_MORNING.get(ev["type"], ev["type"])
        if kind == "판매":
            return {"id": ev.get("id", ""), "시각": when(ev["at"]), "종류": kind, "설명": ev.get("note") or "하루 판매"}
        what = {"사용": f"원판 {ev.get('quantity_sheets', 0):g}장 사용", "입고": f"{ev.get('quantity_sheets', 0):g}장 입고",
                "발주 확인": f"기존 발주 {ev.get('quantity_sheets', 0):g}장 (입고 예정)", "아침 점검": "아침 재고 점검"}[kind]
        return {"id": ev.get("id", ""), "시각": when(ev["at"]), "종류": kind, "설명": ev.get("note") or what}

    # ---- 재고 현황 (화면 위쪽 카드) --------------------------------------------------
    def snapshot(self) -> list[dict]:
        if self.scenario == "한주":
            views = [(self.w.label(th), self.w.view(th, self.now), self.w.sheets[th]["현재고"],
                      [p for p in self.w.pos.values() if p["두께"] == th and not p["받음"]], self.w.memory.get(th))
                     for th in self.w.sheets]
        else:
            views = [(m.size, m.view(self.now), m.on_hand, [p for p in m.pos.values() if not p["받음"]], m.memory)
                     for m in self.mornings()]
        units = {m.size: m.unit for m in self.mornings()} if self.scenario != "한주" else {}
        cards = []
        for name, v, on_hand, incoming, mem in views:
            cards.append({
                "원판": name, "단위": units.get(name, "장"), "단계": v["단계"], "신호": v["신호"], "조치": v["조치"], "현재고": on_hand,
                "하루_사용": v["하루_사용"], "가용": v["가용"], "소진까지_일": v["소진까지_일"],
                "주문_보정": v["주문_보정"]["뺄_장"], "주문별_원판": v.get("주문별_원판", {}),
                "입고_예정": [{"수량": p["수량"], "도착": when(p["도착"])} for p in incoming],
                "공급처": v["공급처"], "추천": v["추천"], "기억": mem,
            })
        return cards

    def mornings(self) -> list:
        """아침 점검 엔진(품목마다 하나): 유리 아침 점검은 1개, 매장은 품목 수만큼."""
        return list(self.st.items.values()) if hasattr(self, "st") else [self.m]

    # ---- 승인 (작업 스레드에서 불림 → 화면 답을 기다림) -----------------------------------
    def decide(self, ev: dict, req: dict) -> bool:
        args = req["args"]
        m = self.st.items[ev["item"]] if hasattr(self, "st") else getattr(self, "m", None)
        th = float(args.get("thickness") or (next(iter(self.w.sheets)) if self.scenario == "한주" else m.item.get("thickness_mm", 0)))
        sups = self.w.suppliers(th) if self.scenario == "한주" else m.suppliers
        sp = next((s for s in sups if s.name == args.get("supplier") or s.id == args.get("supplier")), None)
        qty = int(args.get("quantity", 0))
        plan, why = None, ""
        unit = "장" if self.scenario == "한주" else m.unit
        try:
            v = self.w.view(th, self.at(ev)) if self.scenario == "한주" else m.view(self.at(ev))
            plan = {"후보": v["발주안"], "추천_이유": (v["추천"] or {}).get("이유")}
            why = why_now(v, unit)
        except Exception:
            pass
        self.answered.clear()
        self.pending = {
            "이벤트": self.label(ev), "공급처": args.get("supplier"), "두께": th, "수량": qty,
            "단가": sp.unit_price if sp else None, "금액": qty * sp.unit_price if sp else None,
            "금액_표시": pl.won(qty * sp.unit_price) if sp else "", "납기_일": sp.lead_days if sp else None,
            "도착": pl.arrival(self.at(ev), sp.lead_days) if sp else "", "사유": args.get("reason", ""), "왜_지금": why,
            "발주안": plan, "원판": self.w.label(th) if self.scenario == "한주" else m.size,
            "단위": unit,
        }
        self.gauges = self.snapshot()
        self.answered.wait()
        ok, self.pending = bool(self.answer) and not self.stopped, None
        return ok

    # ---- 한 칸 진행 --------------------------------------------------------------
    def step(self):
        ev = self.events[self.i]
        self.i += 1
        self.now = self.at(ev)
        head = self.label(ev)
        with tracing_scope(self.tr):
            if self.scenario == "한주":
                rec = week.run_event(self.w, ev, self.model, self.decide, self.tr)
            elif hasattr(self, "st"):
                rec = store.apply(self.st, ev, self.model, self.decide, self.tr)
            else:
                rec = morning.apply(self.m, ev, self.model, self.decide, self.tr)
        self.timeline.append(self.entry(head, ev, rec))
        self.gauges = self.snapshot()
        (ROOT / "runs").mkdir(exist_ok=True)
        log = ROOT / "runs" / f"trace_화면_{self.scenario}_{self.profile['성향']}.jsonl"
        with log.open("a" if len(self.timeline) > 1 else "w", encoding="utf-8") as f:
            f.write(json.dumps(rec or {"이벤트": ev}, ensure_ascii=False, default=str) + "\n")

    def entry(self, head: dict, ev: dict, rec: dict | None) -> dict:
        e = {**head, "깨움": False, "신호": "", "판정": "", "최종": "", "승인": [], "행동": [], "입고": [], "링크": []}
        if rec is None:          # 아침 점검 시연의 재고 변화
            e["최종"] = "재고 반영 — 현재고 " + ", ".join(
                (f"{m.size} " if len(self.mornings()) > 1 else "") + f"{m.on_hand:g}{m.unit}" for m in self.mornings())
            return e
        e["최종"] = rec.get("최종", "")
        e["승인"] = [{"결정": a["결정"], "공급처": a["인자"].get("supplier"), "수량": a["인자"].get("quantity"), "단위": a.get("단위", "장")}
                     for a in rec.get("승인", [])]
        e["행동"] = [{k: v for k, v in a.items() if k in ("행동", "공급처", "수량", "금액", "사유", "두께")} for a in rec.get("행동", [])]
        e["입고"] = rec.get("입고", [])
        e["링크"] = (rec.get("LangSmith") or {}).get("링크", [])
        e["도구"] = [x.get("도구") or x.get("name") for x in rec.get("도구", []) if isinstance(x, dict)][:12]
        g = rec.get("관문") or {}
        if hasattr(self, "st"):          # 매장: 품목마다 관문 → 가장 나쁜 것으로 표시, 하나라도 깨우면 깨움
            w = store.worst(rec)
            e["신호"], e["깨움"] = w["신호"], any(x["깨움"] for x in g.values())
            e["판정"] = " · ".join(f"{' '.join(n.split(' ')[:2])} {x['판정']}" for n, x in g.items())
        elif self.scenario == "한주":
            gs = list(g.values())
            if gs:
                worst = max(gs, key=lambda x: ol.STAGES.index(x["단계"]))
                e["신호"], e["판정"] = worst["신호"], " · ".join(x["판정"] for x in gs)
            og = rec.get("주문_관문")
            if og:
                e["주문_판정"] = og.get("판정")
                e["판정"] = f"주문 {og.get('판정')}" + (f" · {e['판정']}" if e["판정"] else "")
            e["깨움"] = bool(rec.get("도구"))
        else:
            e["신호"], e["판정"], e["깨움"] = g.get("신호", ""), g.get("판정", ""), bool(g.get("깨움"))
        return e

    def worker(self, until_end: bool):
        try:
            while self.i < len(self.events) and not self.stopped:
                self.step()
                if not until_end:
                    break
        except Exception as ex:     # 화면에 보여 주고 서버는 계속
            traceback.print_exc()
            self.error = f"{type(ex).__name__}: {ex}"
        finally:
            self.busy = False

    def start(self, until_end: bool = False) -> str | None:
        with self.lock:
            if self.busy:
                return "아직 처리 중입니다."
            if self.i >= len(self.events):
                return "시연이 끝났습니다. '처음부터'를 누르세요."
            self.busy, self.error = True, None
        self.thread = threading.Thread(target=self.worker, args=(until_end,), daemon=True)
        self.thread.start()
        return None

    def stop(self, wait: float = 120):
        """'처음부터' 전에: 돌던 작업을 멈추고(승인 대기는 거절로 풀고) 끝날 때까지 기다림 — 새 시연 폴더에 옛 결과가 섞이지 않게."""
        self.stopped = True
        if self.pending:
            self.answer_pending(False)
        if self.thread:
            self.thread.join(wait)

    def answer_pending(self, ok: bool) -> str | None:
        if not self.pending:
            return "기다리는 승인 요청이 없습니다."
        self.answer = ok
        self.answered.set()
        return None

    def upload(self, name: str, data: bytes) -> str | None:
        if not self.info["올리기"]:
            return "이 시연에서는 주문서를 올릴 수 없습니다 ('한 주'를 고르세요)."
        if self.busy:
            return "아직 처리 중입니다."
        ext = Path(name).suffix.lower()
        if ext not in (".csv", ".xlsx"):
            return "csv 또는 xlsx 주문서만 올릴 수 있습니다."
        safe = re.sub(r"[^\w가-힣.\-]", "_", Path(name).name)
        UPLOAD.mkdir(parents=True, exist_ok=True)
        (UPLOAD / safe).write_bytes(data)
        self.uploads += 1
        at = self.now + timedelta(minutes=1)
        nxt = self.events[self.i] if self.i < len(self.events) else None
        if nxt and self.at(nxt) <= at:
            at = self.now + (self.at(nxt) - self.now) / 2
        self.events.insert(self.i, {"id": f"U{self.uploads}", "시각": at.isoformat(), "종류": "주문",
                                    "파일": f"{UPLOAD.name}/{safe}", "설명": f"올린 주문서 {safe}"})
        return self.start()

    def files(self) -> list[dict]:
        out = []
        for p in sorted(self.out.rglob("*"), key=lambda p: p.stat().st_mtime):
            if p.is_file() and not p.name.startswith("_"):
                kind, use = USES.get(p.name.split("_")[0], ("파일", ""))
                out.append({"이름": p.name, "종류": kind, "쓰임": use, "주소": f"/files/{p.relative_to(OUT).as_posix()}"})
        return out

    def state(self) -> dict:
        nxt = self.label(self.events[self.i]) if self.i < len(self.events) else None
        return {
            "시연": self.scenario, "시연_이름": self.info["이름"], "설명": self.title, "올리기": self.info["올리기"],
            "성향": self.profile["성향"], "성향_설명": self.profile.get("설명", ""), "카드": card(self.profile),
            "대상": self.profile.get("대상", ""), "목표": self.profile.get("목표", ""), "말": self.words, "소개": self.intro,
            "모델": self.model_name or "대본", "기록": self.tr.on, "기록_프로젝트": self.tr.project if self.tr.on else None,
            "지금": when(self.now), "진행": self.i, "전체": len(self.events), "다음": nxt,
            "처리중": self.busy, "오류": self.error, "승인_대기": self.pending,
            "재고": self.gauges, "타임라인": self.timeline[::-1], "파일": self.files(),
        }


S: dict[str, Session | None] = {"s": None}
DEFAULT = {"시연": "한주", "성향": "절약형", "모델": None}


def options() -> dict:
    model, src = cli.pick_model(None)
    return {"시연": [{"값": k, "이름": v["이름"]} for k, v in SCENARIOS.items()],
            "성향": [{"값": n, "설명": cli.load_profile(n).get("설명", "")} for n in cli.profiles()],
            "모델": [{"값": "대본", "설명": "연습용 — 키·비용 없음, 결과가 늘 같음"},
                     {"값": "haiku", "설명": "진짜 Claude (개발용, 싸고 빠름)"},
                     {"값": "sonnet", "설명": "진짜 Claude (최종 비교 때만)"}],
            "기본_모델": "haiku" if model == cli.MODELS["haiku"] else "sonnet" if model == cli.MODELS["sonnet"] else
                         (model or "대본"),
            "키": bool(cli.os.environ.get("ANTHROPIC_API_KEY"))}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):      # 폴링 로그로 터미널이 넘치지 않게
        if "/api/state" not in (str(args[0]) if args else ""):
            super().log_message(fmt, *args)

    def send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def json(self, obj, code: int = 200):
        self.send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

    def static(self, base: Path, rel: str):
        p = (base / unquote(rel)).resolve()
        if base.resolve() not in p.parents or not p.is_file():
            return self.send(404, b"not found", "text/plain")
        ctype = "font/woff2" if p.suffix == ".woff2" else mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if p.suffix in (".md", ".csv", ".js", ".css", ".html"):
            ctype = {".md": "text/markdown", ".csv": "text/csv", ".js": "text/javascript", ".css": "text/css",
                     ".html": "text/html"}[p.suffix] + "; charset=utf-8"
        self.send(200, p.read_bytes(), ctype)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            return self.static(WEB, "index.html")
        if u.path.startswith("/web/"):
            return self.static(WEB, u.path[5:])
        if u.path.startswith("/files/"):
            return self.static(OUT, u.path[7:])
        if u.path == "/api/options":
            return self.json(options())
        if u.path == "/api/state":
            s = S["s"]
            return self.json(s.state() if s else {"시연": None})
        self.send(404, b"not found", "text/plain")

    def local(self) -> bool:
        """다른 웹사이트가 이 화면 대신 승인을 보내지 못하게 (CSRF·DNS 리바인딩): 이 PC 의 화면에서 온 요청만."""
        hosts = ("localhost", "127.0.0.1")
        origin = self.headers.get("Origin")
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in hosts and (origin is None or urlparse(origin).hostname in hosts)

    def do_POST(self):
        if not self.local():
            return self.json({"오류": "이 PC 의 반장 화면에서 온 요청만 받습니다."}, 403)
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        s = S["s"]
        try:
            if u.path == "/api/start":
                a = json.loads(body or b"{}")
                if s:
                    s.stop()
                S["s"] = Session(a.get("시연") or DEFAULT["시연"], a.get("성향") or DEFAULT["성향"], a.get("모델") or DEFAULT["모델"])
                return self.json({"ok": True})
            if s is None:
                return self.json({"오류": "먼저 시연을 시작하세요."}, 400)
            if u.path == "/api/next":
                err = s.start(until_end=False)
            elif u.path == "/api/run":
                err = s.start(until_end=True)
            elif u.path == "/api/decide":
                err = s.answer_pending(bool(json.loads(body or b"{}").get("승인")))
            elif u.path == "/api/upload":
                name = parse_qs(u.query).get("name", ["주문서.csv"])[0]
                err = s.upload(name, body)
            else:
                return self.send(404, b"not found", "text/plain")
            return self.json({"오류": err} if err else {"ok": True}, 400 if err else 200)
        except Exception as ex:
            traceback.print_exc()
            return self.json({"오류": f"{type(ex).__name__}: {ex}"}, 400)


def main():
    ap = argparse.ArgumentParser(description="반장 화면 (브라우저)")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--model", help="haiku / sonnet / 대본 (없으면 .env 의 AGENT_MODEL, 그것도 없으면 대본)")
    ap.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않음")
    a = ap.parse_args()
    cli.setup_console()
    DEFAULT["모델"] = a.model
    try:
        S["s"] = Session(DEFAULT["시연"], DEFAULT["성향"], a.model)
    except ValueError as ex:          # 키 없이 진짜 모델이 기본이면 대본으로 시작하고 알려 줌
        print(f"{ex}\n→ 대본 모델로 시작합니다.")
        DEFAULT["모델"] = "대본"
        S["s"] = Session(DEFAULT["시연"], DEFAULT["성향"], "대본")
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://localhost:{a.port}"
    print(f"반장 화면: {url}   (끄려면 Ctrl+C)   모델: {S['s'].model_name or '대본'}")
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n끝냄")


if __name__ == "__main__":
    main()
