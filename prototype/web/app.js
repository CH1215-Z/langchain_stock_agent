// 반장 화면: /api/state 를 주기적으로 읽어 그린다. 계산·판단은 모두 서버(agent/)가 하고, 여기서는 보여 주고 승인만 보낸다.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const won = (n) => (n == null ? "" : Number(n).toLocaleString("ko-KR") + "원");
// 화면에서는 쉬운 말로 (기록 jsonl 은 그대로): 신호등 글자는 색 점으로 보여 주므로 빼고, 문장마다 줄을 바꿈
// 신호등 이모지는 화면의 색 점이 대신하므로 뺀다 — "충분(🟢)" 처럼 괄호에 든 것은 괄호째
const plain = (t) => String(t ?? "").replace(/\s?\([\u{1F7E2}\u{1F7E1}\u{1F534}\u26AB]\uFE0F?\)/gu, "")
  .replace(/[\u{1F7E2}\u{1F7E1}\u{1F534}\u26AB]\uFE0F?\s?/gu, "")
  .replace(/침묵/g, "알림 없음").replace(/주문 신규/g, "새 주문").replace(/주문 정정/g, "수정 주문")
  .replace(/(니다|습니다|했음|없음|바꿈)\.\s+/g, "$1.\n").replace(/\)\.\s+/g, ").\n");
const sheets = (n) => (Number.isInteger(+n) ? String(n) : (Math.round(n * 10) / 10).toFixed(1));
const DO = { "곧 주문": "싼 곳 발주 마감이 다가옵니다 — 마감 전에 발주하면 됩니다",
             "지금 주문": "싼 곳 발주 마감이 지났습니다 — 빠른 곳으로 지금 발주해야 합니다",
             "바닥": "가장 빠른 곳에 주문해도 떨어지기 전에 못 받습니다 — 작업 계획 조정이 필요합니다" };
const days = (n) => (Math.round(n * 10) / 10).toFixed(1);
const STAGE = { "충분": "충분", "곧 주문": "곧", "지금 주문": "지금", "바닥": "바닥" };
const STAGE_WORD = { "충분": "넉넉함", "곧 주문": "곧 주문", "지금 주문": "지금 주문", "바닥": "이미 늦음" };
let state = null, timer = null, opts = null;
let W = { "호칭": "반장", "품목": "원판" };          // 시연마다 바뀌는 말 (매장 시연 = 점장·재료)
const u = (c) => (c && c["단위"]) || "장";        // 세는 단위 (원판 = 장, 매장 = 통·줄)
const ig = (w) => w + ((w.charCodeAt(w.length - 1) - 0xac00) % 28 ? "이" : "가");   // 받침 따라 이/가

async function api(path, body, raw) {
  const r = await fetch(path, body === undefined ? {} : { method: "POST", body: raw ? body : JSON.stringify(body),
    headers: raw ? {} : { "Content-Type": "application/json" } });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j["오류"]) throw new Error(j["오류"] || `서버 응답 ${r.status}`);
  return j;
}
function toast(msg, err) {
  const t = $("toast");
  t.textContent = msg; t.className = "toast" + (err ? " err" : ""); t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), err ? 6000 : 2500);
}

// ---------- 위 막대 ----------
async function setup() {
  opts = await api("/api/options");
  $("scenario").innerHTML = opts["시연"].map((s) => `<option value="${esc(s["값"])}">${esc(s["이름"])}</option>`).join("");
  $("profiles").innerHTML = '<legend>성향</legend>' + opts["성향"].map((p) =>
    `<label title="${esc(p["설명"])}"><input type="radio" name="성향" value="${esc(p["값"])}"><span>${esc(p["값"])}</span></label>`).join("");
  $("model").innerHTML = opts["모델"].map((m) => {
    const off = m["값"] !== "대본" && !opts["키"];
    return `<option value="${esc(m["값"])}" ${off ? "disabled" : ""}>${esc(m["값"] === "대본" ? "대본 (연습용)" : m["값"] === "haiku" ? "Claude Haiku" : "Claude Sonnet")}${off ? " — 키 없음" : ""}</option>`;
  }).join("");
  $("setup").addEventListener("change", restart);
}
function syncSetup(s) {
  $("scenario").value = s["시연"];
  document.querySelectorAll('#profiles input').forEach((i) => (i.checked = i.value === s["성향"]));
  const m = s["모델"].includes("haiku") ? "haiku" : s["모델"].includes("sonnet") ? "sonnet" : "대본";
  $("model").value = m;
}
async function restart() {
  const f = new FormData($("setup"));
  try {
    seen.clear();
    await api("/api/start", { "시연": f.get("시연"), "성향": f.get("성향"), "모델": f.get("모델") });
    toast("처음부터 다시 시작했습니다.");
  } catch (e) { toast(e.message, true); }
  poll();
}

