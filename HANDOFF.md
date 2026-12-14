# HANDOFF — 지금 어디까지, 다음은 무엇

> 작업을 시작할 때 `AGENTS.md`와 이 파일을 읽고, 시작하면 "작업 중" 표에 한 줄 추가(바로 push), 끝나면 그 줄을 지우고 맨 위 "기록"에 한 줄 + 아래 칸들을 고친다. (사람·모든 AI 공통)

## 기록 (최신이 위)
- 2026-12-14 C/Claude Code: **② 재고 전망 관문 + 아침 점검 완료** (`prototype/agent/outlook.py`, `morning.py`). B의 3일 시연을 `python run.py --scenario 아침점검 --compare`로 재생 — 절약형은 `expected_results.csv`와 모두 일치(D3 일반 납품처 29장 1,334,000원), 안정형은 D1 긴급 납품처 15장 780,000원 후 침묵. 거절하면 같은 단계는 침묵, 더 나빠지면 다시 알림. 대본 모델·Haiku 같은 결과. 잠정값(발주 단위·바닥·주문 보정·입고 시점)은 A 확인 대기
- 2026-12-14 C/Claude Code: A의 PDF 2개(「공모전 기획 확정안 및 전략서」, 「기획(A) 규칙 정리안_검토용」)를 저장소 맨 위에서 `docs/`로 옮김. 답변 `docs/09_A_정리안_답변.pdf` 추가
- 2026-12-14 C/Claude Code: **바로잡음** — 바로 아래 줄과 `docs/09` ④의 "현장 확인(큰 주문도 평소 일의 일부)"은 틀린 기록(C는 Cutting Pro 개발자라 공장 운영은 모름, 확인된 적 없음). ④를 "평소 크기 주문은 큰 쪽, 큰 주문은 더하기, 기준은 설정 `큰_주문_기준_일`"로 고침
- 2026-12-14 C/Claude Code: 이중 차감 현장 확인 — 큰 주문도 평소 일의 일부(C 확인) → "평균과 주문 중 큰 쪽" 추천의 근거로 `docs/09` ④에 기록
- 2026-12-14 C/Claude Code: A 규칙 정리안(12/14) 답변 `docs/09_A_정리안_답변.md` — A 질문 4개 답(1장 단위, 바닥=소진일<빠른 곳 납기, 프로필 절약형/안정형·기본 절약형, 이중 차감은 평균과 주문 중 큰 쪽) + 여유 일 단위 통합, 입고 시점 규칙, 안정형 비교 시연. **A 확인 6개, B 확인 2개 대기.** C는 추천안으로 ② 먼저 구현
- 2026-12-14 C/Claude Code: 실제 기록 다시 확인 — **'하루 6.11장'은 한 규격(5T 3353×2134)만의 숫자**, 같은 기계 전 규격은 하루 17.8장(최근 14일, 날마다 1~33장). 재설치로 번호만 바뀐 기계 합치기 `prototype/data/machines.json`(722c82a2 → 987eecaf) + 시험. 합쳐도 최근 14일 숫자는 그대로
- 2026-12-13 B/Codex: [3일 시연 데이터](demo/morning_check/README.md)의 입력 JSON·기대 결과 CSV를 추가. 예정 입고와 실입고 전환, 날짜별 마감 및 승인 요청 건수를 검산.
- 2026-12-13 B/Codex: `python run.py --ask`에서 E3 승인·E4 거절을 재현하고 [시제품 리허설 MP4](demo/시제품_시연_리허설.mp4)(55초) 추가.
- 2026-12-13 B/Codex: 시제품 재현에서 확인한 승인·거절 결과와 3일 시연 검산 범위, A·B·C의 후속 확인 항목을 인수인계에 보강.
- 2026-12-13 B/Codex: 클라우드 새 Python 환경에서 `f60721f`의 `python run.py` 6개 시나리오와 `python tests/test_scenario.py` 통과(API 키 없이). 실제 사용량을 바탕으로 [`docs/08_3일_시연_시나리오_초안.md`](docs/08_3일_시연_시나리오_초안.md) 작성.
- 2026-12-13 C/Claude Code: 12/10 낮에 다른 Claude 세션이 남긴 브랜치 2개(`claude/upbeat-ritchie-x1gjru`, `claude/relaxed-curie-tm8x14`)에서 쓸 부분만 가져옴 (브랜치 삭제는 클라우드 세션에서 막혀서 **C가 GitHub에서 직접** — Branches 화면의 휴지통) — `run.py`가 `.env`와 `AGENT_API_KEY`를 읽음(명령 앞에 키 안 붙여도 됨), `python tests/test_scenario.py --model anthropic:claude-haiku-5-5`로 항목별 비교(Haiku 10/11: E1에서 보류 기록을 남겨 '다름' → 시험 조건을 '발주 없음'으로 고침, 고친 조건으로는 같음), docs/04 클라우드 기준
- 2026-12-11 C/Claude Code: A 기획(`공모전 기획 확정안 및 전략서.pdf`) 검토 답변 `docs/07_규칙_검토_답변.md`·`.pdf` — R3·R4 충돌, 알림 '변화' 정의(신호등), 재질은 예시로 추가, 자투리는 원판 규격 기준, 실제/가상 데이터 원판 크기 불일치. A 결정 4개 요청
- 2026-12-10 C/Claude Code: **① 사용량 계산** — `prototype/agent/usage.py`(작업 기록 → 원판별 하루 사용량), `agent/io.py`(csv·xlsx 읽기, demo에서 옮김), 시험 `tests/test_usage.py`(db 뷰와 같은 숫자 확인), 가상 기록 `samples/작업기록_예시.csv`. 기간·기준·잔재는 profile 설정
- 2026-12-10 C/Claude Code: `AGENTS.md`(모든 AI 공통 규칙, "작업 중" 표로 자리 잡기) 추가, `CLAUDE.md`·`GEMINI.md`는 AGENTS.md를 가리키게 함. `docs/06_규칙표_구성안.md`·`.pdf`(규칙표 초안 R1~R9 + ①~④ 구성안) 추가
- 2026-12-10 Claude Code(클라우드): **Haiku 5.5로 시나리오 6개 실행 — 대본 모델과 결과 같음**(관문·승인/거절·행동·발주 수량). 차이는 아래 'Haiku 비교'. run.py 최종 답 기록에 thinking 블록이 섞이던 것 고침(`.content`→`.text`)
- 2026-12-10 Claude 앱: **git 기록 재작성** — 팀원 업로드 커밋 안의 원본 엑셀을 값만 남긴 파일로 바꿈. 모든 커밋 번호가 바뀌었으니, 12:55 이전에 clone 받은 사람은 다시 clone (아래 '기록 재작성 후')
- 2026-12-10 Claude 앱: README에 "git으로 올리는 방법" 추가 (GitHub Desktop·명령줄, 엑셀 예제는 외부 연결 끊고 `git add -f`)
- 2026-12-10 Claude 앱: demo/ 검토·정리 — `주문서예제_변환전.xlsx`를 값만 남긴 파일로 교체(다른 회사 내부 경로·자료가 숨은 외부 연결 107개로 들어 있었음), 시뮬레이션·시험 모드 기록 제외, 기본 모델 Claude Haiku로(GPT는 DEMO_MODEL), python-dotenv 없을 때도 실행, README 정리
- 2026-12-10 Claude 앱: 저장소 정리 — README, docs 5개, prototype/(시제품), db/(Oracle 설계·실제 작업 기록), .env.example, CLAUDE.md

