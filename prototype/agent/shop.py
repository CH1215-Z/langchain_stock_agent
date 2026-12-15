"""유리 재단 현장의 데이터: 주문서 변환기 파일 읽기, 원판 재고, 이전 상태, 원판 수 추정, 판단 관문.

LLM이 없어도 돌아가는 부분만 여기에 둔다(에이전트의 도구가 이걸 부른다).
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from dataclasses import dataclass, asdict, replace
from pathlib import Path

from .io import read_grids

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


def _header(cells: list[list[str]]) -> int:
    return next((i for i, r in enumerate(cells)
                 if {"w", "h"} <= {COLS.get(c.replace(" ", "").lower()) for c in r}), -1)


def read_order_checked(path: Path) -> tuple[list[Row], list[dict], str]:
    """주문서 변환기가 저장한 csv·xlsx 를 Cutting Pro 와 같은 규칙으로 읽고, 확인할 줄도 돌려준다.
    규칙: 폭·높이 없는 줄은 건너뜀, 수량이 없거나 이상하면 1.  xlsx 는 칸 이름(폭·높이)이 있는 첫 시트(활성 시트 먼저).
    돌려줌: (줄들, 확인할 것 [{행, 내용, 처리}], 읽은 시트 이름)"""
    grids = read_grids(path)
    sheet, cells, head = next(((n, c, _header(c)) for n, c in grids if _header(c) >= 0), ("", [], -1))
    if head < 0:
        raise ValueError(f"{Path(path).name}: 폭·높이 칸 이름이 없습니다 (주문서 변환기로 저장한 파일인지 확인하세요).")
    at = {}
    for i, c in enumerate(cells[head]):
        k = COLS.get(c.replace(" ", "").lower())
        if k and k not in at:
            at[k] = i
    rows, problems = [], []
    for n, r in enumerate(cells[head + 1:], head + 2):          # n = 파일에서 보이는 행 번호
        if not any(r):
            continue
        get = lambda k: r[at[k]].strip() if k in at and at[k] < len(r) else ""

        def num(k):
            try:
                return float(get(k).replace(",", ""))
            except ValueError:
                return None

        def note(what, how):
            problems.append({"행": n, "내용": what, "처리": how})

        w, h = num("w"), num("h")
        if not get("w") and not get("h"):
            note("폭·높이 없음 (" + " ".join(c for c in r if c)[:40] + ")", "건너뜀")
            continue
        bad = [f"{name} '{get(k)}'" for k, name, v in (("w", "폭", w), ("h", "높이", h)) if v is None or v <= 0]
        if bad:
            note(", ".join(bad) + " — 양수 숫자가 아님", "건너뜀")
            continue
        q = num("qty")
        if get("qty") and (q is None or q < 1 or not float(q).is_integer()):
            note(f"수량 '{get('qty')}' — 1 이상 정수가 아님", "1장으로 읽음")
        t = num("t")
        if t is None or t <= 0:
            note(f"두께 '{get('t')}' — 없음 또는 숫자가 아님", "원판 계산에서 빠짐")
        rows.append(Row(int(q) if q and q >= 1 and float(q).is_integer() else 1, w, h, t if t and t > 0 else None,
                        get("customer"), get("order"), get("material"), get("note"), get("rack"), get("piece")))
    if not rows:
        raise ValueError(f"{Path(path).name}: 가져올 줄이 없습니다.")
    return rows, problems, sheet


def read_order(path: Path) -> list[Row]:
    """read_order_checked 의 줄만."""
    return read_order_checked(path)[0]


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


def _shelves(pieces: list[tuple[float, float]], W: float, H: float, gap: float) -> int:
    """방향이 정해진 조각들을 선반식으로 배치 (높이 큰 순, 먼저 맞는 선반). 원판 수."""
    sheets: list[dict] = []                 # {선반: [[높이, 쓴 폭]], 쓴 높이}
    for w, h in sorted(pieces, key=lambda p: (-p[1], -p[0])):
        for sh in sheets:
            row = next((r for r in sh["선반"] if h <= r[0] and r[1] + gap + w <= W), None)
            if row:
                row[1] += gap + w
                break
            if sh["쓴_높이"] + gap + h <= H:
                sh["선반"].append([h, w])
                sh["쓴_높이"] += gap + h
                break
        else:
            sheets.append({"선반": [[h, w]], "쓴_높이": h})
    return len(sheets)


def _mixed(pieces: list[tuple[float, float]], W: float, H: float) -> int:
    """조각마다 눕힘/세움 중 들어가는 쪽 (예전 sheets_needed)."""
    items = sorted((tuple(sorted(p, reverse=True)) for p in pieces), key=lambda p: (-p[1], -p[0]))
    sheets: list[list[list[float]]] = []
    left_h: list[float] = []
    for a, b in items:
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


def fits(w: float, h: float, sheet_w: float, sheet_h: float, trim: float = 10, rotate: bool = True) -> bool:
    """조각이 원판(가장자리 trim 뺌)에 들어가는지."""
    W, H = sheet_w - 2 * trim, sheet_h - 2 * trim
    return (w <= W and h <= H) or (rotate and h <= W and w <= H)


def too_big(rows: list[Row], stock: dict[float, dict]) -> list[dict]:
    """재고 원판보다 큰 줄 → 확인할 줄. 이런 줄은 원판 어림에서 빠진다 (주문서 오타이거나 더 큰 원판이 필요)."""
    return [{"행": "-", "내용": f"{r.w:g}x{r.h:g} {r.t:g}T {r.qty}장 — 재고 원판 {stock[r.t]['폭']:g}x{stock[r.t]['높이']:g}보다 큼",
             "처리": "원판 계산에서 빠짐 (치수 오타인지, 더 큰 원판이 필요한지 확인)"}
            for r in rows if r.t in stock and not fits(r.w, r.h, stock[r.t]["폭"], stock[r.t]["높이"])]


def sheets_needed(pieces: list[tuple[float, float]], sheet_w: float, sheet_h: float, trim: float = 10,
                  gap: float = 0, rotate: bool = True) -> int:
    """원판 수 어림 (prototype 의 sheets_needed 와 demo 의 sheet_plan 을 합침, 12/14).
    선반식 배치를 조각 방향 몇 가지로 해 보고 가장 적은 장수. 실제 배치는 Cutting Pro 최적화가 한다 — 모자라는지 보는 데만 쓴다.
    trim = 원판 가장자리 여유(mm), gap = 조각 사이 간격(mm), rotate = 조각을 돌려 놓아도 되는지(무늬 방향이 있으면 False)."""
    W, H = sheet_w - 2 * trim, sheet_h - 2 * trim
    for w, h in pieces:
        if not ((w <= W and h <= H) or (rotate and h <= W and w <= H)):
            raise ValueError(f"{w:g}x{h:g} 조각이 원판({sheet_w:g}x{sheet_h:g}, 가장자리 {trim:g}mm 뺌)에 안 들어갑니다.")
    if not pieces:
        return 0
    if not rotate:
        return _shelves(list(pieces), W, H, gap)

    def fit(p, first):
        a, b = p if first else (p[1], p[0])
        return (a, b) if a <= W and b <= H else (b, a)

    lie = [fit((max(p), min(p)), True) for p in pieces]       # 긴 변을 가로로
    stand = [fit((min(p), max(p)), True) for p in pieces]     # 긴 변을 세로로
    tries = [_shelves(lie, W, H, gap), _shelves(stand, W, H, gap)]
    if gap == 0:
        tries.append(_mixed(pieces, W, H))
    return min(tries)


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
        for oid, o in self.d["orders"].items():
            if (replace and oid == replace[0]) or o.get("완료"):     # 작업 완료한 주문은 뺌 (한 주 재생)
                continue
            out += self.order_rows(oid)
        if replace:
            out += replace[1]
        return out


def margins(profile: dict, stock: dict[float, dict]) -> dict[float, int]:
    """두께별 여유 장수 (A 확정 ⑤: 여유는 `여유_일` 하나).
    하루 사용량(`하루`)을 아는 원판 = 올림(여유_일 × 하루 사용량), 사용 기록이 없는 원판만 `재고_여유_장`."""
    days, sheets = float(profile.get("여유_일", 0)), int(profile.get("재고_여유_장", 0))
    return {t: (math.ceil(days * s["하루"] - 1e-9) if s.get("하루") else sheets) for t, s in stock.items()}


def shortage(rows: list[Row], stock: dict[float, dict], margin: int | dict[float, int] = 0) -> dict[float, dict]:
    """두께별 필요 원판 / 재고 / 모자라는 수(여유 장수 포함). margin = 모든 두께 같은 장수, 또는 두께별(`margins`)."""
    out = {}
    for t in sorted({r.t for r in rows if r.t}):
        m = margin.get(t, 0) if isinstance(margin, dict) else margin
        s = stock.get(t)
        pieces = [(r.w, r.h) for r in rows if r.t == t and (not s or fits(r.w, r.h, s["폭"], s["높이"]))
                  for _ in range(r.qty)]
        if not s:
            out[t] = {"필요": None, "재고": 0, "부족": None, "원판": None, "메모": "이 두께의 원판이 재고 목록에 없음"}
            continue
        need = sheets_needed(pieces, s["폭"], s["높이"])
        out[t] = {"필요": need, "재고": s["수량"], "부족": max(0, need + m - s["수량"]),
                  "원판": f'{s["폭"]:g}x{s["높이"]:g}', "여유": m}
    return out


def diff(old: list[Row] | None, new: list[Row]) -> list[dict]:
    """줄 단위 변경점(같은 크기·두께·재질·비고 = 같은 줄)."""
    if old is None:
        return [{"변경": "신규", "줄": asdict(r)} for r in new]

    def by_key(rows):          # 같은 줄(크기·두께·재질·비고)이 여러 번 나오면 수량을 더함 — 한 줄만 지워도 보이게
        out: dict[tuple, Row] = {}
        for r in rows:
            out[r.key()] = replace(out[r.key()], qty=out[r.key()].qty + r.qty) if r.key() in out else r
        return out
    o, n = by_key(old), by_key(new)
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
        try:
            rows = read_order(path)
        except (ValueError, OSError) as e:      # 읽을 수 없는 파일은 에이전트도 할 일이 없음 → 사람에게 이유만
            return {"깨움": False, "판정": "읽기 실패", "주문": None, "사유": f"{e} — 파일 확인 필요"}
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
