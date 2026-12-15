// 3분 시연 영상을 반장 화면에서 자동으로 찍어 만든다 (Playwright + ffmpeg).
//   node video/make_video.mjs --model haiku          # 개발 확인용
//   node video/make_video.mjs --model sonnet         # 제출용 (최종 비교 때)
//   node video/make_video.mjs --model 대본            # 키 없이 흐름만 확인
// 옵션: --out <mp4>  --trace <LangSmith 공개 링크>  --tests <시험 수>
// 화면은 prototype/app.py 를 직접 띄워 실제로 진행하며 찍는다. 숫자를 영상에 따로 적지 않는다(카드 2장 제외 — 아래 COMPARE).
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("playwright");   // npm i playwright (전역 설치도 됨)
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const PROTO = path.join(ROOT, "prototype");
const arg = (k, d) => { const i = process.argv.indexOf(`--${k}`); return i > 0 ? process.argv[i + 1] : d; };
const MODEL = arg("model", "대본");
const OUT = path.resolve(arg("out", path.join(HERE, "3분_시연.mp4")));
const TRACE = arg("trace", "https://smith.langchain.com/public/2f97f86c-bc67-42fb-aeee-4b0f8d296170/r");
const TESTS = arg("tests", "47");
const PORT = 8765, BASE = `http://127.0.0.1:${PORT}`;
const W = 1280, H = 720;
const WORK = path.join(HERE, "_work");

// 성향 비교 카드 — `python run.py --scenario 한주 --compare` 결과 (코드가 계산, 모델과 무관)
const COMPARE = [
  ["월 아침 점검", "곧 주문 → 긴급 납품처 13장 · 676,000원", "충분 → 알리지 않음"],
  ["화 아침 점검", "충분 (월요일에 이미 주문)", "곧 주문 → 일반 납품처 25장 발주안 → 거절"],
  ["화 큰 주문(20장)", "지금 주문 → 긴급 26장 · 1,352,000원", "지금 주문 → 긴급 33장 · 1,716,000원"],
];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const font = (w) => fs.readFileSync(path.join(PROTO, "web", "fonts", `Pretendard-${w}.subset.woff2`)).toString("base64");
const FONTS = ["Regular", "Medium", "Bold"].map((w, i) =>
  `@font-face{font-family:P;font-weight:${[400, 500, 700][i]};src:url(data:font/woff2;base64,${font(w)}) format("woff2")}`).join("");

// ---------- 앱 서버와 API ----------
async function api(p, body) {
  const r = await fetch(BASE + p, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", Origin: BASE }, body: JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok) throw new Error(`${p}: ${JSON.stringify(j)}`);
  return j;
}
async function until(cond, what, ms = 240000) {
  const t = Date.now();
  for (;;) {
    const s = await api("/api/state");
    if (s["오류"]) throw new Error(`앱 오류: ${s["오류"]}`);
    if (cond(s)) return s;
    if (Date.now() - t > ms) throw new Error(`기다림 초과: ${what}`);
    await sleep(400);
  }
}
const idle = (w) => until((s) => !s["처리중"] && !s["승인_대기"], w);
const pending = (w) => until((s) => s["승인_대기"], w);

// ---------- 녹화 ----------
let browser, n = 0;
const segs = [];
const CAPTION_CSS = `
  html{zoom:1.1}
  #cap{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);max-width:88%;width:max-content;z-index:99999;
       background:rgba(0,0,0,.6);color:#fff;font:500 18px/1.5 Pretendard,sans-serif;padding:6px 16px;border-radius:6px;
       text-align:center;text-shadow:0 1px 2px rgba(0,0,0,.7);word-break:keep-all;pointer-events:none}
  body{padding-bottom:160px}   /* 아래 버튼을 자막 위로 올려 보일 수 있게 */
  #virt{position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:99999;background:#fef3c7;color:#92400e;font:700 13px Pretendard,sans-serif;
        padding:4px 10px;border-radius:6px}
`;
async function caption(page, tag, text) {
  await page.evaluate(([tag, text]) => {
    let c = document.getElementById("cap");
    if (!c) { c = document.createElement("div"); c.id = "cap"; document.body.append(c); }
    c.textContent = text;   // 자막만 (장면 이름 tag 는 영상에 안 씀 — 코드에서 장면 구분용)
  }, [tag, text]);
}

async function record(name, open, act) {
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: path.join(WORK, "raw"), size: { width: W, height: H } } });
  const page = await ctx.newPage();
  const t0 = Date.now();
  await open(page);
  await sleep(700);                      // 첫 그림이 다 그려질 때까지 (잘라 냄)
  const start = (Date.now() - t0) / 1000;
  await act(page);
  const dur = (Date.now() - t0) / 1000 - start;
  const raw = await page.video().path();
  await ctx.close();
  const out = path.join(WORK, `${String(++n).padStart(2, "0")}_${name}.mp4`);
  execFileSync("ffmpeg", ["-v", "error", "-y", "-ss", start.toFixed(2), "-i", raw, "-t", dur.toFixed(2),
    "-vf", `fps=30,scale=${W}:${H},format=yuv420p`, "-c:v", "libx264", "-crf", "20", "-an", out]);
  segs.push(out);
  console.log(`  ${name}  ${dur.toFixed(1)}초`);
}

