# 떨어지기 전에 — 재고 소진 예측·발주 비서

LangChain KR 「2026 LangChain Personal Agent Hackathon」 참가 작품 (Deep Agents, 제출 마감 12/21(월) 20:00).

> 사용자가 재고를 신경 쓰지 않아도, 떨어지기 전에 근거가 붙은 발주안을 알림으로 받고 **승인 한 번**으로 끝내게 해주는 에이전트.
> 재고가 충분하거나, 입고 예정이 있거나, 같은 일이 다시 들어오면 **아무 말도 하지 않습니다.**

## 처음 오셨다면 읽는 순서
0. [`AGENTS.md`](AGENTS.md) — **사람·AI 모두 일하기 전에 꼭 읽기** (작업 중 표시, 충돌 막는 규칙)
1. [`HANDOFF.md`](HANDOFF.md) — 지금 어디까지 왔고 다음에 무엇을 하는지 (작업 시작·끝날 때 꼭 갱신)
2. [`docs/01_대회_요약.md`](docs/01_대회_요약.md) — 대회 규칙, 심사 기준, 제출물
3. [`docs/02_방향.md`](docs/02_방향.md) — 무엇을 만들고 무엇을 안 만드는지
4. [`docs/03_역할_일정.md`](docs/03_역할_일정.md) — 누가 언제 무엇을

## 반장 화면 (실제 사용자용, 브라우저)
`prototype` 폴더에서 **`python app.py`** → 브라우저에 반장 화면이 열립니다 (추가 설치 없음, 키 없이 대본 모델로도 됨).
- 맨 위: 이 비서가 줄이는 반장의 수고(아침마다 원판 세기·주문서마다 원판 어림·공급처 마감 따지기)와 지금까지 한 일(처리·부른 횟수·조용히 넘김·문서)
- 원판 재고 신호등(넉넉함·곧 주문·지금 주문·이미 늦음), 며칠 뒤 떨어지는지, 공급처별 발주 마감
- **발주 승인 요청**: 어디서 몇 장·얼마·언제 도착·왜 이곳인지 + 다른 공급처를 안 고른 이유 → [승인]/[거절]
- 주문서(csv·xlsx) 올리기, **바로 쓸 결과물**(작업표·Cutting Pro 가져오기 csv·발주 요청서) 보기·내려받기
- '다음 일'로 시연 시간을 한 칸씩 진행. 시연은 한 주(주문 + 아침 점검)와 아침 점검 4일, 성향(절약형·안정형)과 AI(대본·Haiku·Sonnet)를 위에서 바꿈
- 다른 포트: `python app.py --port 8100`, 브라우저를 직접 열려면 `--no-browser`

## 무엇을 하나 (주 시연 = 유리 공장 3가지 + 서브 시연 = 매장, 모두 키 없이 재생됨)
| 시연 | 명령 (`prototype` 폴더에서) | 보여주는 것 |
|---|---|---|
| 주문 흐름 | `python run.py` | 주문 csv·xlsx 도착 → 원판 부족 판단 → 작업표 → 발주 승인/거절 → 입고 (E1~E7, 중복·해결은 침묵) |
| 아침 점검 | `python run.py --scenario 아침점검 --compare` | 매일 아침 원판 소진 전망을 코드가 계산 → 알릴 때만 에이전트가 공급처별 발주안 → 승인 (3일, 절약형·안정형 비교). `아침점검4일`은 D3 거절 → D4 다시 알림까지 |
| 한 주 통합 | `python run.py --scenario 한주 --compare` | 같은 재고·같은 한 주에서 주문과 아침 점검이 함께 — 주문이 전망에 바로 반영되고, 더 나빠질 때만 다시 알림 |
| 서브: 매장 (가상) | `python run.py --scenario 매장 --compare` | 같은 판단 엔진에 데이터·말만 바꿈 — 아이스크림 가게의 바닐라 4.5L 통·포장 컵(50개 1줄), 금~월 아침 점검. 토 바닐라 거절 → 주말 판매 뒤 일 다시 알림, 컵은 싼 온라인몰로 미리. 반장 화면에서도 "매장" 시연으로 고름 |

자세한 규칙·결과표·도구 설명은 [`prototype/README.md`](prototype/README.md).

## 폴더
| 폴더 | 내용 |
|---|---|
| `prototype/` | 제출할 Deep Agents 비서 (반장 화면 `app.py`·`web/`, 위 시연 3가지, 사용량 계산, 예측 오차, 시험). 대본 모델로 키 없이 실행 |
| `demo/` | **초기 데모(참고용)** — B가 처음 만든 데이터 데모(작업 기록·주문서로 사용량·예상 재고). 기능은 모두 `prototype/`에 옮겨 합쳤고 제출 작품은 `prototype/`. 아침 점검 시연 입력(`demo/morning_check/`)은 prototype이 그대로 읽음 |
| `db/` | 재고 비서 DB 설계 (Oracle DDL, 실제 작업 기록 데이터, 소진 예측 뷰) |
| `docs/` | 대회 요약, 방향, 역할·일정, 규칙표, 기획(A) 답변, 사용량 예측 오차 |

## 바로 실행 (키 없이)
**Python 3.11 이상** 필요 (deepagents·langchain 이 3.11부터). Windows는 python.org 설치 파일로 깔 때 "Add python.exe to PATH"를 켜 두세요.

