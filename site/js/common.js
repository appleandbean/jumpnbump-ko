// 점프 앤 범프 모바일 — 공통 코드(배틀 로드 러너·슈퍼 마리오 워 모바일 common.js를 4인 토끼 대전에 맞게 고침)
"use strict";

// 패드 비트(웹어셈블리 jnb_input 인자와 같음): 0 왼쪽, 1 오른쪽, 2 점프, 3 ESC(방장만 — 경기 끝내기·점수판 넘기기)
// 십자키 위는 점프와 같은 비트(원작 1P 점프 = ↑), 아래는 게임이 쓰지 않는 비트 4
const PB = { LEFT: 0, RIGHT: 1, JUMP: 2, ESC: 3, UP: 2, DOWN: 4 };
const MAXP = 4;   // 원작 4인 대전
const RABBITS = ["도트", "지피", "피즈", "미지"];                     // 원작 토끼 이름(한글판)
const PLAYER_COLORS = ["#f2f2f2", "#e0a050", "#a8a8b8", "#d8b890"];   // 게임 속 토끼 색(흰·주황·회색·연갈색)

// 페이지 버전(정수, 올릴 때마다 1씩). 방장과 참가자가 다르면 참가자가 알아서 새로 불러온다.
const APP_BUILD = 5;
const APP_VERSION_TEXT = "2026-12-07 #" + APP_BUILD + " (각자 실행)";
// 게임 파일(jnb.js·jnb.wasm·jnb.data) 버전: 다시 빌드하면 바꾼다(휴대폰에 남은 옛 파일을 쓰지 않게)
const GAME_BUILD = "g4";

// 경기장(맵): ""은 원작 맵(game/jnb.data), 나머지는 데비안 jumpnbump-levels(GPL-2+) 추가 맵을 한글판으로 만든 것(game/maps/<id>.dat).
// 한글화작업/build_maps.py MAPS와 같은 목록이어야 한다. 방장이 고르고 모든 휴대폰이 같은 맵으로 켠다.
const MAPS = [
  { id: "", name: "원작 맵" },
  { id: "blutopia", name: "블루토피아" },
  { id: "castle2", name: "성" },
  { id: "crystal2", name: "연필 그림" },
  { id: "green", name: "초록 언덕" },
  { id: "iceberg", name: "빙산" },
  { id: "newarena", name: "새 경기장" },
  { id: "rabtown", name: "토끼 마을" },
  { id: "stilts", name: "장대 마을" },
  { id: "terra", name: "정글" },
  { id: "topsy", name: "뒤죽박죽" },
];
const MAPS_BUILD = "m1";   // game/maps/*.dat를 다시 만들면 바꾼다
function validMap(id) { id = String(id || ""); return MAPS.some(m => m.id === id) ? id : ""; }
function mapName(id) { return (MAPS.find(m => m.id === validMap(id)) || MAPS[0]).name; }
// <select>에 맵 목록을 채운다
function fillMapSelect(sel, cur) {
  sel.innerHTML = "";
  for (const m of MAPS) { const o = document.createElement("option"); o.value = m.id; o.textContent = m.name; sel.appendChild(o); }
  sel.value = validMap(cur);
}

const CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"; // 헷갈리는 0/O, 1/I/L 제외
const PEER_PREFIX = "jnbko-v1-";
const LS = "jnbko.";          // localStorage 이름 앞머리

const $ = id => document.getElementById(id);
const STATS = /[?&]stats=1/.test(location.search);
const START_MUTED = /[?&]mute=1/.test(location.search);   // 시험용: 처음부터 소리 끔(🔇). 이 휴대폰 설정에는 저장하지 않는다

function lsGet(k, d = null) { try { const v = localStorage.getItem(LS + k); return v === null ? d : v; } catch { return d; } }
function lsSet(k, v) { try { localStorage.setItem(LS + k, v); } catch { /* 무시 */ } }

const Vibe = {
  supported: typeof navigator !== "undefined" && typeof navigator.vibrate === "function",
  get() { return lsGet("vibe") === "1"; },
  set(on) { lsSet("vibe", on ? "1" : "0"); },
  buzz(ms = 8) { if (this.supported && this.get()) { try { navigator.vibrate(ms); } catch { /* 무시 */ } } },
  // 메뉴의 진동 켜기/끄기(휴대폰마다 저장). 진동이 없는 기기는 항목을 숨긴다
  bind(row, chk) {
    if (!this.supported) { if (row) row.classList.add("hidden"); return; }
    chk.checked = this.get();
    chk.addEventListener("change", () => { this.set(chk.checked); this.buzz(30); });
  },
};

// 연결 설정: 처음 서로를 찾을 때만 PeerJS 공개 중개 서버, STUN 공개 서버, TURN 은 js/turn.js
const STUN_SERVERS = [{ urls: ["stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"] }];
let iceCache = null;

function normalizeIce(list) {
  const out = [];
  for (const s of Array.isArray(list) ? list : list ? [list] : []) {
    if (!s || !s.urls) continue;
    const urls = (Array.isArray(s.urls) ? s.urls : [s.urls])
      .filter(u => typeof u === "string" && /^(stun|turns?):/i.test(u) && !/:53(\?|$)/.test(u));
    if (!urls.length) continue;
    const e = { urls };
    if (s.username) e.username = String(s.username);
    if (s.credential) e.credential = String(s.credential);
    out.push(e);
  }
  return out;
}

