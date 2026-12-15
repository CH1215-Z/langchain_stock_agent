"""서브 시연 — 매장 (가상, scenario_store.json): 유리와 같은 엔진이 품목 2개(통·줄)에도 같은 규칙으로 움직이는지 (대본 모델)."""
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run as cli  # noqa: E402
from agent import store  # noqa: E402
from agent.offline_model import OfflineModel  # noqa: E402

SPEC = json.loads((ROOT / "scenario_store.json").read_text("utf-8"))
VAN, CUP = "바닐라 아이스크림 4.5L 통", "포장 컵 16oz (50개 1줄)"


def replay(profile):
    out = Path(tempfile.mkdtemp())
    recs = store.replay(SPEC, cli.load_profile(profile), OfflineModel(), out, lambda c, a: c["승인"] == "승인")
    return {r["이벤트"]["id"]: r for r in recs}, sorted(p.name for p in out.iterdir())


def sent(rec, item):
    return [(a["공급처"], a["수량"], a["금액"]) for a in rec["행동"] if a["행동"] == "발주 요청 보냄" and a["품목"] == item]


def test_store_saving():
    """절약형: 금 침묵 → 토 바닐라 곧 주문(거절)·컵 곧 주문(싼 온라인몰 승인) → 주말 판매 뒤 일요일 바닐라만 더 나빠져
    동네 도매상으로 다시 알림, 컵은 오는 입고를 세어 침묵 → 월 입고 후 모두 침묵."""
    r, files = replay("절약형")
    assert all(not g["깨움"] for g in r["S1"]["관문"].values())
    assert r["S2"]["관문"][VAN]["단계"] == "곧 주문" and sent(r["S2"], VAN) == []
    assert any(a["행동"] == "보류" for a in r["S2"]["행동"])
    assert sent(r["S2"], CUP) == [("포장재 온라인몰", 25, 112500)]
    assert r["S3"]["관문"][VAN]["판정"] == "알림(곧 주문 → 지금 주문, 더 나빠짐)"
    assert sent(r["S3"], VAN) == [("동네 도매상", 18, 648000)]
    assert r["S3"]["관문"][CUP]["단계"] == "충분" and r["S3"]["관문"][CUP]["입고_예정_반영"] == 25
    assert all(g["단계"] == "충분" for g in r["S4"]["관문"].values()) and r["S4"]["관문"][VAN]["현재고"] == 20
    assert files == ["발주요청_S2_cup-16oz.md", "발주요청_S3_vanilla-tub.md"]
    assert "통당" in r["S3"]["최종"] and "18통" in r["S3"]["최종"]       # 단위가 '장'이 아니라 품목 단위


def test_store_steady():
    """안정형: 여유 2일·빠른 곳 우선이라 금요일부터 동네 도매상으로 미리 주문."""
    r, _ = replay("안정형")
    assert sent(r["S1"], VAN) == [("동네 도매상", 11, 396000)]
    assert sent(r["S1"], CUP) == [("동네 도매상", 12, 66000)]


def test_store_screen():
    """반장(점장) 화면에서 토요일 바닐라만 거절 → CLI 와 같은 결과, 말·단위도 매장 것."""
    import app
    s = app.Session("매장", "절약형", "대본")
    s.start(until_end=True)
    t0 = time.time()
    while s.busy and time.time() - t0 < 60:
        if s.pending:
            s.answer_pending(not (s.pending["이벤트"]["id"] == "S2" and s.pending["원판"] == VAN))
        time.sleep(0.02)
    st = s.state()
    assert s.error is None and st["말"]["호칭"] == "점장" and st["대상"].startswith("동네 아이스크림 가게")
    tl = {e["id"]: e for e in st["타임라인"] if e["id"]}
    assert [(a["결정"], a["수량"], a["단위"]) for a in tl["S2"]["승인"]] == [("거절", 15, "통"), ("승인", 25, "줄")]
    assert tl["S3"]["승인"] == [{"결정": "승인", "공급처": "동네 도매상", "수량": 18, "단위": "통"}]
    assert {c["원판"]: c["단위"] for c in st["재고"]} == {VAN: "통", CUP: "줄"}
    assert len([f for f in st["파일"] if f["종류"] == "발주 요청서"]) == 2


TESTS = [test_store_saving, test_store_steady, test_store_screen]
