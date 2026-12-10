# 떨어지기 전에 — Oracle DB

| 파일 | 내용 |
|---|---|
| `01_schema.sql` | 테이블 11개 (Oracle). ERDCloud에서 DBMS를 Oracle로 두고 SQL 가져오기 하면 ERD가 그려짐 |
| `02_data.sql` | 데이터. 작업 기록 589줄(실제, 그중 시뮬레이션·시험 빼고 455장)과 예제 주문 2건, 예시 재고·공급처·반장 |
| `03_views.sql` | `V_DAILY_USAGE` 하루 사용량 → `V_USAGE_RATE` 최근 14일 하루 평균 → `V_STOCK_OUTLOOK` 남은 일수·발주 마감·할 일 |
| `tools/make_data.py` | cuttingpro-data의 joblog csv로 `02_data.sql`을 다시 만듦 |
| `tools/check.py` | SQL을 파싱해 SQLite로 옮겨 실제로 실행하고 숫자를 확인 |

## 실행 순서 (SQL Developer 또는 SQL*Plus)
```
@01_schema.sql
@02_data.sql
@03_views.sql
SELECT * FROM V_STOCK_OUTLOOK ORDER BY DAYS_TO_ORDER;
```

## 다시 만들기
```
python tools/make_data.py <cuttingpro-data 폴더> <주문 csv 폴더> > 02_data.sql
python tools/check.py
```

## 예시 값 (실제 아님)
- `STOCK`: 기계 987eecaf의 실제 하루 평균 x 며칠분 (3353x1829 3일분, 3353x2134 4일분, 3353x2286 5일분, 나머지 10일분), `IS_SAMPLE = 1`
- `SUPPLIER`, `SUPPLIER_ITEM`: 빠른유리(납기 1일, 52,000원), 싼유리(납기 3일, 46,000원) — 이름에 '(예시)'
- `OPERATOR`: 재고 여유 1일, 싼 곳 우선

## 알려진 한계
- 실제 Oracle에서는 아직 돌려보지 않음. SQL 파서로 Oracle 문법을 읽고 SQLite로 옮겨 실행해 확인함 (테이블 11개, 문장 854개, 뷰 결과)
- 기계가 어느 공장인지(`SITE_NAME`)는 데이터에 없어서 비워 둠
- 같은 주문번호의 수정본은 첫 판만 넣음. 판 관리는 에이전트가 `AGENT_EVENT`에 남김
