import argparse
import csv
import io
import json
import os
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
try:  # .env 가 있으면 키를 읽음 (데모 폴더 또는 저장소 루트)
    from dotenv import load_dotenv
    for env in (Path(__file__).with_name(".env"), Path(__file__).resolve().parents[1] / ".env"):
        if env.exists():
            load_dotenv(env)
            break
except ImportError:
    pass


SAMPLE_LOG = """start,simulation,glass_x,glass_y,thickness
2026-12-10,0,3048,2438,5
2026-12-10,0,3353,2438,5
2026-12-10,0,1205,700,5
""" + "2026-12-10,0,400,450,5\n" * 7
SAMPLE_ORDERS = """수량,폭,높이,두께,재질
1,438,2139,5,DEMO-GLASS-5T
1,439,2137,5,DEMO-GLASS-5T
1,438,2137,5,DEMO-GLASS-5T
1,436,2137,5,DEMO-GLASS-5T
2,439,2135,5,DEMO-GLASS-5T
4,438,2135,5,DEMO-GLASS-5T
"""
SAMPLE_STOCK = """재질,두께,원판폭,원판높이,현재고
DEMO-GLASS-5T,5,3048,2438,8
"""


def records(path, sample, columns):
    if path is None:
        reader = csv.reader(io.StringIO(sample))
        header, *rows = reader
    elif path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            header, *rows = workbook.active.values
        finally:
            workbook.close()
    else:
        raw = path.read_bytes()
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                content = raw.decode("cp949")
            except UnicodeDecodeError as error:
                raise ValueError(f"{path}: CSV 인코딩을 확인하세요. UTF-8 또는 CP949로 저장하세요.") from error
        header, *rows = csv.reader(io.StringIO(content, newline=""))
    names = [str(value).strip() for value in header]
    missing = set(columns) - set(names)
    if missing:
        raise ValueError(f"{path or '예제'} 필수 열 누락: {', '.join(sorted(missing))}")
    return [
        dict(zip(names, row))
        for row in rows
        if any(value is not None and str(value).strip() for value in row)
    ]


def whole(value, minimum=1):
    number = float(value)
    if not number.is_integer() or number < minimum:
        raise ValueError(f"{minimum} 이상의 정수가 필요합니다: {value}")
    return int(number)


def measure(value):
    number = float(value)
    if not 0 < number < float("inf"):
        raise ValueError(f"양수 치수가 필요합니다: {value}")
    return number


def material_key(row):
    material = str(row["재질"] or "").strip()
    if not material:
        raise ValueError("재질을 입력하세요.")
    return material, measure(row["두께"])


