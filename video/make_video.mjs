// 3분 시연 영상을 반장 화면에서 자동으로 찍어 만든다 (Playwright + ffmpeg).
//   node video/make_video.mjs --model haiku          # 개발 확인용
//   node video/make_video.mjs --model sonnet         # 제출용 (최종 비교 때)
//   node video/make_video.mjs --model 대본            # 키 없이 흐름만 확인
// 옵션: --out <mp4>  --trace <LangSmith 공개 링크 | auto>  --tests <시험 수>
//   --trace auto (진짜 모델일 때 기본): 이번 촬영의 W7 실행(승인 전·후)을 LangSmith 에서 공개하고 그 화면을 넣는다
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
const OUT = path.resolve(arg("out", path.join(HERE, "팀작업", "3분_시연_자막본.mp4")));   // 대표 영상 video/3분_시연.mp4 (A 음성·자막)은 덮어쓰지 않음
const TRACE = arg("trace", MODEL === "대본" ? "https://smith.langchain.com/public/2f97f86c-bc67-42fb-aeee-4b0f8d296170/r" : "auto");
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
// 아래 자막 띠(앱 화면과 겹치지 않게 따로) — 왼쪽 위에 장면 이름표, 가운데 자막
const BAND = 92;
const CAPTION_CSS = `
  html{zoom:1.1}
  #band{position:fixed;left:0;right:0;bottom:0;height:${BAND / 1.1}px;z-index:99999;background:#0f172a;border-top:1px solid #1e293b;
        display:flex;flex-direction:column;justify-content:center;align-items:center;pointer-events:none;font-family:Pretendard,sans-serif}
  #band b{position:absolute;left:16px;top:7px;font-size:12px;font-weight:700;color:#86efac;letter-spacing:.02em}
  #band span{color:#f8fafc;font-size:17px;font-weight:500;line-height:1.45;text-align:center;max-width:88%;word-break:keep-all;margin-top:8px}
  #viewer{margin:12px auto auto !important;max-height:${Math.floor((H - BAND - 24) / 1.1)}px !important}   /* zoom 1.1 이라 px 로 */   /* 문서 창이 자막 띠를 덮지 않게 */
  #viewer::backdrop{background:rgba(15,23,42,.35)}
  body{padding-bottom:220px}   /* 아래 버튼·글을 자막 띠 위로 올려 보일 수 있게 */
  #virt{position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:99999;background:#fef3c7;color:#92400e;font:700 13px Pretendard,sans-serif;
        padding:4px 10px;border-radius:6px}
`;
async function caption(page, scene, text) {
  await page.evaluate(([scene, text]) => {
    let c = document.getElementById("band");
    if (!c) { c = document.createElement("div"); c.id = "band"; c.innerHTML = "<b></b><span></span>"; document.body.append(c); }
    c.querySelector("b").textContent = scene; c.querySelector("span").textContent = text;
  }, [scene, text]);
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
async function screen(name, tab, scene, steps, { virtual = false, keepNotice = false } = {}) {
  await record(name, async (page) => {
    await page.goto(`${BASE}/#${tab}`);
    await page.waitForFunction(() => document.getElementById("now")?.textContent !== "-");
    await page.addStyleTag({ content: CAPTION_CSS });
    // 지난 장면에서 본 알림은 '확인' (화면의 '본 알림'은 브라우저마다 따로 기억하므로)
    if (!keepNotice) await page.evaluate(() => document.querySelectorAll("#notice [data-seen]").forEach((b) => b.click()));
    await page.evaluate(() => document.getElementById("toast")?.setAttribute("hidden", ""));
    if (virtual) await page.evaluate(() => { const v = document.createElement("div"); v.id = "virt"; v.textContent = "가상 데이터"; document.body.append(v); });
    await caption(page, scene, steps[0]?.cap ?? "");
  }, async (page) => {
    for (const s of steps) {
      if (s.cap) await caption(page, s.scene ?? scene, s.cap);
      if (s.click) await page.click(s.click);
      if (s.next) await api("/api/next", {});          // 다른 탭에서 다음 일 진행
      if (s.select) { await page.selectOption(...s.select); await sleep(300); await page.evaluate(() => document.getElementById("toast")?.setAttribute("hidden", "")); }
      if (s.view) await page.click(`button[data-view][data-name^="${s.view}"]`);
      if (s.show) { await page.evaluate((q) => document.querySelector(q)?.scrollIntoView({ behavior: "smooth", block: "center" }), s.show); await sleep(500); }
      if (s.top) { await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" })); await sleep(600); }   // 누른 뒤 맨 위로 — 다음 장면과 이어지게
      if (s.docScroll) await page.evaluate((y) => document.getElementById("viewer").scrollBy({ top: y, behavior: "smooth" }), s.docScroll);
      if (s.close) await page.evaluate(() => document.getElementById("viewer").close());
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

async function shot(url) {
  const p = await browser.newPage({ viewport: { width: 1400, height: 760 } });
  await p.goto(url, { waitUntil: "networkidle", timeout: 60000 });
  await sleep(3000);
  const img = (await p.screenshot()).toString("base64");
  await p.close();
  return img;
}

// ---------- 줄거리 ----------
const S1 = "SCENE 1 · 사용자와 문제", S2 = "SCENE 2 · 평소 — 새 주문이 들어오면", S3 = "SCENE 3 · 같은 주문은 조용히",
      S4 = "SCENE 4 · 주문 제안 → 반장이 보류", S5 = "SCENE 5 · 더 급해지면 다시 묻기 → 승인", S6 = "SCENE 6 · 승인 뒤 결과",
      S7 = "SCENE 7 · 사람에 맞춰 다르게", S8 = "SCENE 8 · 모든 판단을 기록";
async function main() {
  fs.rmSync(WORK, { recursive: true, force: true });
  fs.mkdirSync(path.join(WORK, "raw"), { recursive: true });
  const py = process.platform === "win32" ? "python" : "python3";
  const app = spawn(py, ["app.py", "--port", String(PORT), "--no-browser", "--model", MODEL], { cwd: PROTO, stdio: ["ignore", "inherit", "inherit"] });
  const began = new Date().toISOString();
  let shared = [];
  try {
    for (let i = 0; ; i++) { try { await api("/api/options"); break; } catch { if (i > 60) throw new Error("앱이 안 뜸"); await sleep(500); } }
    browser = await chromium.launch();
    const st = await api("/api/start", { "시연": "한주", "성향": "절약형", "모델": MODEL });
    console.log(`모델: ${st["모델"] ?? MODEL}`);

    // 1. 사용자와 문제
    await card("사용자와_문제", 8, `
      <div class="tag">${S1}</div>
      <h1>떨어지기 전에</h1>
      <p>유리 공장은 큰 유리판(원판)을 잘라 주문받은 유리를 만듭니다. 원판이 떨어지면 작업이 멈춥니다.<br>반장이 매일 하던 '원판이 언제 떨어지나' 계산을 비서가 대신하고, 주문은 반장이 승인할 때만 나갑니다.</p>
      <p class="s">하루 사용량만 실제 작업 기록에서 — 5T 3353×2134 원판 하루 6.11장 (기계 전체 약 18장) · 재고·주문·공급처는 가상</p>`);

    // 2. 정상 작동 — 월 아침, 새 주문 → 작업표
    await api("/api/next", {}); await idle("W1");
    await screen("월_아침", "오늘", S2, [
      { cap: "월요일 아침 9시, 비서가 원판이 며칠 버틸지 계산합니다. 5.9일 남아 넉넉하니 반장에게 알리지 않습니다.", wait: 7 },
      { click: 'a[data-tab="재고"]', cap: "재고 화면 — 하루에 쓰는 장수와 남은 장수로 며칠 뒤 떨어지는지 계산하고, 공급처마다 언제까지 주문해야 하는지 막대로 보여 줍니다.", wait: 7 },
    ]);
    await screen("새_주문", "오늘", S2, [
      { cap: "10:00 거래처 주문서가 들어옵니다. 들어오는 순간 비서가 재고를 다시 계산합니다.", wait: 2 },
      { click: "#next", wait: 1 },
    ]);
    await idle("W2");
    await screen("새_주문_결과", "오늘", S2, [
      { cap: "확인 끝 — 작업표를 만들었고, 원판이 충분해서 따로 주문할 필요는 없습니다.", wait: 4.5 },
    ], { keepNotice: true });
    await screen("작업표", "주문서", S2, [
      { cap: "주문마다 현장에서 보는 작업표와, 재단 프로그램에 바로 불러올 주문 파일을 함께 만듭니다.", wait: 1.5 },
      { view: "작업표", wait: 4.5 },
      { docScroll: 400, wait: 2.5 },
    ]);

    // 3. 같은 주문 다시 저장 → 침묵
    await screen("중복", "기록", S3, [
      { cap: "10:20 같은 주문서가 한 번 더 저장됐습니다.", wait: 2 },
      { next: true, wait: 0.3 },
      { cap: "내용이 똑같은 주문이라 기록만 남기고 넘어갑니다. 반장도 AI도 부르지 않습니다.", wait: 4.5 },
    ]);
    await idle("W3");

    // 4. 화 아침 — 곧 주문 → 승인 요청 → 거절 → 수정 주문에도 다시 안 물음
    await api("/api/next", {}); await idle("W4");
    await api("/api/next", {}); await pending("W5");
    await screen("거절", "오늘", S4, [
      { cap: "화요일 아침, 4.9일 남아 '곧 주문' 단계입니다. 비서가 가장 싼 일반 납품처에 25장 주문하자고 제안하고 반장의 답을 기다립니다.", wait: 9 },
      { show: ".ask-buttons", wait: 2 },
      { cap: "반장이 보류를 누릅니다. 반장이 승인하기 전에는 어떤 주문도 나가지 않습니다.", wait: 1.5 },
      { click: 'button[data-decide="0"]', wait: 0.2 },
      { top: true, wait: 0.6 },
    ]);
    await idle("W5 거절 후");
    await screen("거절_결과", "오늘", S4, [
      { cap: "주문은 보내지 않고, 반장이 보류했다는 것만 기록합니다.", wait: 4 },
    ], { keepNotice: true });
    await api("/api/next", {}); await idle("W6");
    await screen("거절_후_침묵", "기록", S4, [
      { cap: "10:00 거래처가 수량을 고쳤습니다(7→9장). 작업표는 새로 만들지만, 방금 보류한 때와 상황이 같아 주문은 다시 묻지 않습니다.", wait: 7 },
    ], { keepNotice: true });

    // 5. 큰 주문 — 더 나빠져 다시 알림 → 승인
    await api("/api/next", {}); await pending("W7");
    await screen("다시_알림", "오늘", S5, [
      { cap: "14:00 큰 주문(20장)이 새로 들어와 1.6일 뒤면 원판이 떨어집니다. 상황이 더 급해졌으니 이번엔 다시 묻습니다.", wait: 7 },
      { cap: "싼 일반 납품처는 주문 마감이 이미 지나서, 하루 만에 오는 긴급 납품처에 33장 · 1,716,000원을 제안합니다.", wait: 5.5 },
      { show: ".ask-buttons", wait: 2 },
      { cap: "반장이 승인합니다.", wait: 0.8 },
      { click: 'button[data-decide="1"]', wait: 0.2 },
      { top: true, wait: 0.6 },
    ]);
    await idle("W7 승인 후");
    await screen("승인_결과", "오늘", S5, [
      { cap: "승인됐으니 긴급 납품처에 보낼 발주 요청서를 만듭니다.", wait: 4 },
    ], { keepNotice: true });

    // 6. 결과 — 발주 요청서, 작업표 맨 아래 한 줄, 입고 후 해결
    await screen("요청서", "발주", S6, [
      { cap: "발주 요청서 — 공급처·수량·금액·도착일이 들어 있어 그대로 보내면 됩니다. 반장이 승인한 주문만 이 문서가 됩니다.", wait: 1.5 },
      { view: "발주요청", wait: 4 },
      { docScroll: 300, wait: 2.5 },
    ]);
    await screen("작업표_한줄", "주문서", S6, [
      { cap: "원판이 모자랐던 그 주문의 작업표 맨 아래에도, 주문을 어떻게 처리했는지 한 줄이 붙습니다.", wait: 1 },
      { view: "작업표_NR-7", wait: 1 },
      { docScroll: 3000, wait: 3.5 },
    ]);
    await api("/api/next", {}); await idle("W8");
    await api("/api/next", {}); await idle("W9");
    await screen("입고_해결", "오늘", S6, [
      { cap: "다음 날 아침, 주문한 원판 33장이 들어왔습니다. 걸려 있던 건은 저절로 닫히고 비서는 다시 조용해집니다.", wait: 6 },
    ]);

    // 7. 개인화 — 성향 비교, 매장
    await card("성향_비교", 8.5, `
      <div class="tag">${S7} · 같은 한 주, 성향만 바꾸면</div>
      <h1 style="font-size:40px;margin-bottom:12px">반장 성향에 따라 언제, 어디에 주문할지가 달라집니다</h1>
      <table><tr><th></th><th>안정형 — 2일 일찍, 빨리 오는 곳 먼저</th><th>절약형 — 1일 일찍, 싼 곳 먼저</th></tr>
      ${COMPARE.map((r) => `<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</table>
      <p class="s">같은 한 주를 반장 성향만 바꿔 돌린 결과 · 날짜·수량·금액은 코드가 계산하고, AI는 그 숫자로 설명만 씁니다</p>`);
    await screen("매장_바꾸기", "소개", `${S7} · 매장 (가상)`, [
      { cap: "같은 비서를 동네 아이스크림 가게에도 써 봅니다 (가상 데이터).", wait: 2.5 },
      { select: ["#scenario", "매장"], wait: 2.5 },
      { cap: "사용자 정보만 바꾸면 부르는 말(점장)·품목·단위(통·줄)가 바뀌고, 화면 글자도 따라 바뀝니다.", wait: 3 },
    ], { virtual: true });
    await idle("매장 시작");
    for (let i = 0; i < 2; i++) { await api("/api/next", {}); await idle(`매장 ${i}`); }
    await api("/api/next", {}); await pending("매장 S2");
    await screen("매장_승인", "오늘", `${S7} · 매장 (가상)`, [
      { cap: "토요일 아침, 바닐라 아이스크림 4.5L 통이 곧 떨어집니다. 본사 정기 배송으로 15통 주문할지 점장에게 묻습니다.", wait: 7 },
      { show: ".ask-buttons", wait: 2 },
      { cap: "언제 알리고 언제 묻는지는 유리 공장과 같습니다. 데이터와 말투만 바뀝니다.", wait: 4 },
    ], { virtual: true });

    // 8. 추적 — 이번 촬영의 W7 실행을 공개해 그 화면을 넣음
    let url = TRACE;
    if (TRACE === "auto") {
      shared = JSON.parse(execFileSync(py, [path.join(HERE, "share_trace.py"), "한 주 W7 주문", began]).toString());
      url = shared[0];
      console.log("LangSmith 공개:", shared.join("  "));
    }
    let traceImg = "";
    try { traceImg = await shot(url); } catch (e) { console.log("LangSmith 화면을 못 가져옴 — 카드는 글만:", e.message); }
    await card("추적", 10, `
      <div class="tag">${S8}</div>
      <h1 style="font-size:40px;margin-bottom:14px">모든 판단과 행동을 기록합니다</h1>
      <p style="font-size:20px">무엇이 들어왔고, 비서가 어떻게 판단했고, 어떤 도구를 썼고, 반장이 무엇을 골랐는지 모두 남깁니다 (LangSmith + 기록 파일)</p>
      ${traceImg ? `<img style="margin-top:16px;max-height:400px;object-fit:cover;object-position:top" src="data:image/png;base64,${traceImg}">` : ""}`);

    // 마무리
    await card("마무리", 6, `
      <div class="tag">2026 LangChain Personal Agent Hackathon</div>
      <h1>떨어지기 전에</h1>
      <p>Deep Agents(create_deep_agent)로 만듦 · 주문은 반장 승인(interrupt_on) 뒤에만 · 계산은 코드, 설명은 AI</p>
      <p>자동 시험 ${TESTS}개 통과 · Windows에서 재현 확인 · <span style="color:#86efac">python app.py</span></p>`);

    await browser.close();
  } finally {
    app.kill();
  }
  const list = path.join(WORK, "list.txt");
  fs.writeFileSync(list, segs.map((s) => `file '${s.replace(/'/g, "'\\''")}'`).join("\n"));
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", list, "-c", "copy", "-movflags", "+faststart", OUT]);
  const total = Number(execFileSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", OUT]).toString());
  if (shared.length) fs.writeFileSync(path.join(HERE, "trace_links.txt"), `${MODEL} W7 (승인 전·후)\n${shared.join("\n")}\n`);
  console.log(`완성: ${path.relative(ROOT, OUT)}  ${Math.floor(total / 60)}분 ${Math.round(total % 60)}초`);
}
main().catch((e) => { console.error(e); process.exit(1); });
