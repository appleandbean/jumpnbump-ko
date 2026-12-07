// 게임(점프 앤 범프 웹어셈블리) 불러오기·프레임 진행·화면·소리.
// 각자 실행: 모든 휴대폰이 같은 시드에서 출발해 같은 프레임별 버튼 입력으로 진행한다 → 같은 장면.
// 게임은 페이지가 부를 때만 한 프레임씩 진행한다(프레임 경계에서 멈춰 있다가 깨우면 다음 경계까지 돈다).
"use strict";

const FRAME_MS = 16;     // 원작: 1000/60을 정수로 나눈 16ms 간격(62.5프레임/초)
const HASH_EVERY = 30;   // 이 간격(프레임, 약 0.5초)마다 방장이 상태 요약을 함께 보내 어긋남을 확인한다
const CHUNK = 2400;      // 따라잡기용 기록을 나눠 보내는 크기(프레임)
const REC = MAXP;        // 기록 한 프레임 = 플레이어마다 1바이트

// ───────── 소리 ─────────
// 게임 소리는 SDL2(SDL_mixer)가 직접 낸다. 끔 = 게임 안에서 섞은 소리를 0으로(jnb_set_muted) + 소리 장치 멈춤.
const Sound = {
  muted: false, catchup: false, armed: false,
  ctx() { const M = Game.M; return M && M.SDL2 && M.SDL2.audioContext; },
  apply() {
    const M = Game.M, off = this.muted || this.catchup;
    if (M) { try { M._jnb_set_muted(off ? 1 : 0); } catch { /* 무시 */ } }
    const c = this.ctx();
    if (!c) return;
    if (off) { if (c.state === "running") c.suspend().catch(() => {}); }
    else if (c.state === "suspended" || c.state === "interrupted") c.resume().catch(() => {});   // 아이폰: 앱 전환 뒤 interrupted
  },
  // 휴대폰은 사용자가 화면을 만질 때만 소리를 켤 수 있으므로, 만질 때마다 멈춘 소리를 다시 켠다
  init() {
    if (this.armed) return Promise.resolve();
    this.armed = true;
    ["pointerdown", "touchend", "keydown"].forEach(ev => window.addEventListener(ev, () => this.apply(), { capture: true, passive: true }));
    return Promise.resolve();
  },
  get playing() { return !this.muted && !this.catchup; },
  setMuted(m) { this.muted = !!m; this.apply(); },
  setCatchup(c) { if (this.catchup !== !!c) { this.catchup = !!c; this.apply(); } },
};