// 앱 화면 한 장면: tab 을 열고, 자막을 달고, steps 를 차례로 (자막 바꾸기·클릭·기다리기)
async function screen(name, tab, steps, { virtual = false, keepNotice = false } = {}) {
  await record(name, async (page) => {
    await page.goto(`${BASE}/#${tab}`);
    await page.waitForFunction(() => document.getElementById("now")?.textContent !== "-");
    await page.addStyleTag({ content: CAPTION_CSS });
    // 지난 장면에서 본 알림은 '확인' (화면의 '본 알림'은 브라우저마다 따로 기억하므로)
    if (!keepNotice) await page.evaluate(() => document.querySelectorAll("#notice [data-seen]").forEach((b) => b.click()));
    if (virtual) await page.evaluate(() => { const v = document.createElement("div"); v.id = "virt"; v.textContent = "가상 데이터"; document.body.append(v); });
    if (steps[0]?.cap) await caption(page, ...steps[0].cap);
  }, async (page) => {
    for (const s of steps) {
      if (s.cap) await caption(page, ...s.cap);
      if (s.click) await page.click(s.click);
      if (s.next) await api("/api/next", {});          // 다른 탭에서 다음 일 진행
      if (s.select) await page.selectOption(...s.select);
      if (s.view) await page.click(`button[data-view][data-name^="${s.view}"]`);
      if (s.show) { await page.evaluate((q) => document.querySelector(q)?.scrollIntoView({ behavior: "smooth", block: "center" }), s.show); await sleep(500); }
      if (s.docScroll) await page.evaluate((y) => document.getElementById("viewer").scrollBy({ top: y, behavior: "smooth" }), s.docScroll);
      if (s.close) await page.evaluate(() => document.getElementById("viewer").close());
      if (s.scroll) await page.evaluate((y) => window.scrollTo({ top: y, behavior: "smooth" }), s.scroll);
      if (s.wait) await sleep(s.wait * 1000);
    }
  });
}

// 글자 카드 한 장면
async function card(name, secs, html) {
  await record(name, async (page) => {
    await page.setContent(`<!doctype html><meta charset="utf-8"><style>${FONTS}
      body{margin:0;width:${W}px;height:${H}px;background:#0f172a;color:#f8fafc;font-family:P,sans-serif;word-break:keep-all;
           display:flex;flex-direction:column;justify-content:center;padding:0 96px;box-sizing:border-box}
      .tag{color:#86efac;font-weight:700;font-size:18px;margin:0 0 16px}
      h1{font-size:52px;font-weight:700;margin:0 0 28px;line-height:1.25}
      p{font-size:24px;line-height:1.6;margin:0 0 10px;color:#e2e8f0}
      .s{font-size:17px;color:#94a3b8;margin-top:28px}
      table{border-collapse:collapse;font-size:20px;width:100%;margin-top:8px}
      th,td{text-align:left;padding:14px 16px;border-bottom:1px solid rgba(255,255,255,.12);vertical-align:top}
      th{color:#94a3b8;font-weight:500;font-size:16px} td:first-child{color:#cbd5e1;white-space:nowrap}
      img{width:100%;border-radius:8px;border:1px solid rgba(255,255,255,.15)}
      </style><body>${html}</body>`);
  }, () => sleep(secs * 1000));
}

