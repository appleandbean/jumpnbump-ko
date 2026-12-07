/*
 * jnb_web.c — 점프 앤 범프 한글판 휴대폰 브라우저(웹어셈블리)용 연결 코드
 * Copyright (C) 2026 윤 원 진(수정 및 번역)
 *
 * 이 파일은 Jump 'n Bump와 같은 GNU GPL 2.0(또는 그 뒤 판)으로 배포한다.
 *
 * 각자 실행(lockstep): 모든 휴대폰이 같은 시드로 게임을 켜고, 페이지(JS)가 주는
 * 프레임별 버튼 입력으로만 진행한다. 게임의 '프레임 경계'는 intr_sysupdate()이고,
 * 여기서 Asyncify로 멈춰 페이지에 돌아간다. 페이지가 다음 프레임 입력을 넣고 깨우면
 * 그 입력을 키 상태(keyb)에 넣고 다음 경계까지 돈다.
 *
 * 결정론을 위해
 *  - 난수: libc rand() 대신 이 파일의 rnd 전용 난수(소리 쪽 라이브러리가 rand()를 불러도 영향 없음)
 *  - 시간: SDL_GetTicks()를 쓰지 않음(페이지가 부를 때만 한 프레임)
 *  - 메모리: malloc을 calloc으로(build_web.py가 globals.h에 넣음), -ftrivial-auto-var-init=zero
 *  - 입력: 실제 키보드·마우스·조이스틱은 읽지 않음(SDL 비디오·조이스틱을 켜지 않음)
 */
#include "globals.h"
#include <emscripten.h>

/* jnb_lib.js: Asyncify로 멈췄다가 페이지가 깨우면 돌아온다 */
extern void jnb_js_wait(void);

static int web_mode = 0;          /* 0 시작 전, 1 시작 대기(시드 기다림), 2 진행 중(프레임 경계에서 멈춤) */
static unsigned int web_frame = 0; /* 지나간 프레임 경계 수 */
static unsigned char web_in[JNB_MAX_PLAYERS];  /* 다음 프레임 입력: 비트 0 왼쪽, 1 오른쪽, 2 점프, 3 ESC, 4 방에 있는 자리 */
static unsigned long long web_rs = 0;          /* rnd 전용 난수 상태 */
int jnb_web_muted = 0;            /* 1이면 소리 출력을 0으로(sound.c mix_sound 끝에서) */

/* 화면: 8비트 화면 + 팔레트를 RGBA로 바꿔 페이지가 그린다(그릴 때만) */
static unsigned char web_rgba[400 * 256 * 4];

extern SDL_Surface *jnb_web_surface(void);
extern unsigned int jnb_web_hash_game(unsigned int h);

/* ───── 난수(musl rand와 같은 방식, 상태만 따로) ───── */
void jnb_web_srand(unsigned int s) { web_rs = s - 1; }
int jnb_web_rand(void)
{
	web_rs = 6364136223846793005ULL * web_rs + 1;
	return (int) (web_rs >> 33);
}

/* ───── 입력 ───── */
static const int web_keys[JNB_MAX_PLAYERS][3] = {
	{KEY_PL1_LEFT, KEY_PL1_RIGHT, KEY_PL1_JUMP},
	{KEY_PL2_LEFT, KEY_PL2_RIGHT, KEY_PL2_JUMP},
	{KEY_PL3_LEFT, KEY_PL3_RIGHT, KEY_PL3_JUMP},
	{KEY_PL4_LEFT, KEY_PL4_RIGHT, KEY_PL4_JUMP},
};

static void web_apply_input(void)
{
	int p, b;

	for (p = 0; p < JNB_MAX_PLAYERS; p++) {
		if (ai[p])
			continue; /* 컴퓨터가 맡은 토끼는 cpu_move()가 키를 정한다 */
		for (b = 0; b < 3; b++)
			addkey((web_keys[p][b] & 0x7fff) | ((web_in[p] >> b) & 1 ? 0 : 0x8000));
	}
	/* ESC(경기 끝내기·점수판 넘기기)는 1P(방장)만 */
	addkey(1 | ((web_in[0] >> 3) & 1 ? 0 : 0x8000));
}

