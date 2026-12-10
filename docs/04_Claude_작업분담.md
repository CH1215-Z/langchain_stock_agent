# Claude 작업 분담

두 Claude는 실시간으로 대화하지 못한다. **이 저장소의 `HANDOFF.md`가 우체통**: 각자 일을 마치면 "한 일 / 다음 할 일 / 상대에게 부탁"을 적는다.

## Claude 앱 (claude.ai 대화 — 클라우드 작업 공간)
할 수 있는 것:
- 문서: 규칙표 양식, 시나리오 대본, 10쪽 설명서 초안, 영상 대본, README 다듬기
- 화이트보드 (유스케이스·구현 순서) 수정 — https://claude.ai/artifact/LdDYAzMFqFcssWZSufdHY3
- 가상 데이터 만드는 스크립트와 데이터 (매장/유리)
- 파이썬 코드 작성·시험 (대본 모델로), 이 저장소에 직접 push
- 코드 리뷰, 대회 규칙·비용 조사

못 하거나 맞지 않는 것:
- 네트워크가 허용된 주소로만 나감 (예: nuget.org 막힘 → 주문서 변환기 빌드 불가)
- 진짜 API 키로 실행 (키를 대화에 붙여 넣지 말 것)
- 고객사 원본 주문서 처리 (클라우드에 올리지 않기)

## Claude Code (C의 PC)
- `.env`의 키로 **진짜 LLM 실행**, LangSmith 기록 확인
- 주문서 변환기(.NET)로 실제 주문서 변환 — **PC 안에서만**
- 로컬 시험 전체 실행, 최종 재현 확인, 영상용 화면 캡처
- 큰 리팩터링·디버깅 (파일 여러 개를 오가며 고치는 일)

## 넘기는 방법
- Claude 앱 → Claude Code: 커밋 + `HANDOFF.md`의 "Claude Code에 부탁" 칸
- Claude Code → Claude 앱: 커밋 + `HANDOFF.md`의 "Claude 앱에 부탁" 칸, 대화에서 "HANDOFF 확인해줘"
- Claude Code 시작 문장: **"HANDOFF.md 보고 이어서 해줘"**
