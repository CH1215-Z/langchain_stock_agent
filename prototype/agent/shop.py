"""유리 재단 현장의 데이터: 주문서 변환기 파일 읽기, 원판 재고, 이전 상태, 원판 수 추정, 판단 관문.

LLM이 없어도 돌아가는 부분만 여기에 둔다(에이전트의 도구가 이걸 부른다).
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, asdict
from pathlib import Path

# 주문서 변환기가 저장하는 칸 이름(한국어/영어) — Cutting Pro OrderImport.ColOf 와 같게
COLS = {
    "수량": "qty", "qty": "qty", "quantity": "qty",
    "폭": "w", "가로": "w", "width": "w",
    "높이": "h", "세로": "h", "height": "h",
    "두께": "t", "thickness": "t",
    "고객": "customer", "customer": "customer",
    "주문": "order", "order": "order",
    "재질": "material", "material": "material",
    "비고": "note", "note": "note",
    "랙": "rack", "rack": "rack",
    "조각번호": "piece", "pieceno": "piece",
}


@dataclass(frozen=True)
class Row:
    qty: int
    w: float
    h: float
    t: float | None
    customer: str = ""
    order: str = ""
    material: str = ""
    note: str = ""
    rack: str = ""
    piece: str = ""

    def key(self) -> tuple:
        """같은 줄인지 볼 때 쓰는 값(수량·조각번호 제외)."""
        return (self.w, self.h, self.t, self.material, self.note)


def read_order(path: Path) -> list[Row]:
    """주문서 변환기가 저장한 csv 를 Cutting Pro 와 같은 규칙으로 읽는다(폭·높이 없는 줄은 건너뜀, 수량 없으면 1)."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        cells = list(csv.reader(f))
    head = next((i for i, r in enumerate(cells)
                 if {"w", "h"} <= {COLS.get(c.replace(" ", "").lower()) for c in r}), -1)
    if head < 0:
        raise ValueError("폭·높이 칸 이름이 없습니다 (주문서 변환기로 저장한 파일인지 확인하세요).")
    at = {}
    for i, c in enumerate(cells[head]):
        k = COLS.get(c.replace(" ", "").lower())
        if k and k not in at:
            at[k] = i
    rows = []
    for r in cells[head + 1:]:
        get = lambda k: r[at[k]].strip() if k in at and at[k] < len(r) else ""
        def num(k):
            try:
                return float(get(k))
            except ValueError:
                return None
        w, h = num("w"), num("h")
        if not w or not h or w <= 0 or h <= 0:
            continue
        q = num("qty")
        t = num("t")
        rows.append(Row(int(round(q)) if q and q >= 1 else 1, w, h, t if t and t > 0 else None,
                        get("customer"), get("order"), get("material"), get("note"), get("rack"), get("piece")))
    if not rows:
        raise ValueError("가져올 줄이 없습니다.")
    return rows


def order_id(rows: list[Row], path: Path) -> str:
    ids = {r.order for r in rows if r.order}
    return ids.pop() if len(ids) == 1 else path.stem


def fingerprint(rows: list[Row]) -> str:
    """내용 지문: 파일 이름·줄 순서와 상관없이 같은 주문이면 같다."""
    body = sorted((r.qty, r.w, r.h, r.t, r.material, r.note) for r in rows)
    return hashlib.sha256(json.dumps(body).encode()).hexdigest()[:12]


def read_stock(path: Path) -> dict[float, dict]:
    """원판 재고: 두께 → {폭, 높이, 수량}."""
    out = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            out[float(r["두께"])] = {"폭": float(r["폭"]), "높이": float(r["높이"]), "수량": int(r["수량"])}
    return out


def sheets_needed(pieces: list[tuple[float, float]], sheet_w: float, sheet_h: float, trim: float = 10) -> int:
    """원판 수 어림(선반식 배치, 회전 허용). 실제 배치는 Cutting Pro 최적화가 한다 — 여기선 모자라는지 보는 데만 쓴다."""
    W, H = sheet_w - 2 * trim, sheet_h - 2 * trim
    items = sorted((tuple(sorted(p, reverse=True)) for p in pieces), key=lambda p: (-p[1], -p[0]))
    sheets: list[list[list[float]]] = []   # 원판마다 선반 [남은 폭, 선반 높이]; 원판 남은 높이는 따로
    left_h: list[float] = []
    for a, b in items:                     # a ≥ b; 눕혀서(폭 a, 높이 b) 먼저, 안 되면 세워서
        if a > W and a > H:
            raise ValueError(f"{a}x{b} 조각이 원판({sheet_w}x{sheet_h})보다 큽니다.")
        placed = False
        for s, shelves in enumerate(sheets):
            for sh in shelves:
                for pw, ph in ((a, b), (b, a)):
                    if pw <= sh[0] and ph <= sh[1]:
                        sh[0] -= pw
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                for pw, ph in ((a, b), (b, a)):
                    if pw <= W and ph <= left_h[s]:
                        shelves.append([W - pw, ph])
                        left_h[s] -= ph
                        placed = True
                        break
            if placed:
                break
        if not placed:
            pw, ph = (a, b) if a <= W and b <= H else (b, a)
            sheets.append([[W - pw, ph]])
            left_h.append(H - ph)
    return len(sheets)


