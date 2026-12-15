"""영상 촬영에서 생긴 LangSmith 실행을 공개하고 링크를 돌려준다 (make_video.mjs --trace auto 가 부름).

python video/share_trace.py "한 주 W7 주문" 2026-12-15T07:00:00+00:00
→ 그 시각 뒤에 시작한 같은 이름의 실행(승인 전·후)을 시간 순서로 공개하고 링크 목록을 JSON 으로 출력.
공개 링크는 로그인 없이 누구나 볼 수 있다 — 기록 안의 재고·주문·공급처는 가상, 회사명 없음.
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

try:                                   # 키는 prototype/.env 에서 (값은 읽기만 하고 출력하지 않음)
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / "prototype" / ".env")
except ImportError:
    pass
from langsmith import Client

name, since = sys.argv[1], datetime.fromisoformat(sys.argv[2])
project = os.environ.get("LANGSMITH_PROJECT") or "langchain_stock_agent"
c = Client()
runs = sorted(c.list_runs(project_name=project, is_root=True, start_time=since, filter=f'eq(name, "{name}")'),
              key=lambda r: r.start_time)
print(json.dumps([c.share_run(r.id) for r in runs]))
