# 떨어지기 전에 — 초기 데모 (참고용)

> **참고용입니다.** 이 데모의 기능(작업 기록·주문서 읽기, 원판 수 어림, 부족 계산)은 모두 [`prototype/`](../prototype/)에 옮겨 합쳤습니다. 제출 작품과 실행은 `prototype/`(`python app.py` 반장 화면, `python run.py`)을 보세요. 단, `morning_check/`의 아침 점검 시연 입력은 prototype이 지금도 그대로 읽습니다.

커팅프로 작업 로그와 변환 후 주문서를 읽어 유리 원판 사용량과 작업 후 예상 재고를 보여주는 데모입니다.

## 실행

`demo` 폴더에서 실행합니다. Python 3.11 이상을 사용하세요.

```powershell
python -X utf8 demo.py
```

예제 로그 10행과 주문서 6행이 내장돼 있습니다. 현재고는 3048 × 2438 × 5 mm 브론즈사틴 원판 8장으로 가정합니다. 기본 설정에서 실제 사용 집계는 10장이고, 주문 조각 10개는 원판 2장에 6개와 4개로 배치됩니다. 작업 후 예상 재고는 6장입니다.

## 내 파일 사용

```powershell
python -m pip install openpyxl
python -X utf8 demo.py --log "커팅프로 데이터.xlsx" --orders "주문서예제_변환후.xlsx" --stock "현재고.csv"
```

두 주문서 예제는 새로 만든 가상 자료입니다. 변환 전의 동·호수와 품목은 변환 후의 비고·재질 및 검토 시트에 대응합니다. 변환 전 10개 행과 변환 후 6개 행의 총 주문 조각 수는 모두 16개입니다.

입력은 XLSX 첫 번째 활성 시트 또는 UTF-8 CSV입니다. 첫 행에 열 이름을 넣으세요. 현재고 예시는 `현재고.csv`입니다. 규격 단위는 mm, 원판 수량 단위는 장입니다.

| 입력 | 필수 열 |
|---|---|
| 커팅프로 로그 | start, simulation, glass_x, glass_y, thickness (test_mode 있으면 사용) |
| 변환 후 주문서 | 수량, 폭, 높이, 두께, 재질 |
| 현재고 | 재질, 두께, 원판폭, 원판높이, 현재고 |

## Deep Agents 실행

```powershell
python -m pip install -r requirements.txt
# 저장소 루트의 .env.example 을 .env 로 복사해 ANTHROPIC_API_KEY 를 넣거나:
$env:ANTHROPIC_API_KEY = Read-Host "Anthropic API 키" -MaskInput
python -X utf8 demo.py --agent
```

같은 파일 옵션을 함께 사용할 수 있습니다. 기본 모델은 `anthropic:claude-haiku-5-5`(팀 크레딧)이며 `DEMO_MODEL`로 바꿀 수 있습니다. GPT를 쓰려면 `pip install langchain-openai` 후 `$env:DEMO_MODEL = "openai:gpt-4.1-mini"`, `OPENAI_API_KEY`를 설정하세요. 모델에는 도구가 만든 집계와 예상 재고가 전달됩니다.

## 계산 조건

- `simulation=1` 또는 `test_mode=1`인 기록은 원판을 쓰지 않으므로 사용량에서 뺍니다.
- 현재고는 커팅프로 과거 작업 차감이 반영된 시점의 수량입니다. 커팅프로 집계에는 재질 코드가 없으므로 규격별 실제 사용량으로 표시합니다.
- 재질·두께별 원판 규격 하나를 사용합니다. 조각을 회전하지 않고 높이 순서대로 행에 배치합니다. 절단 간격 3 mm와 원판 가장자리 여유 5 mm는 데모 가정이며 `--gap-mm`, `--trim-mm`로 바꿀 수 있습니다. 실제 절단 배치와 필요 매수가 달라질 수 있습니다.
- 주문은 작업 예정 전체로 처리합니다. 현재고 항목이 없거나 조각이 원판에 들어가지 않으면 그 재질의 예측을 보류합니다.