def work_day(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if len(text) == 6 and text.isdigit():
        return datetime.strptime("20" + text, "%Y%m%d").date().isoformat()
    return datetime.fromisoformat(text).date().isoformat()


def sheet_plan(pieces, width, height, gap, trim):
    available_width = width - 2 * trim
    available_height = height - 2 * trim
    sheets = []
    for part_width, part_height in sorted(pieces, key=lambda part: (-part[1], -part[0])):
        if part_width > available_width or part_height > available_height:
            raise ValueError(f"원판에 배치할 수 없는 조각: {part_width:g} × {part_height:g} mm")
        for sheet in sheets:
            for row in sheet["rows"]:
                if part_height <= row["height"] and row["used_width"] + gap + part_width <= available_width:
                    row["used_width"] += gap + part_width
                    row["count"] += 1
                    break
            else:
                if sheet["used_height"] + gap + part_height > available_height:
                    continue
                sheet["rows"].append({"height": part_height, "used_width": part_width, "count": 1})
                sheet["used_height"] += gap + part_height
            break
        else:
            sheets.append({
                "rows": [{"height": part_height, "used_width": part_width, "count": 1}],
                "used_height": part_height,
            })
    return [sum(row["count"] for row in sheet["rows"]) for sheet in sheets]


def forecast(args):
    logs = records(args.log, SAMPLE_LOG, ("start", "simulation", "glass_x", "glass_y", "thickness"))
    orders = records(args.orders, SAMPLE_ORDERS, ("수량", "폭", "높이", "두께", "재질"))
    inventory = records(args.stock, SAMPLE_STOCK, ("재질", "두께", "원판폭", "원판높이", "현재고"))

    historical = Counter()
    for row in logs:
        # 시뮬레이션·시험 모드는 원판을 쓰지 않으므로 뺀다 (test_mode 열이 없는 로그는 시뮬레이션만 봄)
        if whole(row["simulation"], 0) != 0 or whole(row.get("test_mode") or 0, 0) != 0:
            continue
        key = (work_day(row["start"]), *(measure(row[col]) for col in ("glass_x", "glass_y", "thickness")))
        historical[key] += 1

    stock = {}
    for row in inventory:
        key = material_key(row)
        if key in stock:
            raise ValueError(f"데모는 재질·두께별 원판 규격 1개를 지원합니다: {key}")
        stock[key] = measure(row["원판폭"]), measure(row["원판높이"]), whole(row["현재고"], 0)

    demand = defaultdict(list)
    for row in orders:
        piece = measure(row["폭"]), measure(row["높이"])
        demand[material_key(row)].extend([piece] * whole(row["수량"]))

    predictions = []
    for (material, thickness), pieces in demand.items():
        entry = stock.get((material, thickness))
        result = {"재질": material, "두께_mm": thickness, "주문_조각수": len(pieces)}
        if entry is None:
            predictions.append({**result, "상태": "보류", "근거": "해당 재질·두께 현재고 정보 없음"})
            continue
        width, height, on_hand = entry
        try:
            placement = sheet_plan(pieces, width, height, args.gap_mm, args.trim_mm)
        except ValueError as error:
            predictions.append({**result, "상태": "보류", "근거": str(error)})
            continue
        required = len(placement)
        predictions.append({
            **result, "원판_폭_mm": width, "원판_높이_mm": height,
            "현재고_장": on_hand, "예상_사용_장": required,
            "작업후_예상재고_장": max(0, on_hand - required), "부족_장": max(0, required - on_hand),
            "원판별_배치_조각수": placement,
            "상태": "부족" if required > on_hand else "충분",
        })

    return {
        "실제_사용_합계_장": sum(historical.values()),
        "실제_사용_집계": [
            {"일자": day, "폭_mm": width, "높이_mm": height, "두께_mm": thickness, "사용_장": count}
            for (day, width, height, thickness), count in sorted(historical.items())
        ],
        "예상_재고": predictions,
        "계산_조건": {
            "제외": "simulation=1 또는 test_mode=1 (원판을 쓰지 않음)",
            "절단_간격_mm": args.gap_mm, "가장자리_여유_mm": args.trim_mm,
            "배치": "높이 우선 행 배치, 회전 없음",
            "현재고": "과거 작업 차감이 반영된 주문 처리 전 기준",
        },
    }


def run_agent(args):
    from deepagents import create_deep_agent

    def calculate_inventory() -> str:
        """Read inventory, CuttingPro logs and orders, then compute forecast and shortage in sheets."""
        result = json.dumps(forecast(args), ensure_ascii=False, indent=2)
        print(result, flush=True)
        return result

    agent = create_deep_agent(
        model=os.getenv("DEMO_MODEL", "anthropic:claude-haiku-5-5"),
        tools=[calculate_inventory],
        system_prompt=(
            "현장 반장의 유리 재고를 검토한다. 항상 calculate_inventory를 호출한다. "
            "도구 결과의 현재고, 필요 매수, 예상 잔량, 부족이나 보류 여부를 한국어로 요약한다. "
            "도구가 반환한 수치만 사용한다. 부족 시 발주 검토 대상으로 표시한다."
        ),
    )
    result = agent.invoke({"messages": [{"role": "user", "content": "새 주문의 예상 재고를 알려줘."}]})
    print(result["messages"][-1].content)


def main():
    parser = argparse.ArgumentParser(description="떨어지기 전에 | 유리 원판 재고 데모")
    for kind in ("log", "orders", "stock"):
        parser.add_argument(f"--{kind}", type=Path)
    parser.add_argument("--gap-mm", type=float, default=3)
    parser.add_argument("--trim-mm", type=float, default=5)
    parser.add_argument("--agent", action="store_true")
    args = parser.parse_args()
    if not all(0 <= value < float("inf") for value in (args.gap_mm, args.trim_mm)):
        parser.error("간격과 여유는 0 이상이어야 합니다.")
    if any((args.log, args.orders, args.stock)) and not all((args.log, args.orders, args.stock)):
        parser.error("내 파일을 사용하려면 --log, --orders, --stock을 모두 지정하세요.")
    try:
        if args.agent:
            run_agent(args)
        else:
            print(json.dumps(forecast(args), ensure_ascii=False, indent=2))
    except (ValueError, TypeError, OSError, ImportError) as error:
        parser.exit(1, f"실행 오류: {error}\n")


if __name__ == "__main__":
    main()