// ---------- 줄거리 ----------
async function main() {
  fs.rmSync(WORK, { recursive: true, force: true });
  fs.mkdirSync(path.join(WORK, "raw"), { recursive: true });
  const py = process.platform === "win32" ? "python" : "python3";
  const app = spawn(py, ["app.py", "--port", String(PORT), "--no-browser", "--model", MODEL], { cwd: PROTO, stdio: ["ignore", "inherit", "inherit"] });
  try {
    for (let i = 0; ; i++) { try { await api("/api/options"); break; } catch { if (i > 60) throw new Error("앱이 안 뜸"); await sleep(500); } }
    browser = await chromium.launch();

    // LangSmith 공개 실행 화면 (카드에 넣을 그림)
    let traceImg = "";
    try {
      const p = await browser.newPage({ viewport: { width: 1400, height: 760 } });
      await p.goto(TRACE, { waitUntil: "networkidle", timeout: 60000 });
      await sleep(3000);
      traceImg = (await p.screenshot()).toString("base64");
      await p.close();
    } catch (e) { console.log("LangSmith 화면을 못 가져옴 — 카드는 글만:", e.message); }

    const st = await api("/api/start", { "시연": "한주", "성향": "절약형", "모델": MODEL });
    console.log(`모델: ${st["모델"] ?? MODEL}`);

    // 1. 사용자와 문제
    await card("사용자와_문제", 8, `
      <div class="tag">사용자와 문제</div>
      <h1>떨어지기 전에</h1>
      <p>원판이 떨어지면 재단이 멈춥니다. 유리 공장 반장이 매일 하던 재고 계산을 비서가 대신하고,<br>발주는 반장이 승인할 때만 나갑니다.</p>
      <p class="s">하루 사용량은 실제 작업 기록(5T 3353×2134, 가동일 하루 6.11장) · 재고·주문·공급처는 가상</p>`);

    // 2. 월 아침 — 충분하면 조용히
    await api("/api/next", {}); await idle("W1");
    await screen("월_아침", "오늘", [
      { cap: ["정상 작동", "월요일 아침 9시 — 비서가 재고 전망을 계산했습니다. 5.9일 남아 충분하니 반장을 부르지 않습니다."], wait: 6 },
      { click: 'a[data-tab="재고"]', cap: ["정상 작동", "하루 사용량과 남은 장수로 소진일을 계산하고, 공급처별 주문 마감을 막대에 표시합니다."], wait: 7 },
    ]);

    // 3. 새 주문 → 작업표
    await screen("새_주문", "오늘", [
      { cap: ["정상 작동", "10:00 새 주문 파일이 들어옵니다 (주문서 변환기가 만든 csv)."], wait: 2 },
      { click: "#next", wait: 1 },
    ]);
    await idle("W2");
    await screen("새_주문_결과", "오늘", [
      { cap: ["정상 작동", "확인 끝 — 작업표를 만들었고, 원판은 충분해서 발주는 필요 없습니다."], wait: 5 },
    ], { keepNotice: true });
    await screen("작업표", "주문서", [
      { cap: ["정상 작동", "비서가 주문을 읽고 현장 작업표와 Cutting Pro 가져오기 파일을 만들었습니다."], wait: 2 },
      { view: "작업표", cap: ["정상 작동", "작업표 — 재단 순서, 필요한 원판, 지금 재고로 충분한지. 출력해서 바로 씁니다."], wait: 6 },
      { docScroll: 400, wait: 4.5 },
    ]);

    // 4. 같은 주문 다시 저장 → 침묵
    await screen("중복", "기록", [
      { cap: ["침묵", "10:20 같은 주문 파일을 다시 저장했습니다."], wait: 2 },
      { next: true, wait: 0.3 },
      { cap: ["침묵", "내용이 같으니 중복 — 기록만 남기고 반장을 부르지 않습니다."], wait: 5 },
    ]);
    await idle("W3");

    // 5. 화 아침 — 곧 주문 → 승인 요청 → 거절
    await api("/api/next", {}); await idle("W4");
    await api("/api/next", {}); await pending("W5");
    await screen("거절", "오늘", [
      { cap: ["승인 요청", "화요일 아침 — 4.9일 남아 '곧 주문'. 싼 일반 납품처 25장 발주안을 올리고 반장의 답을 기다립니다."], wait: 8 },
      { show: ".ask-buttons", wait: 2 },
      { cap: ["거절", "반장이 거절하면 아무것도 보내지 않고 보류로 기록합니다."], wait: 1.5 },
      { click: 'button[data-decide="0"]', wait: 0.8 },
    ]);
    await idle("W5 거절 후");
    await screen("거절_결과", "오늘", [
      { cap: ["거절", "거절 반영 — 발주는 보내지 않고 보류로 기록했습니다. 같은 단계에서는 다시 묻지 않습니다."], wait: 5 },
    ], { keepNotice: true });

    // 6. 수정 주문 — 같은 단계라 다시 묻지 않음
    await api("/api/next", {}); await idle("W6");
    await screen("거절_후_침묵", "기록", [
      { cap: ["침묵", "10:00 수정 주문(7→9장) — 작업표는 새로 만들지만, 거절한 단계 그대로라 발주는 다시 묻지 않습니다."], wait: 8 },
    ], { keepNotice: true });

    // 7. 큰 주문 — 더 나빠져 다시 알림 → 승인
    await api("/api/next", {}); await pending("W7");
    await screen("다시_알림", "오늘", [
      { cap: ["다시 알림", "14:00 큰 새 주문(20장) — 1.6일 남아 '지금 주문'. 더 나빠졌을 때만 다시 묻습니다."], wait: 7 },
      { cap: ["다시 알림", "일반 납품처는 주문 마감이 지나, 하루 만에 오는 긴급 납품처 33장 · 1,716,000원을 제안합니다."], wait: 5 },
      { show: ".ask-buttons", wait: 2 },
      { cap: ["승인", "반장이 승인합니다."], wait: 0.8 },
      { click: 'button[data-decide="1"]', wait: 0.8 },
    ]);
    await idle("W7 승인 후");
    await screen("승인_결과", "오늘", [
      { cap: ["승인", "승인 반영 — 긴급 납품처로 발주 요청서를 보냈고, 작업표에도 처리 한 줄을 적었습니다."], wait: 5 },
    ], { keepNotice: true });

    // 8. 결과 — 발주 요청서
    await screen("결과", "발주", [
      { cap: ["결과", "승인한 발주만 요청서가 됩니다 — 공급처·수량·금액·도착일. 그대로 공급처에 보냅니다."], wait: 2 },
      { view: "발주요청", wait: 7 },
      { docScroll: 300, wait: 3.5 },
      { close: true, cap: ["결과", "승인·거절 이력도 남고, 작업표 맨 아래에 발주 처리 한 줄이 붙습니다."], wait: 3 },
    ]);

    // 9. 개인화 — 성향 비교
    await card("성향_비교", 13, `
      <div class="tag">개인화 · 같은 한 주, 성향만 바꾸면</div>
      <h1 style="font-size:40px;margin-bottom:12px">반장 성향에 따라 언제, 어디에 주문할지가 달라집니다</h1>
      <table><tr><th></th><th>안정형 — 여유 2일, 빠른 곳 우선</th><th>절약형 — 여유 1일, 싼 곳 우선</th></tr>
      ${COMPARE.map((r) => `<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</table>
      <p class="s">숫자(소진일·마감·수량·금액)는 코드가 계산하고, AI는 도구 결과의 숫자만 씁니다 · python run.py --scenario 한주 --compare</p>`);

    // 10. 매장 — 같은 비서, 다른 사용자 (가상)
    await screen("매장_바꾸기", "소개", [
      { cap: ["개인화 · 매장", "같은 비서를 동네 아이스크림 가게 점장에게 써 봅니다 (서브 시연, 가상 데이터)."], wait: 3 },
      { select: ["#scenario", "매장"], wait: 2.5 },
      { cap: ["개인화 · 매장", "호칭·품목·단위·목표가 사용자 정보에서 오고, 화면 글자도 '점장'으로 바뀝니다."], wait: 3 },
    ], { virtual: true });
    await idle("매장 시작");
    for (let i = 0; i < 2; i++) { await api("/api/next", {}); await idle(`매장 ${i}`); }
    await api("/api/next", {}); await pending("매장 S2");
    await screen("매장_승인", "오늘", [
      { cap: ["개인화 · 매장", "토요일 아침 — 바닐라 4.5L 통이 '곧 주문'. 본사 정기 배송 15통 발주안을 점장에게 묻습니다."], wait: 7 },
      { show: ".ask-buttons", wait: 2 },
      { cap: ["개인화 · 매장", "판단 규칙과 승인 흐름은 유리 공장과 같습니다. 데이터와 말만 바뀝니다."], wait: 5 },
    ], { virtual: true });

    // 11. 추적
    await card("추적", 10, `
      <div class="tag">통제·추적</div>
      <h1 style="font-size:40px;margin-bottom:14px">모든 판단과 행동을 기록합니다</h1>
      <p style="font-size:20px">이벤트마다 입력 → 관문 판정 → 도구 호출 → 승인 결정 → 발주·보류 → 최종 말 (jsonl + LangSmith)</p>
      ${traceImg ? `<img style="margin-top:16px;max-height:400px;object-fit:cover;object-position:top" src="data:image/png;base64,${traceImg}">` : ""}`);

    // 12. 마무리
    await card("마무리", 6, `
      <div class="tag">2026 LangChain Personal Agent Hackathon</div>
      <h1>떨어지기 전에</h1>
      <p>Deep Agents(create_deep_agent) · 발주는 interrupt_on 승인 뒤에만 · 계산은 코드, 말은 AI</p>
      <p>자동 시험 ${TESTS}개 통과 · Windows에서 재현 확인 · <span style="color:#86efac">python app.py</span></p>`);

    await browser.close();
  } finally {
    app.kill();
  }
  const list = path.join(WORK, "list.txt");
  fs.writeFileSync(list, segs.map((s) => `file '${s.replace(/'/g, "'\\''")}'`).join("\n"));
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", list, "-c", "copy", "-movflags", "+faststart", OUT]);
  const total = Number(execFileSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", OUT]).toString());
  console.log(`완성: ${path.relative(ROOT, OUT)}  ${Math.floor(total / 60)}분 ${Math.round(total % 60)}초`);
}
main().catch((e) => { console.error(e); process.exit(1); });
