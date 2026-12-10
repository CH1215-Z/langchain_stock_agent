"""시나리오 시험(키 없이): python -I tests/test_scenario.py  또는  pytest tests"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def replay(*args):
    subprocess.run([sys.executable, "run.py", *args], cwd=ROOT, check=True, capture_output=True)
    name = "원판절약" if "profile_원판절약.json" in args else "긴급우선"
    return {r["이벤트"]["id"]: r for r in map(json.loads, (ROOT / "runs" / f"trace_{name}.jsonl").read_text("utf-8").splitlines())}


def test_scenario():
    t = replay()
    assert t["E1"]["관문"]["판정"] == "신규" and t["E1"]["행동"] == []                 # 재고 충분 → 작업표만
    assert t["E2"]["관문"]["판정"] == "침묵(중복)" and "도구" not in t["E2"]           # 에이전트 안 깨움
    assert [a["결정"] for a in t["E3"]["승인"]] == ["승인"]
    assert t["E3"]["행동"][0]["행동"] == "발주 요청 보냄" and t["E3"]["행동"][0]["수량"] == 4
    assert [a["결정"] for a in t["E4"]["승인"]] == ["거절"]                            # 8T는 승인된 발주로 충분 → 5T만 요청
    assert t["E4"]["승인"][0]["인자"]["thickness"] == 5.0
    assert t["E4"]["행동"][0]["행동"] == "보류"                                         # 거절 → 다시 안 묻고 보류
    assert not (ROOT / "output" / "발주요청_BR-7_5T.md").exists()                       # 거절된 행동은 실행 안 됨
    assert t["E5"]["관문"]["판정"] == "침묵(해결)" and "8T" in t["E5"]["최종"]
    assert "5T" in t["E6"]["최종"] and "8T" not in t["E6"]["최종"]                     # 이미 닫은 건은 다시 말 안 함
    csv = (ROOT / "output" / "주문_HB-101.csv").read_text("utf-8-sig").splitlines()
    assert csv[0] == "수량,폭,높이,두께,고객,주문,재질,비고,랙,조각번호" and "긴급" in csv[1]   # 긴급 우선


def test_profile_changes_behaviour():
    t = replay("--profile", "profile_원판절약.json", "--only", "E3")
    assert t["E3"]["행동"][0]["수량"] == 3                                               # 여유 0장 → 3장만
    csv = (ROOT / "output" / "주문_HB-101.csv").read_text("utf-8-sig").splitlines()
    assert csv[1].startswith("8,1200,1800,5")                                            # 큰 조각부터


if __name__ == "__main__":
    test_scenario()
    test_profile_changes_behaviour()
    import test_usage                                                                   # ① 사용량 계산
    for t in test_usage.TESTS:
        t()
    print("ok")