// ───────── 게임 ─────────
const Game = {
  M: null,
  ready: false,    // 게임이 켜져 시작 신호(시드)를 기다리는 중
  started: false,  // 진행 시작
  dead: false,     // 게임이 멈춤(오류)
  frame: 0,        // 지금까지 진행한 프레임 수(다음에 진행할 프레임 번호)
  seed: 0,
  canvas: null, ctx2d: null, img: null,
  onError: null,

  async load({ canvas, onStatus, onReady, onError }) {
    if (this.M) return;
    this.canvas = canvas;
    this.onError = onError;
    this.ctx2d = canvas.getContext("2d", { alpha: false });
    canvas.addEventListener("contextmenu", e => e.preventDefault());
    try {
      onStatus && onStatus("게임 파일 받는 중…");
      await new Promise((res, rej) => {
        const sc = document.createElement("script");
        sc.src = "game/jnb.js?v=" + GAME_BUILD;
        sc.onload = res;
        sc.onerror = () => rej(new Error("게임 파일을 찾지 못했어요(game/jnb.js)."));
        document.body.appendChild(sc);
      });
      const M = await createJNB({
        locateFile: f => "game/" + f + "?v=" + GAME_BUILD,
        noInitialRun: true,
        print: t => console.log(t), printErr: t => console.warn(t),
        onAbort: why => this.fail("게임이 멈췄어요: " + why),
      });
      this.M = M;
      // 게임은 시작 신호를 받은 뒤에 데이터 파일을 읽는다: 그 전에 고른 맵을 /map.dat에 써 둔다(useMap)
      M.callMain(["-dat", "/map.dat"]);     // 프레임 0 앞(시작 신호 기다림)까지 돈다
      if (M._jnb_mode() !== 1) throw new Error("게임을 켜지 못했어요.");
      this.ready = true;
      onReady && onReady();
    } catch (e) {
      console.error(e);
      this.fail("게임을 켜지 못했어요: " + (e.message || e));
    }
  },
  fail(msg) {
    if (this.dead) return;
    this.dead = true;
    console.error(msg);
    this.onError && this.onError(msg);
  },
  wake() {
    const w = this.M.__jnbWake;
    this.M.__jnbWake = null;
    if (!w) throw new Error("게임이 프레임 경계에 있지 않아요");
    w();
  },

  // 맵 파일 받기(같은 맵은 한 번만). ""(원작 맵)은 이미 받은 game/jnb.data를 쓴다
  mapCache: new Map(),
  map: null,        // /map.dat에 써 둔 맵
  fetchMap(id) {
    id = validMap(id);
    if (!id) return Promise.resolve(null);
    if (!this.mapCache.has(id)) {
      const p = fetch(`game/maps/${id}.dat?v=${MAPS_BUILD}`).then(r => {
        if (!r.ok) throw new Error(`맵 파일을 받지 못했어요(${id}, ${r.status})`);
        return r.arrayBuffer();
      }).then(b => {
        const u = new Uint8Array(b);
        if (u.length < 1024) throw new Error(`맵 파일이 잘못됐어요(${id})`);
        return u;
      });
      p.catch(() => this.mapCache.delete(id));   // 실패하면 다음에 다시 받는다
      this.mapCache.set(id, p);
    }
    return this.mapCache.get(id);
  },
  async useMap(id) {
    id = validMap(id);
    const u = await this.fetchMap(id);
    if (this.started) throw new Error("게임이 이미 시작됐어요");
    this.M.FS.writeFile("/map.dat", u || this.M.FS.readFile("/data/jumpbump.dat"));
    this.map = id;
  },

  // frame 0에서 출발(시드는 방장이 정해 모두에게 보냄)
  start(seed) {
    if (!this.ready || this.started || this.dead) return false;
    if (this.map === null) { try { this.M.FS.writeFile("/map.dat", this.M.FS.readFile("/data/jumpbump.dat")); this.map = ""; } catch (e) { this.fail("맵을 준비하지 못했어요: " + e.message); return false; } }
    this.seed = seed >>> 0;
    this.M._jnb_seed(this.seed);
    try { this.wake(); } catch (e) { this.fail("게임을 시작하지 못했어요: " + (e.message || e)); return false; }
    this.started = true;
    this.frame = 0;
    Sound.apply();
    return true;
  },

  // 한 프레임: a = 기록(플레이어마다 1바이트), off = 이 프레임의 시작 위치, present = 화면에 그림
  step(a, off, present) {
    if (this.dead) return;
    this.M._jnb_input(a[off], a[off + 1], a[off + 2], a[off + 3]);
    try { this.wake(); } catch (e) { this.fail("게임이 멈췄어요: " + (e.message || e)); return; }
    this.frame++;
    if (present) { try { this.present(); } catch (e) { console.warn("그리기 실패", e); } }
  },
  present() {
    const M = this.M, ptr = M._jnb_present(), w = M._jnb_video_w(), h = M._jnb_video_h();
    if (!this.img || this.img.data.buffer !== M.HEAPU8.buffer) {
      this.canvas.width = w; this.canvas.height = h;
      this.img = new ImageData(new Uint8ClampedArray(M.HEAPU8.buffer, ptr, w * h * 4), w, h);
      document.documentElement.style.setProperty("--ar", (w / h).toFixed(4));
    }
    this.ctx2d.putImageData(this.img, 0, 0);
  },
  hash() { return this.M._jnb_hash() >>> 0; },
};

// 프레임별 입력 기록(REC바이트 × 프레임). 늘어나는 Uint8Array
class InputLog {
  constructor() { this.a = new Uint8Array(REC * 4096); this.n = 0; }
  push(p) { this.ensure(this.n + 1); this.a.set(p, this.n * REC); this.n++; }
  pushBytes(u8) { const k = u8.length / REC | 0; this.ensure(this.n + k); this.a.set(u8.subarray(0, k * REC), this.n * REC); this.n += k; }
  ensure(f) { if (f * REC > this.a.length) { const b = new Uint8Array(Math.max(f * REC, this.a.length * 2)); b.set(this.a.subarray(0, this.n * REC)); this.a = b; } }
  slice(f0, f1) { return this.a.slice(f0 * REC, f1 * REC); }
  get length() { return this.n; }
}

// 시험·측정용(헤드리스 브라우저 시험이 읽는다)
window.__jnb = { Game, Sound };