## 작업 중 (시작할 때 한 줄 추가 → 바로 push, 끝나면 지우기 — `AGENTS.md` 2장)
| 누구 (사람 / AI) | 무엇 | 건드리는 파일·폴더 | 브랜치 | 시작 |
|---|---|---|---|---|
| C / Claude Code (클라우드) | ③ 발주안(공급처별 후보·추천, 주문 흐름 발주에 공급처) | `prototype/agent/plan.py`(새), `prototype/agent/outlook.py`, `prototype/agent/morning.py`, `prototype/agent/build.py`, `prototype/agent/offline_model.py`, `prototype/agent/usage.py`, `prototype/data/suppliers.json`(새), `prototype/run.py`, `prototype/profile*.json`, `prototype/tests/`, `prototype/README.md` | `c/plan` | 12/14 15:10 |

## 지금 상태
- B 시연 리허설: [시제품 리허설 MP4](demo/시제품_시연_리허설.mp4)에 E2 중복 침묵, E3 수정 작업표·발주 승인, E4 거절 보류, 입고 후 해결을 담음. 오프라인 대본 모델로 실행한 결과를 자막과 함께 편집한 무음 영상.
- B 시제품 재현(12/13, 클라우드·대본 모델): E2 중복 주문은 침묵, E3 승인한 8T 4장은 발주 요청서 생성, E4 거절한 5T 8장은 요청서 없이 보류, E5·E6 입고로 기존 건 해결.
- B 시연 입력: [3일 시연 데이터](demo/morning_check/README.md)를 prototype이 그대로 읽어 재생함(`--scenario 아침점검`). 절약형 결과가 `expected_results.csv`와 일치(시험 `prototype/tests/test_morning.py`).
- B 시연 초안: 5T 3353×2134 mm 원판의 실제 사용량은 55장 ÷ 9가동일(약 6.11장/일). 가상 재고·입고로 1·2일차 침묵과 3일차 승인 요청을 검산함. 마감까지 남은 시간은 1.56일 → 1.24일 → 0.25일(일반 공급처 납기 3일·여유 1일·마감 1일 이내 알림 가정). 아침 점검 통합 실행은 C 구현 후 확인.
- `demo/` (팀원): 변환 후 주문서·작업 기록·현재고를 읽어 원판 필요 매수와 부족을 계산, `--agent`면 Deep Agent가 요약. 입력 검증·xlsx 읽기가 좋음. 이벤트·관문·침묵·승인·기록은 없음 → prototype 구조에 합칠 예정
- `prototype/`: ① 사용량 계산 완료(`python -m agent.usage samples/작업기록_예시.csv`, db `V_USAGE_RATE`와 같은 숫자). ② 아침 점검 완료: 관문이 소진일·공급처별 마감·신호등(🟢🟡🔴⚫)을 계산하고 알릴 때만 에이전트를 깨움 → 승인 후 발주 요청서 (`python run.py --scenario 아침점검 --compare`). 아침 점검의 하루 사용량은 아직 B 시연 입력(55장/9일)을 씀 — ① 작업 기록과 바로 잇는 것은 다음. 주문 파일 도착 → 중복·정정 판별 → 원판 부족 계산(어림) → 작업표·커팅프로 가져오기 csv → 부족하면 승인 후 발주. 대본 모델로 시나리오 6개 통과 (`python tests/test_scenario.py`). Haiku 5.5로도 6개 모두 같은 결과(12/10).
- `db/`: Oracle 테이블 11개 + 실제 작업 기록 589줄(실제 사용 455장) + 소진 예측 뷰. SQLite로 옮겨 실행 확인만 함(실제 Oracle 미확인).
- 화이트보드(유스케이스 ①~⑧): https://claude.ai/artifact/LdDYAzMFqFcssWZSufdHY3 (C 계정 소유, 팀원에겐 Share 또는 PNG로 공유)

