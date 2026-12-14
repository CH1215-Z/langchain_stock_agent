"""파일 읽기 공통 부분 (demo/demo.py 에서 옮겨 옴).

csv(UTF-8 또는 CP949)와 xlsx(첫 번째 활성 시트)를 같은 방식으로 읽는다.
첫 줄은 칸 이름, 빈 줄은 건너뛴다. 필수 칸이 없으면 어느 칸이 없는지 알려 준다.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime
from pathlib import Path


def read_table(path: Path, required: tuple[str, ...] = ()) -> list[dict]:
    """표 파일을 [{칸 이름: 값}] 로 읽는다. xlsx 는 openpyxl 이 필요하다."""
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(path, read_only=True, data_only=True)
        try:
            header, *rows = book.active.values
        finally:
            book.close()
    else:
        raw = path.read_bytes()
        for enc in ("utf-8-sig", "cp949"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError(f"{path.name}: 글자 인코딩을 알 수 없습니다. UTF-8 또는 CP949로 저장하세요.")
        header, *rows = csv.reader(io.StringIO(text, newline=""))
    names = [str(v).strip() if v is not None else "" for v in header]
    missing = [c for c in required if c not in names]
    if missing:
        raise ValueError(f"{path.name}: 필수 칸이 없습니다: {', '.join(missing)}")
    return [dict(zip(names, r)) for r in rows
            if any(v is not None and str(v).strip() for v in r)]


def cell_text(v) -> str:
    """엑셀 칸 값을 글자로 (438.0 → '438', 빈 칸 → '')."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def read_grids(path: Path) -> list[tuple[str, list[list[str]]]]:
    """표 파일의 칸을 모두 글자로 읽는다. [(시트 이름, 줄들)] — csv 는 시트 하나(이름 ''), xlsx 는 활성 시트가 맨 앞."""
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook

        book = load_workbook(path, read_only=True, data_only=True)
        try:
            sheets = [book.active] + [ws for ws in book.worksheets if ws.title != book.active.title]
            return [(ws.title, [[cell_text(v) for v in r] for r in ws.values]) for ws in sheets]
        finally:
            book.close()
    if path.suffix.lower() == ".xls":
        raise ValueError(f"{path.name}: 예전 엑셀(.xls)은 못 읽습니다. 엑셀에서 .xlsx 로 다시 저장하세요.")
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"{path.name}: 글자 인코딩을 알 수 없습니다. UTF-8 또는 CP949로 저장하세요.")
    return [("", [[c.strip() for c in r] for r in csv.reader(io.StringIO(text, newline=""))])]


def to_day(value) -> date:
    """작업 시각을 날짜로. datetime, date, '2026-12-10 08:30:00', '2026-12-10', '261210' 을 받는다."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if len(text) == 6 and text.isdigit():
        return datetime.strptime("20" + text, "%Y%m%d").date()
    return datetime.fromisoformat(text).date()


def flag(value) -> bool:
    """0/1, true/false, 빈 칸(=0) 을 참·거짓으로."""
    if value is None:
        return False
    text = str(value).strip().lower()
    return text not in ("", "0", "0.0", "false", "no", "n")


def measure(value) -> float:
    """양수 치수(mm)."""
    number = float(value)
    if not 0 < number < float("inf"):
        raise ValueError(f"양수 치수가 필요합니다: {value}")
    return number
