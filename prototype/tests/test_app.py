"""반장 화면(app.py) 세션: 화면에서 승인/거절해도 run.py 와 같은 판단·수량이 나오는지, 주문서 올리기가 되는지 (대본 모델)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402


def play(s, reject=()):
    """작업 스레드를 끝까지 돌리며 승인 요청에 답한다."""
    s.start(until_end=True)
    t0 = time.time()
    while s.busy and time.time() - t0 < 60:
        if s.pending:
            s.answer_pending(s.pending["이벤트"]["id"] not in reject)
        time.sleep(0.02)
    assert not s.busy and s.error is None, s.error
    return {e["id"]: e for e in s.state()["타임라인"]}


def test_week_screen_matches_cli():
    tl = play(app.Session("한주", "절약형", "대본"), reject={"W5"})
    assert tl["W3"]["깨움"] is False and "중복" in tl["W3"]["최종"]          # 같은 주문 다시 저장 → 조용히
    assert tl["W5"]["승인"] == [{"결정": "거절", "공급처": "일반 납품처", "수량": 25}]
    assert tl["W6"]["승인"] == [] and "거절 후 같은 단계" in tl["W6"]["판정"]   # 거절 후 같은 단계 → 다시 안 물음
    assert tl["W7"]["승인"] == [{"결정": "승인", "공급처": "긴급 납품처", "수량": 33}]


def test_morning_screen_matches_cli():
    tl = play(app.Session("아침점검4일", "절약형", "대본"), reject={"D3"})
    assert tl["D3"]["승인"][0]["수량"] == 29 and tl["D3"]["승인"][0]["결정"] == "거절"
    assert tl["D4"]["승인"] == [{"결정": "승인", "공급처": "긴급 납품처", "수량": 23}]


def test_upload_order():
    s = app.Session("한주", "절약형", "대본")
    s.start()
    while s.busy:
        time.sleep(0.02)
    assert s.upload("주문.txt", b"x") is not None                        # csv·xlsx 만
    assert s.upload("세움빌라_C.xlsx", (app.ROOT / "samples" / "세움빌라_C.xlsx").read_bytes()) is None
    while s.busy:
        if s.pending:
            s.answer_pending(True)
        time.sleep(0.02)
    first = s.state()["타임라인"][0]
    assert first["id"] == "U1" and first["종류"] == "주문" and s.error is None
    assert any(f["종류"] == "작업표" for f in s.files())


TESTS = [test_week_screen_matches_cli, test_morning_screen_matches_cli, test_upload_order]
