"""cuttingpro-data 의 작업 기록 csv 와 예제 주문으로 02_data.sql 을 만든다.

    python tools/make_data.py <cuttingpro-data 폴더> <주문 csv 폴더> > 02_data.sql

작업 기록·주문은 실제 파일 그대로, 재고·공급처·사용자는 예시 값(IS_SAMPLE=1, 이름에 '예시').
"""
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

data_dir, orders_dir = Path(sys.argv[1]), Path(sys.argv[2])
MAIN = "cuttingpro-987eecaf"      # 재고 예시를 붙일 기계 (12월 기록이 가장 많음)
COUNTED_AT = "2026-12-09 18:00:00"
COVER_DAYS = {(5.0, 3353, 2134): 4, (5.0, 3353, 1829): 3, (5.0, 3353, 2286): 5}   # 나머지 10일분


def q(s):
    return "NULL" if s is None or s == "" else "'" + str(s).replace("'", "''") + "'"


def d(s):
    return f"TO_DATE('{s}', 'YYYY-MM-DD HH24:MI:SS')"


out = ["-- 떨어지기 전에 — 데이터 (tools/make_data.py 로 생성)",
       "-- JOB_LOG, CUSTOMER_ORDER, ORDER_LINE: 실제 파일 / STOCK, SUPPLIER, OPERATOR: 예시 값", ""]

machines, sheets, jobs = [], {}, []
for f in sorted(data_dir.glob("machines/*/joblog-*.csv")):
    m = f.parent.name
    if m not in machines:
        machines.append(m)
    for r in csv.DictReader(open(f, encoding="utf-8-sig")):
        key = (float(r["thickness"]), int(float(r["glass_x"])), int(float(r["glass_y"])))
        sheets.setdefault(key, len(sheets) + 1)
        jobs.append((m, key, r))
jobs.sort(key=lambda j: (j[2]["start"], j[0]))

for m in machines:
    out.append(f"INSERT INTO MACHINE (MACHINE_ID, SITE_NAME, EDITION) VALUES ({q(m)}, NULL, NULL);")
for (t, w, h), i in sheets.items():
    out.append(f"INSERT INTO SHEET_TYPE (SHEET_TYPE_ID, THICKNESS_MM, WIDTH_MM, HEIGHT_MM) VALUES ({i}, {t:g}, {w}, {h});")
for n, (m, key, r) in enumerate(jobs, 1):
    out.append("INSERT INTO JOB_LOG (JOB_ID, MACHINE_ID, SHEET_TYPE_ID, STARTED_AT, RUN_SECONDS, APP_VERSION, SOURCE, PAGE_NO, PAGE_COUNT, "
               f"PIECES, CUT_MM, IS_SIMULATION, IS_TEST_MODE) VALUES ({n}, {q(m)}, {sheets[key]}, {d(r['start'])}, {r['seconds']}, "
               f"{q(r['version'])}, {q(r['source'])}, {r['page']}, {r['pages']}, {r['pieces']}, {r['cut_mm']}, "
               f"{1 if r['simulation'] != '0' else 0}, {1 if r['test_mode'] != '0' else 0});")

# 예시 재고: MAIN 기계의 최근 14일 실제 하루 평균 x 며칠분
real = [(key, r["start"][:10]) for m, key, r in jobs if m == MAIN and r["simulation"] == "0" and r["test_mode"] == "0"]
last = max(day for _, day in real)
from datetime import date, timedelta
since = (date.fromisoformat(last) - timedelta(days=14)).isoformat()
recent = [(k, day) for k, day in real if day > since]
days = len({day for _, day in recent})
used = Counter(k for k, _ in recent)
out.append("")
for key, n in used.most_common():
    avg = n / days
    if avg < 0.5:
        continue
    cover = COVER_DAYS.get(key, 10)
    out.append(f"INSERT INTO STOCK (MACHINE_ID, SHEET_TYPE_ID, QTY_ON_HAND, COUNTED_AT, IS_SAMPLE) VALUES "
               f"({q(MAIN)}, {sheets[key]}, {round(avg * cover)}, {d(COUNTED_AT)}, 1);  -- 하루 {avg:.2f}장 x {cover}일분")

out += ["",
        "INSERT INTO SUPPLIER (SUPPLIER_ID, SUPPLIER_NAME, ORDER_CHANNEL) VALUES (1, '빠른유리 (예시)', 'EMAIL');",
        "INSERT INTO SUPPLIER (SUPPLIER_ID, SUPPLIER_NAME, ORDER_CHANNEL) VALUES (2, '싼유리 (예시)', 'EMAIL');"]
for key, i in sheets.items():
    if key[0] == 5.0:
        out.append(f"INSERT INTO SUPPLIER_ITEM (SUPPLIER_ID, SHEET_TYPE_ID, UNIT_PRICE, LEAD_DAYS, MIN_QTY) VALUES (1, {i}, 52000, 1, 5);")
        out.append(f"INSERT INTO SUPPLIER_ITEM (SUPPLIER_ID, SHEET_TYPE_ID, UNIT_PRICE, LEAD_DAYS, MIN_QTY) VALUES (2, {i}, 46000, 3, 10);")
out.append(f"INSERT INTO OPERATOR (OPERATOR_ID, OPERATOR_NAME, MACHINE_ID, SAFETY_DAYS, SUPPLIER_RULE) VALUES (1, '현장 반장 (예시)', {q(MAIN)}, 1, 'CHEAPEST');")

# 주문서 변환기 형식 주문 (예제 파일)
out.append("")
cols = {"수량": "qty", "폭": "w", "높이": "h", "두께": "t", "고객": "c", "주문": "o", "재질": "mat", "비고": "note", "랙": "rack", "조각번호": "pno"}
for f in sorted(orders_dir.glob("*.csv")):
    rows = [{cols[k]: v for k, v in r.items() if k in cols} for r in csv.DictReader(open(f, encoding="utf-8-sig"))]
    if not rows or "w" not in rows[0] or "o" not in rows[0]:
        continue
    oid = rows[0]["o"]
    fp = hashlib.sha256(json.dumps(sorted((r["qty"], r["w"], r["h"], r["t"], r["mat"], r["note"]) for r in rows)).encode()).hexdigest()[:12]
    if any(f"VALUES ({q(oid)}," in line for line in out):
        continue   # 같은 주문번호의 다른 판(복사본·수정본)은 처음 것만 넣음 — 판 관리는 에이전트가 함
    out.append(f"INSERT INTO CUSTOMER_ORDER (ORDER_NO, CUSTOMER_NAME, FILE_NAME, FINGERPRINT, RECEIVED_AT) VALUES "
               f"({q(oid)}, {q(rows[0]['c'])}, {q(f.name)}, {q(fp)}, {d(COUNTED_AT)});")
    for n, r in enumerate(rows, 1):
        out.append("INSERT INTO ORDER_LINE (ORDER_NO, LINE_NO, QTY, WIDTH_MM, HEIGHT_MM, THICKNESS_MM, MATERIAL, NOTE, RACK, PIECE_NO) VALUES "
                   f"({q(oid)}, {n}, {r['qty']}, {r['w']}, {r['h']}, {r['t'] or 'NULL'}, {q(r['mat'])}, {q(r['note'])}, {q(r['rack'])}, {q(r['pno'])});")

out.append("\nCOMMIT;")
print("\n".join(out))
print(f"-- 기계 {len(machines)}대, 원판 종류 {len(sheets)}개, 작업 기록 {len(jobs)}줄", file=sys.stderr)