Windows (PowerShell)
```
cd prototype
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
python tests/test_scenario.py
```
macOS·Linux
```
cd prototype
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
python tests/test_scenario.py
```
- 마지막 줄 `ok` 가 나오면 모든 시험 통과입니다 (몇 초).
- 결과는 `prototype/output/`(작업표·발주서), 기록은 `prototype/runs/*.jsonl`. 둘 다 git에 올라가지 않습니다.
- PowerShell이 `Activate.ps1` 실행을 막으면 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` 를 한 번 실행하거나, 가상 환경 없이 `pip install -r requirements.txt` 로 바로 설치해도 됩니다.
- `python -X utf8` 은 필요 없습니다 (프로그램이 콘솔을 UTF-8로 바꿈).

그 밖의 명령
```
python run.py --profile 안정형                          # 성향을 바꿔 다시 (기본은 절약형 = 싼 곳 우선, 안정형 = 빠른 곳 우선)
python run.py --ask                                     # 발주 승인을 터미널에서 직접
python -m agent.usage samples/작업기록_예시.csv          # 작업 기록 → 원판별 하루 사용량
python -m agent.forecast ../db/02_data.sql              # 사용량 예측 오차 (실제 기록으로 되짚기)
```

### 진짜 LLM으로
그림으로 된 안내(2쪽): [`docs/15_키_모델_설정_안내.pdf`](docs/15_키_모델_설정_안내.pdf)

1. **처음 한 번** `python setup_keys.py` — 묻는 대로 Claude 키, LangSmith 키(선택)를 붙여넣고 기본 모델(1 대본 / 2 Haiku / 3 Sonnet)을 고릅니다. 키는 화면에 안 보이게 입력받고, 저장소 맨 위 `.env` 에 저장한 뒤 키가 되는지까지 확인해 줍니다 (`.env` 는 git에 안 올라감).
2. 그다음부터는 `python run.py` 만 — 고른 모델로 돕니다. 한 번만 다른 모델로: `--model haiku` / `--model sonnet` / `--model 대본`. 개발 중에는 Haiku만, Sonnet은 최종 비교 때만.
3. 대본 모델과 같은 결과인지 비교: `python tests/test_scenario.py --model haiku`
- 기본 모델만 바꾸기: `python setup_keys.py --model 대본` · 키가 되는지만 보기: `python setup_keys.py --check`
- 시험(`tests/`)은 기본 모델을 뭘로 정했든 항상 대본 모델로 돕니다 (크레딧 안 씀).
- LangSmith: `LANGSMITH_API_KEY` 를 넣으면 진짜 LLM 실행이 `langchain_stock_agent` 프로젝트에 올라가고 화면에 링크가 나옵니다. 키를 비워 두면 기록 없이 그대로 실행됩니다.

## 지켜야 할 것
- API 키(`.env`)와 **고객사 원본 주문서**는 절대 커밋하지 않기.
- 작업 전 `git pull`, 끝나면 `HANDOFF.md` 갱신 후 push.
- 파일은 GitHub 웹 화면의 "Add files via upload" 대신 **아래 방법(git)으로** 올리기. 웹 업로드는 `.gitignore`를 거치지 않아 키나 고객 파일이 그대로 올라갈 수 있어요.

## git으로 올리는 방법

### 처음 한 번
1. GitHub에서 저장소 초대 메일의 **Accept invitation** 누르기
2. 내 PC로 받기 (둘 중 하나)
   - **GitHub Desktop**: File → Clone repository → `CH1215-Z/langchain_stock_agent`
   - **명령줄**:
     ```
     git clone https://github.com/CH1215-Z/langchain_stock_agent.git
     cd langchain_stock_agent
     ```

### 매번 작업할 때
| 순서 | GitHub Desktop | 명령줄 |
|---|---|---|
| 1. 최신본 받기 (작업 **전**) | **Fetch origin** → **Pull origin** | `git pull` |
| 2. 파일 수정 | 탐색기에서 저장소 폴더 안에 저장 | 〃 |
| 3. 올릴 파일 확인 | 왼쪽 **Changes**에 뜬 목록 확인 | `git status` |
| 4. 기록 남기기 | 아래 Summary에 무엇을 했는지 쓰고 **Commit to main** | `git add 파일이름` → `git commit -m "무엇을 했는지"` |
| 5. 올리기 | **Push origin** | `git push` |

- 올리기 전에 `HANDOFF.md` 맨 위 "기록"에 한 줄 추가하기.
- `git push`가 거절되면(다른 사람이 먼저 올린 경우) `git pull` 후 다시 `git push`.
- 3번에서 `.env`, 고객사 주문서, `output/`, `runs/` 같은 파일이 보이면 올리지 말고 팀에 물어보기.

### 엑셀(xlsx) 예제를 올릴 때
고객 파일이 실수로 올라가지 않도록 `.gitignore`가 **모든 xlsx를 막아 두었어요.** 예제로 꼭 필요한 엑셀만 아래 순서로 올립니다.
1. **실제 회사명·현장명·사람 이름이 없는지** 확인 (가상 이름으로 바꾸기)
2. **외부 연결 끊기**: 엑셀 → 데이터 → **연결 편집**(또는 "링크 편집") → 모두 선택 → **연결 끊기**.
   목록이 비어 있으면 통과. 다른 회사 파일 경로와 값이 숨어 들어가는 것을 막아요.
3. 가능하면 새 통합 문서를 만들어 **값만 붙여넣기**로 옮긴 파일을 쓰기
4. 막아 둔 것을 일부러 넘겨서 추가:
   ```
   git add -f demo/예제파일.xlsx
   git commit -m "예제 엑셀 추가"
   git push
   ```
   GitHub Desktop은 막힌 파일이 목록에 안 보이므로, 이 경우만 명령줄(`git add -f`)을 쓰세요.