// TURN 항목이 실제로 쓸 수 있는지: turn(s): 주소 + 사용자명 + 비밀번호가 모두 있어야 한다
const usableTurn = s => [].concat(s.urls).some(u => /^turns?:/i.test(u)) && !!s.username && !!s.credential;

async function turnServers() {
  if (iceCache && iceCache.until > Date.now()) return iceCache.servers;
  let servers = normalizeIce(window.SMW_TURN).filter(s => !/^turns?:/i.test([].concat(s.urls)[0]) || usableTurn(s));
  const url = window.SMW_TURN_URL;
  if (url) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 8000);
    try {
      const r = await fetch(url, { signal: ctl.signal, cache: "no-store" });
      if (r.ok) {
        const j = await r.json();
        const got = normalizeIce(j && j.iceServers !== undefined ? j.iceServers : j);
        servers = servers.concat(got.filter(s => !/^turns?:/i.test([].concat(s.urls)[0]) || usableTurn(s)));
      }
    } catch (e) { console.warn("TURN 설정을 받지 못함", e); }
    clearTimeout(timer);
  }
  const ok = servers.some(usableTurn);
  iceCache = ok ? { servers, until: Date.now() + 30 * 60e3 } : null;
  window.SMW_TURN_OK = ok;
  return servers;
}

async function peerOptions() {
  const servers = await turnServers();
  const config = { iceServers: STUN_SERVERS.concat(servers), sdpSemantics: "unified-plan" };
  // 시험용: 주소에 ?relay=1 → 직접 연결을 막고 중계(TURN)만 쓴다(휴대폰 데이터망 흉내)
  if (/[?&]relay=1/.test(location.search)) config.iceTransportPolicy = "relay";
  return { debug: 1, config };
}

function randomCode(n = 4) {
  const a = new Uint32Array(n);
  crypto.getRandomValues(a);
  let s = "";
  for (let i = 0; i < n; i++) s += CODE_CHARS[a[i] % CODE_CHARS.length];
  return s;
}
function randomId(n = 12) {
  const a = new Uint8Array(n);
  crypto.getRandomValues(a);
  return Array.from(a, b => b.toString(16).padStart(2, "0")).join("");
}
function normalizeCode(s) { return String(s || "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 8); }
function baseUrl() { return location.origin + location.pathname.replace(/[^/]*$/, ""); }
function joinUrl(code) { return baseUrl() + "join.html#" + code; }

function myId() {
  // 시험용: 주소에 ?cid=… 를 붙이면 같은 브라우저의 탭끼리도 다른 휴대폰처럼 보인다
  const m = /[?&]cid=([\w-]{1,40})/.exec(location.search);
  if (m) return m[1];
  let id = lsGet("cid");
  if (!id) { try { id = sessionStorage.getItem(LS + "cid"); } catch { /* 무시 */ } }
  if (!id) id = myId.mem;
  if (!id) { id = randomId(); lsSet("cid", id); try { sessionStorage.setItem(LS + "cid", id); } catch { /* 무시 */ } }
  myId.mem = id;
  return id;
}

const WakeLock = {
  lock: null,
  async on() {
    try { if ("wakeLock" in navigator && document.visibilityState === "visible") this.lock = await navigator.wakeLock.request("screen"); }
    catch { /* 미지원·거부 시 무시 */ }
  },
  init() {
    this.on();
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") this.on(); });
  },
};

function fullscreenSupported() { return !!(document.fullscreenEnabled || document.webkitFullscreenEnabled); }
function isFullscreen() { return !!(document.fullscreenElement || document.webkitFullscreenElement); }
// 전체 화면은 사용자가 직접 누를 때만 부른다(기준서 S15): 브라우저가 부를 때마다 "전체 화면을 종료하려면…" 알림을
// 띄워 게임을 가리므로 화면 터치·게임 시작·재입장마다 자동으로 다시 부르지 않는다. 홈 화면 앱이면 아예 부르지 않는다.
async function enterFullscreen() {
  if (!fullscreenSupported() || isFullscreen() || isStandalone()) return;
  const el = document.documentElement;
  try {
    if (el.requestFullscreen) await el.requestFullscreen({ navigationUI: "hide" });
    else if (el.webkitRequestFullscreen) el.webkitRequestFullscreen();
  } catch { /* 무시 */ }
  try { if (screen.orientation && screen.orientation.lock) await screen.orientation.lock("landscape"); } catch { /* 무시 */ }
}
function toggleFullscreen() {
  if (!isFullscreen()) { FullscreenKeeper.userLeft = false; return enterFullscreen(); }
  FullscreenKeeper.userLeft = true;   // 직접 끈 경우에는 다시 켜지 않는다
  if (document.exitFullscreen) document.exitFullscreen().catch(() => {});
  else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
}
// 홈 화면에 추가해서 연 경우(주소창이 원래 없음)
function isStandalone() {
  try { return matchMedia("(display-mode: fullscreen)").matches || matchMedia("(display-mode: standalone)").matches || navigator.standalone === true; }
  catch { return false; }
}

// 예전의 '화면을 만지면 전체 화면 다시 켜기'와 '⛶ 여기를 눌러 전체 화면' 배너는 없앴다(기준서 S15). 상단 ⛶ 단추만 남김.
const FullscreenKeeper = { userLeft: false, init() {} };

function toast(msg, ms = 2200) {
  let t = $("toast");
  if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.appendChild(t); }
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.remove("show"), ms);
}

function qrSvg(text, cell = 6) {
  const qr = qrcode(0, "M");
  qr.addData(text);
  qr.make();
  return qr.createSvgTag({ cellSize: cell, margin: 2, scalable: true });
}