# ---------------------------------------------------------------- 상태 (이전에 본 것)

class State:
    """data/state.json: 처리한 주문(지문·줄), 재고 지문, 발주 건(두께별)."""

    def __init__(self, path: Path):
        self.path = path
        self.d = json.loads(path.read_text("utf-8")) if path.exists() else {"orders": {}, "stock": None, "purchases": {}}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), "utf-8")

    def order_rows(self, oid: str) -> list[Row] | None:
        o = self.d["orders"].get(oid)
        return [Row(**r) for r in o["rows"]] if o else None

    def put_order(self, oid: str, file: str, rows: list[Row]):
        self.d["orders"][oid] = {"file": file, "hash": fingerprint(rows), "rows": [asdict(r) for r in rows]}

    def active_rows(self, replace: tuple[str, list[Row]] | None = None) -> list[Row]:
        """진행 중인 주문 전체의 줄(지금 들어온 주문이 있으면 그걸로 바꿔서)."""
        out = []
        for oid in self.d["orders"]:
            if replace and oid == replace[0]:
                continue
            out += self.order_rows(oid)
        if replace:
            out += replace[1]
        return out


def shortage(rows: list[Row], stock: dict[float, dict], margin: int = 0) -> dict[float, dict]:
    """두께별 필요 원판 / 재고 / 모자라는 수(여유 장수 포함)."""
    out = {}
    for t in sorted({r.t for r in rows if r.t}):
        pieces = [(r.w, r.h) for r in rows if r.t == t for _ in range(r.qty)]
        s = stock.get(t)
        if not s:
            out[t] = {"필요": None, "재고": 0, "부족": None, "원판": None, "메모": "이 두께의 원판이 재고 목록에 없음"}
            continue
        need = sheets_needed(pieces, s["폭"], s["높이"])
        out[t] = {"필요": need, "재고": s["수량"], "부족": max(0, need + margin - s["수량"]),
                  "원판": f'{s["폭"]:g}x{s["높이"]:g}'}
    return out


def diff(old: list[Row] | None, new: list[Row]) -> list[dict]:
    """줄 단위 변경점(같은 크기·두께·재질·비고 = 같은 줄)."""
    if old is None:
        return [{"변경": "신규", "줄": asdict(r)} for r in new]
    o = {r.key(): r for r in old}
    n = {r.key(): r for r in new}
    out = []
    for k, r in n.items():
        if k not in o:
            out.append({"변경": "추가", "줄": asdict(r)})
        elif o[k].qty != r.qty:
            out.append({"변경": "수량", "이전": o[k].qty, "지금": r.qty, "줄": asdict(r)})
    for k, r in o.items():
        if k not in n:
            out.append({"변경": "삭제", "줄": asdict(r)})
    return out


# ---------------------------------------------------------------- 판단 관문 (LLM 전에)

def gate(event: dict, state: State, samples: Path, stock_path: Path, margin: int) -> dict:
    """에이전트를 깨울지 먼저 거른다. {'깨움': bool, '판정': str, '사유': str, ...}"""
    path = samples / event["파일"]
    if event["종류"] == "주문":
        rows = read_order(path)
        oid = order_id(rows, path)
        prev = state.d["orders"].get(oid)
        if prev and prev["hash"] == fingerprint(rows):
            return {"깨움": False, "판정": "침묵(중복)", "주문": oid,
                    "사유": f"주문 {oid} 은(는) {prev['file']} 과 내용이 같음 — 새 정보 없음"}
        return {"깨움": True, "판정": "정정" if prev else "신규", "주문": oid}

    if event["종류"] == "재고":
        new = read_stock(path)
        old = read_stock(stock_path)
        rows = state.active_rows()
        before, after = shortage(rows, old, margin), shortage(rows, new, margin)
        notes, wake = [], False
        for t, p in list(state.d["purchases"].items()):
            if p["상태"] == "해결":
                continue
            a = after.get(float(t))
            if a and a["부족"] == 0:
                notes.append(f"{t}T 발주 건({p['상태']}) — 입고로 재고 충분, 닫음")
                p["상태"] = "해결"
        for t, a in after.items():
            if a["부족"] and (before.get(t, {}).get("부족") or 0) < a["부족"]:
                wake = True     # 재고가 줄어 새로 모자라게 됨
        return {"깨움": wake, "판정": "재고 부족 발생" if wake else ("침묵(해결)" if notes else "침묵(영향 없음)"),
                "새재고": new, "사유": "; ".join(notes) or "진행 중 주문에 영향 없는 재고 변경"}

    return {"깨움": False, "판정": "침묵(모르는 이벤트)", "사유": event["종류"]}