## 정해진 것
- 기계 `cuttingpro-722c82a2` = `cuttingpro-987eecaf` (재설치로 번호만 바뀜, 11/23 → 11/24), `cuttingpro-3cdfd62a`는 다른 공장 (C 확인 12/14) — `prototype/data/machines.json`
- 사용량 숫자를 말할 때는 규격을 같이 적기: 3353×2134는 하루 6.11장, 같은 기계 전 규격은 하루 17.8장 (최근 14일)
- 사용자 기준: 사람이 할 일 최소, 불편함 없음, 알림에서 승인 한 번으로 해결
- 역할: A 기획(팀원), B 데이터·시연(팀원), **C 개발(CH1215-Z)** — `docs/03_역할_일정.md`
- 모델: 개발 Haiku 5.5, 최종 Sonnet 5.5 — `docs/05_모델_비용.md`
- 제출용 DB는 SQLite (Oracle은 참고용)
- 시뮬레이션(simulation=1)·시험 모드(test_mode=1) 기록은 원판을 쓰지 않으므로 사용량에서 뺀다 (사용자 확인 12/10)
- (유리일 경우) 재고는 두께·크기 기준, 주문서는 동별 시트 기준, 수정본은 그 안의 동만 교체, 기본 납기 = 받은 날 + 30일

