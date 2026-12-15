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
    assert tl["W5"]["승인"] == [{"결정": "거절", "공급처": "일반 납품처", "수량": 25, "단위": "장"}]
    assert tl["W6"]["승인"] == [] and "거절 후 같은 단계" in tl["W6"]["판정"]   # 거절 후 같은 단계 → 다시 안 물음
    assert tl["W7"]["승인"] == [{"결정": "승인", "공급처": "긴급 납품처", "수량": 33, "단위": "장"}]


def test_morning_screen_matches_cli():
    tl = play(app.Session("아침점검4일", "절약형", "대본"), reject={"D3"})
    assert tl["D3"]["승인"][0]["수량"] == 29 and tl["D3"]["승인"][0]["결정"] == "거절"
    assert tl["D4"]["승인"] == [{"결정": "승인", "공급처": "긴급 납품처", "수량": 23, "단위": "장"}]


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




def test_restart_stops_old_run():
    """처리 중에 '처음부터' → 옛 작업은 멈추고(승인 대기는 거절), 더 진행하지 않는다."""
    s = app.Session("한주", "절약형", "대본")
    s.start(until_end=True)
    while not s.pending:                     # W5 승인 대기
        time.sleep(0.02)
    s.stop()
    assert not s.thread.is_alive() and not s.busy
    assert s.i < len(s.events)               # 끝까지 가지 않음
    assert s.timeline[-1]["승인"][0]["결정"] == "거절"


def test_only_local_requests():
    """다른 웹사이트(Origin)에서 온 승인은 거절."""
    import http.client
    import threading
    srv = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        def post(headers):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("POST", "/api/decide", body=b'{"\\uc2b9\\uc778": true}', headers=headers)
            return c.getresponse().status
        assert post({"Origin": "https://evil.example"}) == 403
        assert post({"Host": f"evil.example:{port}"}) == 403
        assert post({"Origin": f"http://localhost:{port}"}) != 403   # 이 화면에서 온 것은 통과 (승인 대기 없어 400)
    finally:
        srv.shutdown()


def test_big_piece_and_duplicate_line():
    """원판보다 큰 조각은 멈추지 않고 확인할 줄로, 같은 줄 하나를 지운 수정본은 변경으로 보인다."""
    from agent import shop
    s = app.Session("한주", "절약형", "대본")
    s.upload("큰조각.csv", "수량,폭,높이,두께,주문\n1,3500,2200,5,BIG-1\n2,1000,800,5,BIG-1\n".encode())
    while s.busy:
        if s.pending:
            s.answer_pending(True)
        time.sleep(0.02)
    assert s.error is None, s.error
    sheet = (s.out / "작업표_BIG-1.md").read_text("utf-8")
    assert "3500x2200 5T 1장 — 재고 원판 3353x2134보다 큼" in sheet
    R = shop.Row
    one = R(1, 438, 2137, 5, note="101동")
    assert shop.diff([one, one], [one]) == [{"변경": "수량", "이전": 2, "지금": 1, "줄": shop.asdict(one)}]


TESTS = [test_week_screen_matches_cli, test_morning_screen_matches_cli, test_upload_order, test_restart_stops_old_run,
         test_only_local_requests, test_big_piece_and_duplicate_line]
