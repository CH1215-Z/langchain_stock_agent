"""실행 환경 맞추기: Windows 콘솔 출력, LangSmith 기록(프로젝트·태그·링크).

- Windows 기본 콘솔(CP949)은 🟢, —, × 같은 글자를 못 찍어 멈춘다 → 콘솔을 UTF-8 로 바꾸고, 못 찍는 글자는 ? 로.
- LangSmith: 진짜 LLM 실행은 LANGSMITH_PROJECT(없으면 langchain_stock_agent)에 남기고,
  대본 모델 실행(시험)은 기본으로 올리지 않는다 — 시험마다 수십 건이 쌓여 제출용 기록을 고르기 어렵기 때문.
  대본 모델도 올리려면 --langsmith (프로젝트 '<이름>-대본').
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

DEFAULT_PROJECT = "langchain_stock_agent"
ROOT = Path(__file__).resolve().parents[2]


def setup_console():
    """콘솔·파이프 출력을 UTF-8 로. Windows 는 콘솔 코드 페이지도 65001(UTF-8)로."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def commit() -> str:
    """지금 코드의 git 커밋 (제출용 '고정 커밋'과 기록을 맞춰 보려고). git 이 없으면 ''."""
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=5)
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "prototype"], cwd=ROOT, capture_output=True,
                               text=True, timeout=5).stdout.strip()
        return out.stdout.strip() + ("+수정" if dirty else "") if out.returncode == 0 else ""
    except Exception:
        return ""


class Tracing:
    """LangSmith 설정과, 실행마다 붙일 태그·메타데이터·링크."""

    def __init__(self, model_name: str | None, force: bool = False):
        self.model = model_name or "대본 모델"
        self.kind = "진짜 LLM" if model_name else "대본 모델"
        base = os.environ.get("LANGSMITH_PROJECT") or DEFAULT_PROJECT
        has_key = bool(os.environ.get("LANGSMITH_API_KEY") or os.environ.get("LANGCHAIN_API_KEY"))
        wanted = os.environ.get("LANGSMITH_TRACING", "").lower() in ("true", "1", "yes")
        if model_name:
            self.project = base
            self.on = has_key and wanted
        else:
            self.project = f"{base}-대본"
            self.on = has_key and force
        os.environ["LANGSMITH_TRACING"] = "true" if self.on else "false"
        if self.on:
            os.environ["LANGSMITH_PROJECT"] = self.project
        try:                                    # langsmith 는 환경 변수를 한 번 읽고 기억하므로 다시 읽게 함
            from langsmith import utils as ls_utils
            ls_utils.get_env_var.cache_clear()
            ls_utils.get_tracer_project.cache_clear()
        except Exception:
            pass
        self.commit = commit()
        self._client = None

    def tags(self, *more: str) -> list[str]:
        return ["glass-agent", self.kind, self.model, *[m for m in more if m]]

    def metadata(self, **more) -> dict:
        return {"모델": self.model, "실행": self.kind, "커밋": self.commit, **more}

    def note(self) -> str:
        if self.on:
            return f"LangSmith 기록: 프로젝트 '{self.project}'"
        if self.kind == "대본 모델":
            return "LangSmith: 대본 모델 실행은 올리지 않음 (올리려면 --langsmith)"
        return "LangSmith: 꺼짐 (LANGSMITH_TRACING=true 와 LANGSMITH_API_KEY 필요)"

    def links(self, run_ids: list[str]) -> list[str]:
        """실행 id → LangSmith 화면 주소. 실패하면 빈 목록 (기록 자체는 jsonl 에 있음)."""
        if not (self.on and run_ids):
            return []
        try:
            import warnings
            from langsmith import Client
            self._client = self._client or Client()
            with warnings.catch_warnings():     # get_run_url 의 '앞으로 바뀜' 안내는 화면에 안 보이게
                warnings.simplefilter("ignore")
                return [self._client.get_run_url(run=SimpleNamespace(id=r, session_id=None), project_name=self.project)
                        for r in run_ids]
        except Exception:
            return []

    def flush(self):
        """프로그램이 끝나기 전에 남은 기록을 보냄."""
        if self.on:
            try:
                from langchain_core.tracers.langchain import wait_for_all_tracers
                wait_for_all_tracers()
            except Exception:
                pass


def tracing_scope(tr: "Tracing | None"):
    """이 안에서 돌린 에이전트를 LangSmith 에 올릴지. run.py 의 Tracing 이 켜 둔 때만 올리고,
    시험처럼 run.py 를 거치지 않고 부르면(tr 없음) 끈다 — 환경 변수만 켜져 있으면 'default' 프로젝트에 쌓이기 때문."""
    from langsmith import tracing_context
    return tracing_context(enabled=bool(tr and tr.on))