## 정할 것 (담당)
- [ ] **주 시연 업종: 유리 공장 vs 매장** (A, 12/11) — `docs/02_방향.md`
- [ ] 판단 규칙표 (A): A 정리안(12/14, `docs/기획(A) 규칙 정리안_검토용.pdf`)을 기본으로, C 답변 `docs/09_A_정리안_답변.md` 맨 아래 "A 확인" 6개(발주 단위, 바닥 기준, 프로필, 이중 차감, 여유 단위, 입고 시점) 대기
- [ ] (B) 3일 시연 날짜를 12/10~12/12로 당길지, 안정형 기대 결과 손 계산 확인 — `docs/09_A_정리안_답변.md` 4장
- [ ] (유리일 경우) 잔재 기준 = 짧은 변 1000mm 미만이 맞는지 (A, R8) — **실제 기록 455장 중 51장(11%)이 1000mm 미만**이라 사용량에 영향이 큼. 지금 기본값은 잔재도 셈(`잔재_짧은변_mm: 0`), 정해지면 profile 값만 바꾸면 됨
- [ ] 재고를 재질(브론즈사틴 등)별로 볼지, 두께·크기만 볼지 (A) — demo는 재질별, prototype·db는 두께·크기
- [ ] `db/`에도 같은 기계 합치기 반영할지 (B·C) — 지금 DB 뷰는 기계 번호별로 셈. 최근 14일 숫자는 영향 없음
- [ ] 저장소를 공개로 돌릴 때 `db/02_data.sql`(실제 기계 기록) 포함 여부 (C, 제출 전)

## 다음 할 일
- B 영상: 아침 점검 연결·검증 후 새 주문 없이 발주 마감을 감지하는 장면을 최종 영상에 추가.
1. B: 사용자 PC에서 `python run.py`, `python tests/test_scenario.py` 재현. 영상 후보는 E3 수정 주문 → 승인 → 발주 요청서와 E2 중복 주문 침묵.
2. A: 업종·규칙표 확정. 시연 초안의 실제 사용량 + 가상 재고·입고 구성과 알림에 적용할 공급처 납기 기준을 확인.
3. ③ 발주안 (C): 아침 점검의 추천(공급처·수량·금액)을 주문 파일 흐름(E3)의 발주와 합치고, 하루 사용량을 ① 작업 기록에서 바로 가져오기. A 확인 6개가 오면 잠정값만 profile에서 바꿈
- B 영상용: `python run.py --scenario 아침점검 --compare` 출력(성향별 나란히 표)과 `prototype/output/발주요청_D3_*.md`
4. ④ 주문서 xlsx 읽기를 prototype에 합치기 (C) — 표 읽기는 `agent/io.py`로 옮겨 둠, `read_order()`가 xlsx도 받게 하기

## Claude Code에 부탁
- ~~아침 점검을 3일 시연 데이터와 연결, 기대 결과 비교~~ → 12/14 완료 (2일차 예정 입고로 침묵, 3일차 입고 한 번만 반영, 승인 요청 1건 확인). 알림 시점이나 공급처 기준이 바뀌면 기대 마감 재검산 필요.

## Haiku 비교 (12/10, `run.py --model anthropic:claude-haiku-5-5`, 긴급 우선)
- 같음: 6개 이벤트의 관문 판정, 승인/거절, 행동(E3 8T 4장 발주, E4 5T 8장 거절→보류, 8T는 다시 안 물음), 침묵 3건(E2·E5·E6). 시험 조건 전부 만족
- 다름 1 (도구 순서): E1·E4에서 `compare_with_previous`를 안 부름(신규 주문이라 비교할 이전 주문 없음 — 문제 없음). E4는 `request_purchase`를 `write_worksheet`보다 먼저 부름
- 다름 2 (글): 발주 사유·작업표 메모·보류 사유가 대본보다 길고 구체적(주문 번호, 바뀐 줄, 원판 규격). 숫자는 도구 결과와 같음
- 확인할 점 (A): E3 작업표 메모에 "발주 요청함(반장 승인 필요)"처럼 승인 전 상태가 적힘 — 작업표를 승인 전에 쓰기 때문. 승인 후 상태를 작업표에 다시 적을지 정할 것
- 고친 것: 최종 답이 thinking 블록 째로 기록되던 문제(E3) → `run.py`에서 글만 기록
- 클라우드 실행: 환경 설정에 `ANTHROPIC_API_KEY` 이름을 못 써서 `AGENT_API_KEY`에 둠. 12/13부터 `run.py`가 이 이름을 직접 읽으므로 `python run.py --model anthropic:claude-haiku-5-5`만 하면 됨 (주소 지정도 필요 없음)
- 다음: 원판 절약 선호로 Haiku 한 번, 최종 비교 때 Sonnet 5.5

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