// ---------- 재고 카드 ----------
function axis(c) {
  const end = c["소진까지_일"];
  const sups = c["공급처"];
  const max = Math.max(7, end * 1.15, ...sups.map((s) => s["마감까지_일"] + 0.5));
  const pos = (d) => `${Math.min(100, Math.max(0, (d / max) * 100))}%`;
  const marks = sups.map((s, i) => {
    const late = s["마감까지_일"] < 0;
    const short = s["이름"].split(" ")[0];
    return `<span class="mark bottom ${late ? "late" : ""} ${s["마감까지_일"] / max < 0.12 ? "start" : ""}" style="left:${pos(Math.max(0, s["마감까지_일"]))};bottom:${-i * 22}px"><i></i>${esc(short)} 마감${late ? " 지남" : ` ${days(s["마감까지_일"])}일`}</span>`;
  }).join("");
  const ticks = sups.map((s) => `<span class="tick ${s["마감까지_일"] < 0 ? "late" : ""}" style="left:${pos(Math.max(0, s["마감까지_일"]))}"></span>`).join("");
  return `<div class="axis" style="margin-bottom:${(sups.length - 1) * 22}px" role="img" aria-label="오늘부터 ${esc(ig(c["원판"]))} 떨어질 때까지 ${days(end)}일, 공급처별 발주 마감 표시">
    <div class="track"><div class="fill" style="width:${pos(end)}"></div></div>${ticks}
    <span class="mark" style="left:0"><i></i></span>
    <span class="mark end" style="left:${pos(end)}">떨어짐 ${days(end)}일<i></i></span>${marks}</div>`;
}
function stockCard(c) {
  const k = STAGE[c["단계"]];
  const incoming = c["입고_예정"].map((p) => `${sheets(p["수량"])}${u(c)} ${p["도착"]}`).join(", ");
  const orders = Object.entries(c["주문별_원판"] || {}).map(([o, n]) => `${o} ${n}장`).join(", ");
  const rows = c["공급처"].map((s) => `<tr><td>${esc(s["이름"])}</td><td class="n">${s["납기_일"]}일</td><td class="n">${won(s["단가"])}</td>
      <td class="n ${s["마감_지남"] ? "late-text" : ""}">${s["마감_지남"] ? "지남 (" + days(s["마감까지_일"]) + "일)" : days(s["마감까지_일"]) + "일 남음"}</td></tr>`).join("");
  return `<article class="card sheet s-${k}">
    <div class="sheet-head"><span class="sheet-name">${esc(c["원판"])}</span>
      <span class="stage ${k}"><span class="dot" aria-hidden="true"></span>${esc(STAGE_WORD[c["단계"]])}</span></div>
    <div class="sheet-body"><div>
    <div class="big"><strong>${days(c["소진까지_일"])}</strong><span>일 뒤 떨어짐</span></div>
    <ul class="facts">
      <li>현재고 <b>${sheets(c["현재고"])}${u(c)}</b></li><li>하루 <b>${days(c["하루_사용"])}${u(c)}</b> 사용</li>
      ${incoming ? `<li>입고 예정 <b>${esc(incoming)}</b></li>` : ""}
      ${c["주문_보정"] ? `<li>진행 중 주문 몫 <b>−${sheets(c["주문_보정"])}장</b></li>` : ""}
    </ul>
    ${c["단계"] !== "충분" ? `<p class="action-line">${esc(DO[c["단계"]] || c["조치"])}</p>` : ""}
    </div><div>
    ${axis(c)}
    <table class="sup"><thead><tr><th>공급처</th><th>납기</th><th>${u(c)}당</th><th>발주 마감</th></tr></thead><tbody>${rows}</tbody></table>
    ${orders ? `<p class="hint">진행 중 주문이 쓸 원판(어림): ${esc(orders)}</p>` : ""}
    </div></div>
  </article>`;
}

