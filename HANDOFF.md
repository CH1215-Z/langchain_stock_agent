# HANDOFF — 지금 어디까지, 다음은 무엇

> 작업을 시작할 때 읽고, 끝날 때 맨 위 "기록"에 한 줄 추가 + 아래 칸들을 고친다. (사람·Claude 앱·Claude Code 공통)

## 기록 (최신이 위)
- 2026-12-10 Claude Code(클라우드): 클라우드 환경 변수 `ANTHROPIC_API_KEY`가 세션에 안 넘어오는 것 확인 → run.py가 `AGENT_ANTHROPIC_API_KEY`도 읽게 함
- 2026-12-10 Claude Code(클라우드): Haiku 실행은 못 함(클라우드에 API 키 없음). 대신 준비 — `prototype/run.py`가 `.env`를 읽게 고침(전엔 README대로 해도 키가 안 잡혔음), `python tests/test_scenario.py --model anthropic:claude-haiku-5-5`로 대본 모델과 항목별(11개) 같음/다름 표가 나오게 함. 대본 모델 시험 통과
- 2026-12-10 Claude 앱: **git 기록 재작성** — 팀원 업로드 커밋 안의 원본 엑셀을 값만 남긴 파일로 바꿈. 모든 커밋 번호가 바뀌었으니, 12:55 이전에 clone 받은 사람은 다시 clone (아래 '기록 재작성 후')
- 2026-12-10 Claude 앱: README에 "git으로 올리는 방법" 추가 (GitHub Desktop·명령줄, 엑셀 예제는 외부 연결 끊고 `git add -f`)
- 2026-12-10 Claude 앱: demo/ 검토·정리 — `주문서예제_변환전.xlsx`를 값만 남긴 파일로 교체(다른 회사 내부 경로·자료가 숨은 외부 연결 107개로 들어 있었음), 시뮬레이션·시험 모드 기록 제외, 기본 모델 Claude Haiku로(GPT는 DEMO_MODEL), python-dotenv 없을 때도 실행, README 정리
- 2026-12-10 Claude 앱: 저장소 정리 — README, docs 5개, prototype/(시제품), db/(Oracle 설계·실제 작업 기록), .env.example, CLAUDE.md

## 지금 상태
- `demo/` (팀원): 변환 후 주문서·작업 기록·현재고를 읽어 원판 필요 매수와 부족을 계산, `--agent`면 Deep Agent가 요약. 입력 검증·xlsx 읽기가 좋음. 이벤트·관문·침묵·승인·기록은 없음 → prototype 구조에 합칠 예정
- `prototype/`: 주문 파일 도착 → 중복·정정 판별 → 원판 부족 계산(어림) → 작업표·커팅프로 가져오기 csv → 부족하면 승인 후 발주. 대본 모델로 시나리오 6개 통과 (`python tests/test_scenario.py`). **진짜 LLM으로는 아직 안 돌려봄.**
- `db/`: Oracle 테이블 11개 + 실제 작업 기록 589줄(실제 사용 455장) + 소진 예측 뷰. SQLite로 옮겨 실행 확인만 함(실제 Oracle 미확인).
- 화이트보드(유스케이스 ①~⑧): https://claude.ai/artifact/LdDYAzMFqFcssWZSufdHY3 (C 계정 소유, 팀원에겐 Share 또는 PNG로 공유)

## 정해진 것
- 사용자 기준: 사람이 할 일 최소, 불편함 없음, 알림에서 승인 한 번으로 해결
- 역할: A 기획(팀원), B 데이터·시연(팀원), **C 개발(CH1215-Z)** — `docs/03_역할_일정.md`
- 모델: 개발 Haiku 5.5, 최종 Sonnet 5.5 — `docs/05_모델_비용.md`
- 제출용 DB는 SQLite (Oracle은 참고용)
- 시뮬레이션(simulation=1)·시험 모드(test_mode=1) 기록은 원판을 쓰지 않으므로 사용량에서 뺀다 (사용자 확인 12/10)
- (유리일 경우) 재고는 두께·크기 기준, 주문서는 동별 시트 기준, 수정본은 그 안의 동만 교체, 기본 납기 = 받은 날 + 30일

## 정할 것 (담당)
- [ ] **주 시연 업종: 유리 공장 vs 매장** (A, 12/11) — `docs/02_방향.md`
- [ ] 판단 규칙표 1장 (A, 12/11): 여유 일수, 공급처 기준, 침묵 조건, 거절 후 처리
- [ ] (유리일 경우) 잔재 기준 = 짧은 변 1000mm 미만이 맞는지 (C) — demo는 아직 잔재(400×450 등)도 원판 사용으로 셈
- [ ] 재고를 재질(브론즈사틴 등)별로 볼지, 두께·크기만 볼지 (A) — demo는 재질별, prototype·db는 두께·크기
- [ ] 저장소를 공개로 돌릴 때 `db/02_data.sql`(실제 기계 기록) 포함 여부 (C, 제출 전)

## 다음 할 일
1. 팀원 두 명 초대 수락 → clone → `cd prototype && python run.py`로 실행 확인 (B, 오늘)
2. 업종·규칙표 확정 (A)
3. ① 사용량 계산 → ④ 관문(소진일·발주 마감) → ⑤ 발주안 (C)
4. demo의 입력 검증·xlsx 읽기를 prototype 도구로 합치기 (C, 팀원과 같이)

## Claude Code에 부탁
- C의 PC에서 (저장소 루트 `.env`에 키를 넣고) `cd prototype && pip install -r requirements.txt && python tests/test_scenario.py --model anthropic:claude-haiku-5-5` 를 돌려, '다름'으로 나온 항목과 `runs/trace_*.jsonl`의 해당 이벤트 도구 호출을 보고 원인·고칠 점을 여기에 적어줘.
  - 클라우드 세션에서 하려면: 환경 설정(제목 줄의 환경 메뉴 → Edit) 환경 변수에서 `ANTHROPIC_API_KEY=` 를 **`AGENT_ANTHROPIC_API_KEY=`** 로 이름만 바꾸고 새 세션 시작. 클라우드 세션은 `ANTHROPIC_API_KEY`라는 이름은 넘기지 않음(LANGSMITH_* 는 넘어옴). run.py가 이 이름도 읽음

## Claude 앱에 부탁
- (비어 있음)

## 기록 재작성 후 (12/10 이전에 clone 받은 사람)
```
git fetch origin
git reset --hard origin/main   # 내 PC에서 고친 게 있으면 먼저 다른 폴더에 복사해 두기
```
또는 폴더를 지우고 새로 clone.

## 공개 전 점검 (제출 직전)
- [ ] `.env`, API 키 없음
- [ ] 고객사 원본 주문서·회사명 없음 (예제는 가상 이름만)
- [ ] `db/02_data.sql` 공개 여부 결정
- [x] git 기록에서 원본 `demo/주문서예제_변환전.xlsx` 제거 (12/10 기록 재작성, 모든 커밋 번호가 바뀜). GitHub가 옛 커밋 번호로는 한동안 보여줄 수 있으니, 공개 전에 옛 번호 접속이 안 되는지 확인
- [ ] 엑셀 예제는 웹 업로드 대신 git으로 올리고, 올리기 전 외부 연결(데이터 → 연결 편집) 끊기
- [ ] README만 보고 새 PC에서 실행되는지 (B)
