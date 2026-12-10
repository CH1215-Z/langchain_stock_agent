# 이 저장소의 규칙 (Claude Code · Claude 앱 공통)

- 답은 한국어로.
- 시작할 때 `HANDOFF.md`를 먼저 읽고, 끝날 때 맨 위 "기록"에 한 줄 + "지금 상태 / 다음 할 일 / 부탁" 칸을 고친다.
- 판단 규칙(언제 알리고 언제 침묵할지, 여유 일수, 공급처 기준)은 기획(A)이 정한다. 코드에서 새 규칙이 필요하면 혼자 정하지 말고 `HANDOFF.md`의 "정할 것"에 올리고 사용자에게 묻는다.
- 절대 커밋하지 않기: `.env`·API 키, 고객사 원본 주문서(xlsx 등)와 실제 회사명.
- 계산(소진일, 부족 수량, 마감일)은 코드(도구·관문)가 하고, LLM은 도구 결과의 숫자만 쓴다.
- 개발 중 LLM 실행은 대본 모델 또는 Haiku 5.5. Sonnet/Opus는 최종 비교 때만 (크레딧 공유).
- 시험: `cd prototype && python tests/test_scenario.py` 가 통과한 상태로 push.
- 대회 핵심: Deep Agents(`create_deep_agent`) 사용, 외부 영향 행동은 `interrupt_on` 승인 후 실행, 기록(LangSmith + jsonl).