// ---------- 지금 할 일 ----------
function askCard(p, s) {
  const card = s["재고"].find((c) => c["원판"] === p["원판"]) || {};
  const urgent = ["지금 주문", "바닥"].includes(card["단계"]);
  const cands = (p["발주안"] && p["발주안"]["후보"]) || [];
  const alts = cands.map((c) => `<tr class="${c["추천"] ? "pick" : ""}"><td>${esc(c["공급처"])}${c["추천"] ? " (추천)" : ""}</td>
      <td class="n">${c["수량"]}${u(p)}</td><td class="n">${esc(c["금액_표시"])}</td><td>${esc(c["도착"])}</td>
      <td>${esc(c["추천"] ? p["발주안"]["추천_이유"] || "" : c["안_고른_이유"] || "")}</td></tr>`).join("");
  return `<div class="card ask ${urgent ? "urgent" : ""}">
    <span class="ask-tag"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 8v5m0 3h.01M10.3 3.9L2.4 17.5A2 2 0 004.1 20.5h15.8a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
      발주 승인 요청 · ${esc(p["이벤트"]["시각"])} ${esc(p["이벤트"]["종류"])}</span>
    <h3>${esc(p["공급처"])}에 ${esc(p["원판"])} ${p["수량"]}${u(p)} 발주할까요?</h3>
    <div class="money">${esc(p["금액_표시"])}</div>
    <dl><dt>도착</dt><dd>${esc(p["도착"])} (납기 ${p["납기_일"]}일)</dd>
      <dt>${u(p)}당</dt><dd>${won(p["단가"])}</dd>
      <dt>왜 지금</dt><dd>${esc(p["왜_지금"] || plain(p["사유"]))}</dd></dl>
    ${alts ? `<table class="alts"><thead><tr><th>공급처</th><th>수량</th><th>금액</th><th>도착</th><th>이유</th></tr></thead><tbody>${alts}</tbody></table>` : ""}
    <div class="ask-buttons">
      <button class="btn primary big-btn" type="button" data-decide="1">승인 — 발주 요청 보내기</button>
      <button class="btn danger big-btn" type="button" data-decide="0">거절 — 보류</button>
    </div>
    <p class="ask-note">승인해야만 공급처로 요청서가 나갑니다. 거절하면 같은 단계에서는 다시 묻지 않고, 더 나빠질 때만 다시 알립니다.</p>
  </div>`;
}
// 오늘 탭: 조용한 상태와 비서의 마지막 알림 (승인 요청·오류는 위 알림 자리에 뜬다)
function todo(s) {
  const last = s["타임라인"].find((e) => e["깨움"]);
  const bad = s["재고"].filter((c) => c["단계"] !== "충분");
  const done = s["진행"] >= s["전체"];
  let head;
  if (s["승인_대기"]) head = `<b>발주 승인을 기다리고 있습니다.</b><p class="hint">바로 위 알림에서 승인 또는 거절을 눌러 주세요.</p>`;
  else if (done) head = `<b>시연이 끝났습니다.</b><p class="hint">'처음부터'로 다시 하거나 '이 비서는' 탭에서 성향을 바꿔 비교해 보세요.</p>`;
  else if (bad.length) head = `<b>지금 따로 할 일은 없습니다.</b><p class="hint">${bad.map((c) => esc(c["원판"]) + " " + esc(STAGE_WORD[c["단계"]])).join(", ")} — 이미 알렸거나 거절한 단계라 더 나빠질 때만 다시 알립니다.</p>`;
  else head = `<b>지금 할 일 없음 — ${esc(ig(W["품목"]))} 넉넉합니다.</b><p class="hint">알릴 일이 생기면 어느 화면에 있든 위에 승인 요청이 뜹니다.</p>`;
  return `<div class="card"><div class="quiet"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2"/><path d="M7.5 12.5l3 3 6-6.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
      <div>${head}</div></div>
    ${last ? `<div class="msg"><div class="msg-label">비서의 마지막 알림 · ${esc(last["시각"])}</div>${esc(plain(last["최종"]))}</div>` : ""}</div>`;
}
// 원판별 한 줄 요약 (자세히는 재고 전망 탭)
function glance(s) {
  return s["재고"].map((c) => { const k = STAGE[c["단계"]];
    return `<a class="card glance-row s-${k}" href="#재고"><span class="stage ${k}"><span class="dot" aria-hidden="true"></span>${esc(STAGE_WORD[c["단계"]])}</span>
      <span class="glance-name">${esc(c["원판"])}</span><span class="glance-days"><b>${days(c["소진까지_일"])}일</b> 뒤 떨어짐</span>
      <span class="glance-stock">현재고 ${sheets(c["현재고"])}${u(c)}</span></a>`; }).join("");
}

