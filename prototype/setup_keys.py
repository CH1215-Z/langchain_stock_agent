"""키와 기본 모델을 한 번에 정하기 — 처음 한 번만 실행하면 된다.

    python setup_keys.py              # 묻는 대로 답하기 (Claude 키, LangSmith 키, 기본 모델)
    python setup_keys.py --model haiku  # 기본 모델만 바꾸기 (대본 / haiku / sonnet)
    python setup_keys.py --check      # 저장된 키가 되는지만 확인

저장 위치는 저장소 맨 위의 .env (git 에 안 올라감). 키는 입력할 때 화면에 안 보이고, 이 프로그램은 키를 출력하지 않는다.
그다음부터는 python run.py 만 치면 여기서 고른 모델로 돈다. (시험 tests/ 은 이 설정과 관계없이 항상 대본 모델)
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHOICES = [  # (AGENT_MODEL 값, 설명)
    ("대본", "대본 모델 — 키 없이, 크레딧 안 씀. 결과가 늘 같음 (시험·시연 연습)"),
    ("haiku", "Claude Haiku 5.5 — 개발 중 진짜 LLM (싸고 빠름)"),
    ("sonnet", "Claude Sonnet 5.5 — 최종 비교 때만 (팀이 크레딧을 같이 씀)"),
]


def env_path() -> Path:
    """run.py 가 읽는 순서와 같게: prototype/.env 가 있으면 그것, 아니면 저장소 맨 위 .env"""
    return ROOT / ".env" if (ROOT / ".env").exists() else ROOT.parent / ".env"


def read_env(path: Path) -> dict[str, str]:
    vals = {}
    if path.exists():
        for line in path.read_text("utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def write_env(path: Path, new: dict[str, str]):
    """있던 줄(주석 포함)은 그대로 두고, 바뀐 값만 고치거나 끝에 붙인다."""
    lines = path.read_text("utf-8").splitlines() if path.exists() else [
        "# setup_keys.py 가 만든 파일. git 에 올라가지 않음. 키를 남에게 보내거나 화면에 띄우지 말 것"]
    done = set()
    for i, line in enumerate(lines):
        k = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if k in new:
            lines[i] = f"{k}={new[k]}"
            done.add(k)
    lines += [f"{k}={v}" for k, v in new.items() if k not in done]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)   # macOS/Linux: 나만 읽기
    except OSError:
        pass


def ask_key(name: str, label: str, have: bool, optional: bool) -> str | None:
    hint = "Enter = 지금 것 그대로" if have else ("Enter = 건너뛰기" if optional else "Enter = 나중에")
    v = getpass.getpass(f"{label} 붙여넣기 (화면에 안 보임, {hint}): ").strip()
    return v or None


def ask_model(now: str) -> str:
    print("\n기본 모델 (python run.py 를 그냥 칠 때 쓰는 모델. 한 번만 바꾸려면 run.py --model haiku 처럼)")
    for i, (v, d) in enumerate(CHOICES, 1):
        print(f"  {i}. {d}{'   ← 지금' if v == now else ''}")
    default = next((i for i, (v, _) in enumerate(CHOICES, 1) if v == now), 2)
    while True:
        a = input(f"번호 [{default}]: ").strip() or str(default)
        if a in {"1", "2", "3"}:
            return CHOICES[int(a) - 1][0]
        print("1, 2, 3 중에서 고르세요.")


def get(url: str, headers: dict) -> int:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:   # 네트워크·프록시 문제
        return 0


def check(vals: dict[str, str]):
    """토큰을 안 쓰는 조회로 키가 맞는지만 본다 (값은 출력하지 않음)."""
    print("\n키 확인")
    msg = {200: "됨", 401: "안 됨 — 키가 틀렸거나 지워짐", 403: "안 됨 — 권한 없음", 0: "확인 못 함 — 인터넷 연결을 확인"}
    if vals.get("ANTHROPIC_API_KEY"):
        code = get("https://api.anthropic.com/v1/models?limit=1",
                   {"x-api-key": vals["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
        print(f"  Claude 키: {msg.get(code, f'확인 못 함 (응답 {code})')}")
    else:
        print("  Claude 키: 없음 — 대본 모델만 쓸 수 있음")
    if vals.get("LANGSMITH_API_KEY"):
        base = vals.get("LANGSMITH_ENDPOINT") or "https://api.smith.langchain.com"
        code = get(f"{base.rstrip('/')}/api/v1/sessions?limit=1", {"x-api-key": vals["LANGSMITH_API_KEY"]})
        print(f"  LangSmith 키: {msg.get(code, f'확인 못 함 (응답 {code})')}")
    else:
        print("  LangSmith 키: 없음 — 기록은 runs/*.jsonl 에만 남음 (실행에는 문제 없음)")


def main():
    ap = argparse.ArgumentParser(description="Claude·LangSmith 키와 기본 모델을 .env 에 저장")
    ap.add_argument("--model", choices=[v for v, _ in CHOICES], help="묻지 않고 기본 모델만 바꾸기")
    ap.add_argument("--check", action="store_true", help="저장된 키가 되는지만 확인")
    ap.add_argument("--no-check", action="store_true", help="저장 뒤 키 확인을 건너뜀 (인터넷 없을 때)")
    ap.add_argument("--env", type=Path, help=argparse.SUPPRESS)   # 시험용: 다른 파일에 저장
    a = ap.parse_args()
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    path = a.env or env_path()
    old = read_env(path)
    if a.check:
        return check(old)

    new: dict[str, str] = {}
    if a.model:
        new["AGENT_MODEL"] = a.model
    else:
        print(f"설정 파일: {path}  (git 에 안 올라감)\n")
        print("Claude 키: console.anthropic.com → API Keys. 팀 키는 C 에게 직접 받기 (채팅방·문서에 붙이지 말 것)")
        if v := ask_key("ANTHROPIC_API_KEY", "Claude 키", bool(old.get("ANTHROPIC_API_KEY")), optional=False):
            new["ANTHROPIC_API_KEY"] = v
        print("\nLangSmith 키 (선택): smith.langchain.com → Settings → API Keys. 진짜 LLM 실행 기록을 웹에서 보려면")
        if v := ask_key("LANGSMITH_API_KEY", "LangSmith 키", bool(old.get("LANGSMITH_API_KEY")), optional=True):
            new["LANGSMITH_API_KEY"] = v
        if new.get("LANGSMITH_API_KEY") or old.get("LANGSMITH_API_KEY"):
            new.setdefault("LANGSMITH_TRACING", old.get("LANGSMITH_TRACING") or "true")
            new.setdefault("LANGSMITH_PROJECT", old.get("LANGSMITH_PROJECT") or "langchain_stock_agent")
        model = ask_model(old.get("AGENT_MODEL", ""))
        if model != "대본" and not (new.get("ANTHROPIC_API_KEY") or old.get("ANTHROPIC_API_KEY")):
            print("Claude 키가 없어서 기본 모델을 대본으로 둡니다. 키를 받은 뒤 다시 실행하세요.")
            model = "대본"
        new["AGENT_MODEL"] = model

    write_env(path, new)
    vals = {**old, **new}
    saved = ", ".join(("Claude 키" if k == "ANTHROPIC_API_KEY" else "LangSmith 키" if k == "LANGSMITH_API_KEY" else k)
                      for k in new)
    print(f"\n저장함: {saved}  →  {path.name}")
    print(f"기본 모델: {vals.get('AGENT_MODEL') or '대본'}")
    if not (a.no_check or a.model):
        check(vals)
    print("\n이제 python run.py (주문 흐름) / python run.py --scenario 아침점검 처럼 돌리면 됩니다.")


if __name__ == "__main__":
    main()
