"""오라클 SQL 파일들을 파싱하고, SQLite 로 옮겨 실제로 실행해 본다(제약조건·외래키·뷰 숫자 확인)."""
import sqlite3, sys, sqlglot
from pathlib import Path
db = sqlite3.connect(":memory:"); db.execute("PRAGMA foreign_keys=ON")
import math, datetime
# 오라클 DATE 처럼 날짜를 '일' 단위 숫자로 (율리우스일): DATE - 14 = 14일 전, TRUNC = 그날 0시
def jd(s): return datetime.datetime.fromisoformat(s).replace(tzinfo=datetime.timezone.utc).timestamp() / 86400 + 2440587.5
db.create_function("STR_TO_DATE", 2, lambda s, f: jd(s))
db.create_function("TRUNC", 1, lambda x: math.floor(x - 0.5) + 0.5)
for f in ["01_schema.sql", "02_data.sql", "03_views.sql"]:
    stmts = [s for s in sqlglot.parse(Path(f).read_text("utf-8"), read="oracle") if s]
    ok = 0
    for s in stmts:
        sql = s.sql(dialect="sqlite").replace("CREATE OR REPLACE VIEW", "CREATE VIEW")
        if sql.upper().startswith(("COMMENT", "COMMIT")): ok += 1; continue
        try: db.execute(sql); ok += 1
        except Exception as e: print(f, "FAIL:", e, "\n ", sql[:300]); sys.exit(1)
    print(f, "문장", len(stmts), "실행", ok)
for t in ["MACHINE","SHEET_TYPE","JOB_LOG","STOCK","SUPPLIER_ITEM","CUSTOMER_ORDER","ORDER_LINE"]:
    print(t, db.execute(f"select count(*) from {t}").fetchone()[0])
print("실제 작업:", db.execute("select count(*) from JOB_LOG where IS_SIMULATION=0 and IS_TEST_MODE=0").fetchone()[0])
for r in db.execute("select MACHINE_ID, WIDTH_MM, HEIGHT_MM, QTY_ON_HAND, AVG_PER_WORK_DAY, DAYS_LEFT, LEAD_DAYS, SAFETY_DAYS, DAYS_TO_ORDER, ACTION from V_STOCK_OUTLOOK order by DAYS_TO_ORDER"):
    print(r)
if "-v" in sys.argv:
    for r in db.execute("select * from V_USAGE_RATE where MACHINE_ID='cuttingpro-987eecaf' order by USED_14D desc limit 5"): print(r)
    print(db.execute("select count(distinct USE_DATE), min(USE_DATE), max(USE_DATE) from V_DAILY_USAGE where MACHINE_ID='cuttingpro-987eecaf'").fetchone())