// ---------- 알림 (어느 탭에 있든 탭 바로 아래에 뜸) ----------
const seen = new Set();
const keyOf = (e) => `${e["시각"]}|${e["종류"]}|${e["설명"]}`;
function notice(s) {
  const out = [];
  if (s["오류"]) out.push(`<div class="card ask urgent" role="alert"><span class="ask-tag">문제가 생겼습니다</span><p>${esc(s["오류"])}</p></div>`);
  if (s["승인_대기"]) out.push(askCard(s["승인_대기"], s));
  else if (s["처리중"]) out.push(`<div class="card working"><div class="spin" aria-hidden="true"></div><div><b>비서가 확인하는 중…</b>
      <span class="hint">${s["모델"] === "대본" ? "연습용 대본 모델" : "Claude"}가 재고와 주문을 살펴보고 있습니다.</span></div></div>`);
  else {
    // 승인 없이 끝난 새 알림 (승인·거절한 건은 이미 본 것)
    const e = s["타임라인"].find((x) => x["깨움"]);
    if (e && !e["승인"].length && !seen.has(keyOf(e))) out.push(`<div class="card alert-new">
      <div><div class="msg-label">비서의 새 알림 · ${esc(e["시각"])} ${esc(e["종류"])}</div><p>${esc(plain(e["최종"]))}</p></div>
      <button class="btn ghost small" type="button" data-seen="${esc(keyOf(e))}">확인</button></div>`);
  }
  return out.join("");
}

// ---------- 기록 ----------
function entry(e) {
  const kind = e["종류"].split(" ")[0];
  const stage = Object.keys(STAGE).find((k) => (e["판정"] || "").includes(k));
  const dot = stage ? `<span class="dot d-${STAGE[stage]}" aria-hidden="true"></span>` : "";
  const chips = [...e["승인"].map((a) => `<span class="chip ${a["결정"]}">${a["결정"]} · ${esc(a["공급처"])} ${a["수량"]}${u(a)}</span>`),
                 ...e["입고"].map((x) => `<span class="chip 입고">${esc(x)}</span>`)].join("");
  const link = (e["링크"] || [])[0];
  const verdict = e["깨움"]
    ? `<div class="ev-verdict woke">${dot}비서가 확인함${e["판정"] ? " — " + esc(plain(e["판정"])) : ""}</div><p class="ev-body">${esc(plain(e["최종"]))}</p>`
    : `<div class="ev-verdict">${dot}${esc(plain(e["최종"]))}</div>`;
  return `<li class="ev ${e["깨움"] ? "" : "silent"}">
    <div class="ev-head"><span class="ev-time">${esc(e["시각"])}</span><span class="ev-kind ${kind}">${esc(e["종류"])}</span><span class="ev-title">${esc(e["설명"])}</span></div>
    ${verdict}${chips ? `<div class="chips">${chips}</div>` : ""}
    ${link ? `<a href="${esc(link)}" target="_blank" rel="noopener">실행 기록 보기 (LangSmith)</a>` : ""}</li>`;
}