/* 이 자리에 사람이 있는지(방장이 프레임마다 입력 기록에 실어 보냄 → 모든 휴대폰이 같은 프레임에 같은 값).
   메뉴에서 경기가 시작될 때 방에 있는 토끼는 통나무를 넘지 않았어도 모두 경기에 나간다(웹판 규칙). */
int jnb_web_seated(int p)
{
	return p >= 0 && p < JNB_MAX_PLAYERS && ((web_in[p] >> 4) & 1);
}

/* 원래 intr_sysupdate() 대신: 한 번 = 한 프레임 */
int jnb_web_sysupdate(void)
{
	jnb_js_wait();
	web_apply_input();
	web_frame++;
	return 1;
}

/* main() 맨 앞: 페이지가 시드를 주며 깨울 때까지 기다린다 */
void jnb_web_wait_start(void)
{
	web_mode = 1;
	jnb_js_wait();
	web_mode = 2;
}

/* ───── 페이지가 부르는 함수 ───── */
EMSCRIPTEN_KEEPALIVE int jnb_mode(void) { return web_mode; }
EMSCRIPTEN_KEEPALIVE unsigned int jnb_frame(void) { return web_frame; }
EMSCRIPTEN_KEEPALIVE void jnb_seed(unsigned int s) { jnb_web_srand(s); }
EMSCRIPTEN_KEEPALIVE void jnb_input(int p0, int p1, int p2, int p3)
{
	web_in[0] = (unsigned char) p0;
	web_in[1] = (unsigned char) p1;
	web_in[2] = (unsigned char) p2;
	web_in[3] = (unsigned char) p3;
}
EMSCRIPTEN_KEEPALIVE void jnb_set_muted(int m) { jnb_web_muted = m ? 1 : 0; }

/* 상태 요약(FNV-1a): 토끼·물체·파리·남은 그림·난수·키·화면(8비트)·팔레트 */
static unsigned int fnv(unsigned int h, const void *p, int n)
{
	const unsigned char *s = (const unsigned char *) p;
	while (n-- > 0) {
		h ^= *s++;
		h *= 16777619u;
	}
	return h;
}

EMSCRIPTEN_KEEPALIVE unsigned int jnb_hash(void)
{
	unsigned int h = 2166136261u;
	SDL_Surface *s = jnb_web_surface();
	int y;

	h = fnv(h, &web_frame, sizeof(web_frame));
	h = fnv(h, &web_rs, sizeof(web_rs));
	h = jnb_web_hash_game(h);
	if (s && s->pixels) {
		for (y = 0; y < s->h; y++)
			h = fnv(h, (unsigned char *) s->pixels + y * s->pitch, s->w);
		if (s->format && s->format->palette)
			h = fnv(h, s->format->palette->colors, s->format->palette->ncolors * (int) sizeof(SDL_Color));
	}
	return h;
}

/* 마지막 화면을 RGBA로(페이지가 캔버스에 그릴 때만 부름) */
EMSCRIPTEN_KEEPALIVE unsigned char *jnb_present(void)
{
	SDL_Surface *s = jnb_web_surface();
	SDL_Color *pal;
	int x, y, w, h;
	unsigned char *d = web_rgba;

	if (!s || !s->pixels || !s->format || !s->format->palette)
		return web_rgba;
	pal = s->format->palette->colors;
	w = s->w > 400 ? 400 : s->w;
	h = s->h > 256 ? 256 : s->h;
	for (y = 0; y < h; y++) {
		const unsigned char *src = (const unsigned char *) s->pixels + y * s->pitch;
		for (x = 0; x < w; x++) {
			const SDL_Color *c = &pal[src[x]];
			d[0] = c->r;
			d[1] = c->g;
			d[2] = c->b;
			d[3] = 255;
			d += 4;
		}
	}
	return web_rgba;
}
EMSCRIPTEN_KEEPALIVE int jnb_video_w(void) { return 400; }
EMSCRIPTEN_KEEPALIVE int jnb_video_h(void) { return 256; }
