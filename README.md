# 떨어지기 전에 — 재고 소진 예측·발주 비서

LangChain KR 「2026 LangChain Personal Agent Hackathon」 참가 작품 (Deep Agents, 제출 마감 12/21(월) 20:00).

> 사용자가 재고를 신경 쓰지 않아도, 떨어지기 전에 근거가 붙은 발주안을 알림으로 받고 **승인 한 번**으로 끝내게 해주는 에이전트.
> 재고가 충분하거나, 입고 예정이 있거나, 같은 일이 다시 들어오면 **아무 말도 하지 않습니다.**

## 제출물 바로가기
| 무엇 | 어디 |
|---|---|
| **제출 고정 커밋** | [`146b343`](https://github.com/CH1215-Z/langchain_stock_agent/tree/146b343e01a69e2ae241506874d86f6a0df53e76) — 심사는 이 커밋 기준 (이후 커밋은 설명서에 이 해시를 넣은 것) |
| **설명서 (10쪽)** | [`docs/떨어지기_전에_10쪽_설명서_Docs.pdf`](docs/떨어지기_전에_10쪽_설명서_Docs.pdf) |
| **3분 시연 영상** | [`video/3분_시연.mp4`](video/3분_시연.mp4) (2분 58초, 음성·자막) — 반장 화면을 Claude Sonnet 5.5로 실제로 돌리며 찍음 |
| **핵심 실행 기록 7장면** | [`docs/11_핵심_실행_기록.md`](docs/11_핵심_실행_기록.md) — 최종 Sonnet 5.5, 장면마다 LangSmith 공개 링크(로그인 없이 열림), 원본 기록 [`docs/기록/`](docs/기록/) |
| **바로 실행 (키 없이)** | 아래 [바로 실행](#바로-실행-키-없이) — `python app.py` 반장 화면, `python tests/test_scenario.py` 시험 47개 |
| 사용량 예측 오차 | [`docs/10_사용량_예측_오차.md`](docs/10_사용량_예측_오차.md) — 실제 작업 기록으로 되짚어 본 평균의 한계 |
| 화면 캡처 | [`docs/캡처/`](docs/캡처/) |

데이터: 하루 사용량만 실제 작업 기록(회사명 없음)이고, 재고·주문·공급처·단가는 시연용 가상 데이터입니다.

## 반장 화면 (실제 사용자용, 브라우저)
`prototype` 폴더에서 **`python app.py`** → 브라우저에 반장 화면이 열립니다 (추가 설치 없음, API 키 없이도 시험용 고정 모델로 돌아감).
- 맨 위: 이 비서가 줄이는 반장의 수고(아침마다 원판 세기·주문서마다 원판 어림·공급처 마감 따지기)와 지금까지 한 일(처리·부른 횟수·조용히 넘김·문서)
- 원판 재고 신호등(넉넉함·곧 주문·지금 주문·이미 늦음), 며칠 뒤 떨어지는지, 공급처별 발주 마감
- **발주 승인 요청**: 어디서 몇 장·얼마·언제 도착·왜 이곳인지 + 다른 공급처를 안 고른 이유 → [승인]/[거절]
- 주문서(csv·xlsx) 올리기, **바로 쓸 결과물**(작업표·재단 프로그램용 파일(csv)·발주 요청서) 보기·내려받기
- '다음 일'로 시연 시간을 한 칸씩 진행. 시연은 한 주(주문 + 아침 점검)와 아침 점검 4일, 성향(절약형·안정형)과 AI(시험용 고정 모델·Claude Haiku·Claude Sonnet)를 위에서 바꿈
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
| `prototype/` | 제출 작품 — Deep Agents 비서 (반장 화면 `app.py`·`web/`, 위 시연, 사용량 계산, 예측 오차, 시험). API 키 없이도 실행 |
| `demo/` | **초기 데모(참고용)** — 처음 만든 데이터 데모(작업 기록·주문서로 사용량·예상 재고). 기능은 모두 `prototype/`에 옮겨 합쳤고 제출 작품은 `prototype/`. 아침 점검 시연 입력(`demo/morning_check/`)은 prototype이 그대로 읽음 |
| `db/` | 재고 비서 DB 설계 (Oracle DDL, 실제 작업 기록 데이터, 소진 예측 뷰) |
| `docs/` | 설명서, 핵심 실행 기록, 사용량 예측 오차, 키 설정 안내, 화면 캡처. 팀 내부 기획·회의 자료는 `docs/팀작업/` |
| `video/` | 3분 시연 영상과 자동 촬영 스크립트(`make_video.mjs`) |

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
2. 그다음부터는 `python run.py` 만 — 고른 모델로 돕니다. 한 번만 다른 모델로: `--model haiku` / `--model sonnet` / `--model 대본`(키 없이 쓰는 시험용 고정 모델). 
3. 대본 모델과 같은 결과인지 비교: `python tests/test_scenario.py --model haiku`
- 기본 모델만 바꾸기: `python setup_keys.py --model 대본` · 키가 되는지만 보기: `python setup_keys.py --check`
- 시험(`tests/`)은 기본 모델을 뭘로 정했든 항상 대본 모델로 돕니다 (크레딧 안 씀).
- LangSmith: `LANGSMITH_API_KEY` 를 넣으면 진짜 LLM 실행이 `langchain_stock_agent` 프로젝트에 올라가고 화면에 링크가 나옵니다. 키를 비워 두면 기록 없이 그대로 실행됩니다.

## 팀 협업 (사람 3명 + AI 여럿)
기획·데이터·개발을 각자 다른 AI 코딩 도구(Gemini, Codex, Claude Code)와 함께 했습니다. 모든 AI가 같은 규칙을 따르도록 [`AGENTS.md`](AGENTS.md)에 규칙을 두고, 작업 기록과 "작업 중" 표는 [`HANDOFF.md`](HANDOFF.md)에 남겼습니다. 팀 내부 자료는 [`docs/팀작업/`](docs/팀작업/).