// ---------- 그리기 ----------
function fileItem(f) {
  return `<li><span><span class="file-kind">${esc(f["종류"])}</span>${esc(f["이름"])}<span class="file-use">${esc(f["쓰임"])}</span></span>
      <button class="btn ghost small" type="button" data-view="${esc(f["주소"])}" data-name="${esc(f["이름"])}">보기</button></li>`;
}
const list = (items, empty) => (items.length ? items.join("") : `<li class="empty">${empty}</li>`);
function decisions(s) {
  return s["타임라인"].flatMap((e) => e["승인"].map((a) => {
    const sent = (e["행동"] || []).find((x) => x["행동"] === "발주 요청 보냄" && x["공급처"] === a["공급처"]);
    return `<li><span><span class="chip ${esc(a["결정"])}">${esc(a["결정"])}</span>${esc(a["공급처"])} ${a["수량"]}${u(a)}${sent && sent["금액"] ? " · " + won(sent["금액"]) : ""}
      <span class="file-use">${esc(e["시각"])} ${esc(e["종류"])} — ${esc(e["설명"])}</span></span></li>`;
  }));
}
// 시연 업종에 맞는 말: 호칭·품목 글자, '이 비서는' 소개 (매장 시연은 서버가 소개를 줌)
const INTRO = $("intro").innerHTML;
function words(s) {
  W = { "호칭": "반장", "품목": "원판", ...(s["말"] || {}) };
  document.querySelectorAll("[data-w]").forEach((el) => (el.textContent = W[el.dataset.w]));
  const i = s["소개"];
  const html = i ? `<h2 id="h-about">${esc(i["제목"])}</h2><ul class="saves">${i["줄여주는_일"].map(([b, t]) => `<li><b>${esc(b)}</b> — ${esc(t)}</li>`).join("")}</ul>
      <p class="you">${esc(i["할_일"])}</p>` : INTRO;
  if ($("intro").dataset.for !== s["시연"]) { $("intro").innerHTML = html; $("intro").dataset.for = s["시연"]; }
}
function render(s) {
  state = s;
  words(s);
  syncSetup(s);
  $("now").textContent = s["지금"];
  const ai = s["모델"] === "대본" ? "대본 모델 (연습용)" : s["모델"];
  $("who-top").textContent = `${s["성향"]} · ${ai}`;
  const desc = s["성향_설명"].split("=").slice(1).join("=").trim() || s["성향_설명"];
  $("profile-strip").innerHTML = [["사용자", s["대상"]], ["성향", `${s["성향"]} — ${desc}`], ["목표", s["목표"]],
    ["AI", ai + (s["기록"] ? " · LangSmith 기록 켜짐" : "")]]
    .map(([k, v]) => `<div><span>${k}</span><b>${esc(v)}</b></div>`).join("");
  const tl = s["타임라인"];
  const calls = tl.filter((e) => e["승인"].length).length + (s["승인_대기"] ? 1 : 0);
  const quiet = tl.filter((e) => !e["깨움"] && ["아침 점검", "주문"].includes(e["종류"])).length;
  $("tally").innerHTML = [["처리한 일", tl.length], [`${W["호칭"]}을 부른 횟수`, calls, "hot"], ["조용히 넘긴 점검·주문", quiet],
    ["바로 쓸 문서", s["파일"].length]].map(([k, v, c]) => `<div class="${c || ""}"><dt>${k}</dt><dd>${v}</dd></div>`).join("");

  // 알림: 내용이 바뀔 때만 다시 그림 (누르는 중인 버튼이 사라지지 않게)
  const n = notice(s);
  if (n !== notice.last) { $("notice").innerHTML = n; notice.last = n; }
  $("badge").hidden = !s["승인_대기"];
  document.title = (s["승인_대기"] ? "(승인 요청) " : "") + `떨어지기 전에 — ${W["호칭"]} 화면`;

  $("todo").innerHTML = todo(s);
  $("glance").innerHTML = glance(s);
  $("stock").innerHTML = s["재고"].map(stockCard).join("");
  const blocked = s["처리중"] || !!s["승인_대기"];
  const done = s["진행"] >= s["전체"];
  $("next").disabled = blocked || done;
  $("runall").disabled = blocked || done;
  $("next-hint").textContent = done ? `시연 끝 (${s["전체"]}개 일 모두 처리)`
    : `다음 (${s["진행"] + 1}/${s["전체"]}): ${s["다음"]["시각"]} ${s["다음"]["종류"]} — ${s["다음"]["설명"]}`;
  $("upload-box").hidden = !s["올리기"];
  $("upload-off").hidden = !!s["올리기"];
  $("timeline").innerHTML = tl.length ? tl.map(entry).join("")
    : '<li class="ev silent"><div class="ev-verdict">아직 기록이 없습니다. \'오늘\' 탭에서 "다음 일"을 눌러 시간을 진행하세요.</div></li>';
  const files = s["파일"].slice().reverse();
  $("files-order").innerHTML = list(files.filter((f) => f["종류"] !== "발주 요청서").map(fileItem), "아직 없음 — 주문이 오면 작업표와 Cutting Pro 가져오기 파일이 생깁니다.");
  $("files-buy").innerHTML = list(files.filter((f) => f["종류"] === "발주 요청서").map(fileItem), "아직 없음 — 발주를 승인하면 공급처에 보낼 요청서가 생깁니다.");
  $("decisions").innerHTML = list(decisions(s), "아직 없음 — 비서가 발주 승인을 물으면 여기에 남습니다.");
}

