# 유리 재단 현장 비서 (해커톤 시제품)

주문서 변환기가 주문 파일을 저장하면 이 비서가 먼저 알아봅니다. 원문과 이전 주문을 비교하고, 원판이 모자라는지 계산해서
**현장 작업표**와 **Cutting Pro 가져오기용 csv**를 만듭니다. 원판이 모자라면 반장 승인을 받은 뒤에만 발주 요청을 보냅니다.
새 정보가 없으면 아무것도 하지 않습니다.

```
주문서 변환기 ──(주문 csv 저장)──▶ [판단 관문] ──깨움──▶ [Deep Agent] ──▶ 작업표.md + 주문_<번호>.csv ──▶ Cutting Pro 주문서 가져오기
                                       │                     │
                                     침묵(중복·해결)         └─ 원판 부족 → request_purchase ── 반장 승인/거절 (interrupt)
```

## 사용자 설정 (`profile.json`)
- 대상: 유리 공장 현장 반장
- 목표: 오늘 주문을 원판 재고 안에서 끝내고, 모자라면 미리 발주
- 선호: `긴급 우선` 또는 `원판 절약` (작업표 순서), `재고_여유_장` (발주 기준)

## 실행
```
pip install -r requirements.txt
python run.py                                        # 키 없이: 대본 모델로 흐름 재생
python run.py --model anthropic:claude-haiku-5-5     # 진짜 LLM (저장소 루트 .env 의 ANTHROPIC_API_KEY, 클라우드는 AGENT_API_KEY)
python run.py --profile profile_원판절약.json         # 선호를 바꿔 다시 실행
python run.py --ask                                  # 발주 승인을 터미널에서 직접
python tests/test_scenario.py                        # 시험 (대본 모델 시나리오 + 사용량)
python tests/test_scenario.py --model anthropic:claude-haiku-5-5   # 진짜 LLM이 대본과 같은 결과인지 항목별 비교
```
LangSmith에 남기려면 `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`를 설정하세요. 따로 설정하지 않아도 `runs/trace_*.jsonl`에
이벤트 → 관문 판정 → 도구 호출·결과 → 승인 결정 → 실제 행동/보류 사유가 한 줄씩 남습니다.

## 사용량 계산 (① — `agent/usage.py`)
Cutting Pro 작업 기록(csv/xlsx)으로 원판 종류별 하루 사용량을 계산합니다. `db/03_views.sql`의 `V_USAGE_RATE`와 같은 계산이고,
`db/02_data.sql`의 실제 기록으로 같은 숫자가 나오는지 시험합니다.
```
python -m agent.usage samples/작업기록_예시.csv                  # 표로 보기 (가상 기록)
python -m agent.usage samples/작업기록_예시.csv profile.json     # profile 설정으로
```
- 필수 칸: `start, simulation, glass_x, glass_y, thickness` (있으면 `test_mode`, `machine`도 씀)
- 시뮬레이션·시험 모드 줄은 뺌
- 재설치로 번호만 바뀐 같은 기계는 `data/machines.json`의 `같은_기계` 표(옛 번호 → 지금 번호)로 합침. 다른 공장 기계는 넣지 않음
- 설정(`profile.json`, 기획(A)이 정할 값 R1·R8 — `docs/06_규칙표_구성안.md`):
  `사용량_기간_일`(14), `사용량_기준`(`기계가 돈 날` 또는 `달력일`), `잔재_짧은변_mm`(0 = 잔재도 셈). 괄호는 지금 기본값 = db 뷰와 같은 동작.

## 예제 시나리오 (`scenario.json`, `samples/`)
| 이벤트 | 입력 | 결과 |
|---|---|---|
| E1 | 새 주문 HB-101 (5T) | 작업표 + 가져오기 csv, 재고 충분 → 발주 없음 |
| E2 | 같은 주문 다시 저장 | **침묵(중복)** — 에이전트 안 깨움 |
| E3 | 수정 주문 (수량 12→16, 8T 추가) | ★ 변경 표시 작업표, 8T 부족 → 발주 **승인** → 발주서 |
| E4 | 큰 새 주문 BR-7 | 5T 부족 → 발주 **거절** → 다시 묻지 않고 보류 기록 (8T는 승인된 발주로 충분해서 안 물음) |
| E5 | 8T 입고 | **침묵(해결)** — 발주 건 닫음 |
| E6 | 5T 입고 | **침묵(해결)** — 거절된 보류 건 해결, 닫은 8T는 다시 말하지 않음 |

선호를 `원판 절약`(여유 0장)으로 바꾸면 E3 발주가 4장에서 3장으로 줄고, 작업표가 긴급 순서가 아니라 큰 조각 순서로 바뀝니다.

## 구성
- `agent/shop.py`: 변환기 csv 읽기(Cutting Pro `OrderImport`와 같은 칸 이름·규칙), 재고, 상태, 원판 수 어림, 판단 관문
- `agent/io.py`: csv(UTF-8/CP949)·xlsx 표 읽기, 날짜·치수 읽기 (demo에서 옮김)
- `agent/usage.py`: 작업 기록 → 원판 종류별 하루 사용량 (①)
- `agent/build.py`: Deep Agent(`create_deep_agent`), 도구 7개, `interrupt_on={"request_purchase": ...}`
- `agent/offline_model.py`: 키 없이 흐름을 확인하는 대본 모델(시험·시연용, 제출 심사용 아님)
- `run.py`: 이벤트 재생, 승인 처리, 기록

## 기존 자산과 새로 만든 범위
- 기존: 주문서 변환기(업체 엑셀·PDF → 주문 csv), Cutting Pro(주문서 가져오기, 최적화·절단). 둘 다 고치지 않았습니다.
- 새로 만든 것: 이벤트 관문, 이전 상태 비교, 원판 부족 판단, 작업표, 발주 승인 흐름, 기록.

## 알려진 한계
- 원판 수는 선반식 어림입니다. 실제 배치는 Cutting Pro 최적화를 써야 하며, 다음 단계로 Core의 `Arrange`를 명령줄로 불러 정확한 수를 받을 수 있습니다.
- 재고가 줄어 새로 부족해지는 경우는 알림만 남기고 에이전트를 깨우지 않습니다.
- 발주는 파일(`output/발주요청_*.md`)로만 냅니다. 메일·카톡 연동은 붙이지 않았습니다.