// ---------- 탭 ----------
const PAGES = ["오늘", "재고", "주문서", "발주", "기록", "소개"];
function route() {
  const want = decodeURIComponent(location.hash.slice(1));
  const page = PAGES.includes(want) ? want : "오늘";
  document.querySelectorAll("section.page").forEach((p) => (p.hidden = p.dataset.page !== page));
  document.querySelectorAll(".tabs a").forEach((a) => (a.dataset.tab === page ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
}
window.addEventListener("hashchange", () => { route(); window.scrollTo(0, 0); });
route();

async function poll() {
  clearTimeout(timer);
  try {
    const s = await api("/api/state");
    if (s["시연"]) render(s);
    timer = setTimeout(poll, s["처리중"] || s["승인_대기"] ? 600 : 2500);
  } catch (e) {
    timer = setTimeout(poll, 3000);
  }
}
async function act(path, body) {
  try { await api(path, body ?? {}); } catch (e) { toast(e.message, true); }
  poll();
}

// ---------- 문서 보기 (작업표·발주서 md, csv) ----------
function inline(t) {
  return esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/~~(.+?)~~/g, "<s>$1</s>").replace(/`(.+?)`/g, "<code>$1</code>");
}
function markdown(md) {
  const out = []; let table = null, list = false;
  const flush = () => { if (table) { out.push("<table>" + table.join("") + "</table>"); table = null; } if (list) { out.push("</ul>"); list = false; } };
  for (const line of md.split(/\r?\n/)) {
    if (/^\|/.test(line)) {
      if (/^\|[\s\-|:]+\|$/.test(line)) continue;
      const cells = line.replace(/^\||\|$/g, "").split("|");
      const tag = table ? "td" : "th";
      table = table || [];
      table.push("<tr>" + cells.map((c) => `<${tag}>${inline(c.trim())}</${tag}>`).join("") + "</tr>");
      continue;
    }
    if (table) flush();
    let m;
    if ((m = line.match(/^(#{1,3})\s+(.*)/))) { flush(); out.push(`<h${m[1].length}>${inline(m[2])}</h${m[1].length}>`); }
    else if ((m = line.match(/^- (.*)/))) { if (!list) { out.push("<ul>"); list = true; } out.push(`<li>${inline(m[1])}</li>`); }
    else if ((m = line.match(/^> ?(.*)/))) { flush(); out.push(`<blockquote>${inline(m[1])}</blockquote>`); }
    else if (line.trim()) { flush(); out.push(`<p>${inline(line)}</p>`); }
    else flush();
  }
  flush();
  return out.join("");
}
function csvTable(text) {
  const rows = text.replace(/^﻿/, "").trim().split(/\r?\n/).map((l) => l.split(","));
  return "<table>" + rows.map((r, i) => "<tr>" + r.map((c) => `<${i ? "td" : "th"}>${esc(c)}</${i ? "td" : "th"}>`).join("") + "</tr>").join("") + "</table>";
}
async function view(url, name) {
  const text = await (await fetch(url)).text();
  $("viewer-h").textContent = name;
  $("viewer-dl").href = url; $("viewer-dl").setAttribute("download", name);
  $("viewer-body").innerHTML = name.endsWith(".csv") ? csvTable(text) : markdown(text);
  $("viewer").showModal();
}

// ---------- 주문서 올리기 ----------
async function upload(file) {
  if (!file) return;
  try {
    await api("/api/upload?name=" + encodeURIComponent(file.name), file, true);
    toast(`${file.name} 을(를) 받았습니다. 비서가 확인합니다.`);
  } catch (e) { toast(e.message, true); }
  $("file").value = "";
  poll();
}

// ---------- 이벤트 ----------
document.addEventListener("click", (ev) => {
  const d = ev.target.closest("[data-decide]");
  if (d) { document.querySelectorAll("[data-decide]").forEach((b) => (b.disabled = true)); return act("/api/decide", { "승인": d.dataset.decide === "1" }); }
  const k = ev.target.closest("[data-seen]");
  if (k) { seen.add(k.dataset.seen); notice.last = null; return state && render(state); }
  const v = ev.target.closest("[data-view]");
  if (v) return view(v.dataset.view, v.dataset.name);
});
$("next").addEventListener("click", () => act("/api/next"));
$("runall").addEventListener("click", () => act("/api/run"));
$("restart").addEventListener("click", restart);
$("viewer-close").addEventListener("click", () => $("viewer").close());
$("file").addEventListener("change", (e) => upload(e.target.files[0]));
const drop = $("drop");
drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("file").click(); } });
["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => upload(e.dataTransfer.files[0]));

setup().then(poll).catch((e) => toast(e.message, true));
