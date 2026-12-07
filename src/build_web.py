# -*- coding: utf-8 -*-
r"""점프 앤 범프 한글판 — 휴대폰 브라우저(웹어셈블리) 빌드.

  한글화작업\소스 (build.py가 만든 한글화 소스, GPL-2.0+)
  → 작업 사본(D:\Claude_TEMP\한글화-프로젝트\jnb_web\src)에 웹용 고침을 적용(아래 PATCHES)
  + web\jnb_web.c(각자 실행·입력·상태 요약·화면) + web\jnb_lib.js(프레임 경계에서 멈추기)
  → Emscripten(SDL2·SDL2_mixer(mod) 포트) → 모바일\site\game\ (jnb.js, jnb.wasm, jnb.data)

실행: D:\devtools\emsdk\python\3.13.3_64bit\python.exe -I "<이 파일 전체 경로>"
  빌드하면 모바일\src\ 에 웹용으로 고친 소스 전부(GPL 공개용)와 이 스크립트를 함께 둔다.
  처음 빌드할 때 Emscripten이 SDL2·SDL2_mixer·libmodplug 소스를 GitHub에서 받아 캐시에 둔다.
원본\ 은 읽지 않는다(한글화 소스만 읽음). 한글화 소스는 바꾸지 않는다(작업 사본에만 고침).

배포 저장소(github.com/appleandbean/jumpnbump-ko)만 받아서 다시 빌드할 때(src\ 는 이미 웹용으로 고친 소스,
site\game\jnb.data 는 한글판 jumpbump.dat 그 자체):
  python src/build_web.py --from-src src --data site/game/jnb.data --out site/game --emsdk <emsdk 폴더>
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(HERE, '소스')
WEB = os.path.join(HERE, 'web')
DAT = os.path.join(ROOT, '게임', 'data', 'jumpbump.dat')
MOBILE = os.path.join(ROOT, '모바일')
SITE_GAME = os.path.join(MOBILE, 'site', 'game')
WORK = r'D:\Claude_TEMP\한글화-프로젝트\jnb_web'
EMSDK = r'D:\devtools\emsdk'
EMCC = os.path.join(EMSDK, 'upstream', 'emscripten', 'emcc.exe')

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

GAME_SOURCES = ['main.c', 'menu.c', 'filter.c', 'network.c',
                'sdl/gfx.c', 'sdl/interrpt.c', 'sdl/sound.c', 'sdl/input.c']
EXPORTS = ['_main', '_jnb_mode', '_jnb_frame', '_jnb_seed', '_jnb_input', '_jnb_set_muted',
           '_jnb_hash', '_jnb_present', '_jnb_video_w', '_jnb_video_h']

HASH_GAME = r'''

/* ───── 웹(각자 실행) 상태 요약: jnb_web.c의 jnb_hash()가 부른다 ───── */
static unsigned int jnb_fnv(unsigned int h, const void *p, int n)
{
	const unsigned char *s = (const unsigned char *) p;
	while (n-- > 0) {
		h ^= *s++;
		h *= 16777619u;
	}
	return h;
}

unsigned int jnb_web_hash_game(unsigned int h)
{
	extern char keyb[256];
	h = jnb_fnv(h, player, sizeof(player));
	h = jnb_fnv(h, objects, sizeof(objects));
	h = jnb_fnv(h, flies, sizeof(flies));
	h = jnb_fnv(h, &leftovers, sizeof(leftovers));
	/* main_info: 소리 켜짐 여부·오류 문구·힙 주소는 휴대폰마다 다를 수 있어 빼고 */
	h = jnb_fnv(h, &main_info.draw_page, sizeof(main_info.draw_page));
	h = jnb_fnv(h, &main_info.view_page, sizeof(main_info.view_page));
	h = jnb_fnv(h, main_info.page_info, sizeof(main_info.page_info));
	h = jnb_fnv(h, ai, sizeof(ai));
	h = jnb_fnv(h, &endscore_reached, sizeof(endscore_reached));
	h = jnb_fnv(h, &pogostick, sizeof(pogostick));
	h = jnb_fnv(h, &bunnies_in_space, sizeof(bunnies_in_space));
	h = jnb_fnv(h, &jetpack, sizeof(jetpack));
	h = jnb_fnv(h, &lord_of_the_flies, sizeof(lord_of_the_flies));
	h = jnb_fnv(h, &blood_is_thicker_than_water, sizeof(blood_is_thicker_than_water));
	h = jnb_fnv(h, keyb, 256);
	h = jnb_fnv(h, pal, 768);
	h = jnb_fnv(h, cur_pal, 768);
	return h;
}
'''

# (파일, 찾을 글, 바꿀 글). 찾을 글은 정확히 한 번 나와야 한다(한글화 소스가 바뀌면 빌드가 멈춰 알려 줌).
PATCHES = [
    # 결정론: 새 메모리는 0으로 채운다(초기화 없이 읽는 값이 휴대폰마다 달라지지 않게). 웹용 함수 선언
    ('globals.h', '#include <SDL.h>\n',
     '#include <SDL.h>\n'
     '#ifdef __EMSCRIPTEN__\n'
     '/* 웹(각자 실행): 새 메모리를 0으로 채운다 */\n'
     '#define malloc(n) calloc(1, (n))\n'
     'int jnb_web_sysupdate(void);\n'
     'void jnb_web_wait_start(void);\n'
     'void jnb_web_srand(unsigned int s);\n'
     'int jnb_web_rand(void);\n'
     'int jnb_web_seated(int p);\n'
     '/* USE_NET 없이 빌드하면 선언이 빠진다(토끼를 밟은 점수 처리 경로라 맞는 선언이 꼭 필요) */\n'
     'void serverSendKillPacket(int killer, int victim);\n'
     'extern int jnb_web_muted;\n'
     '#endif\n'),
    # 웹판 규칙: 메뉴에서 한 마리가 오른쪽 끝으로 나가 경기가 시작되면, 통나무를 넘은 토끼(원작)뿐 아니라
    # 방에 있는 사람의 토끼도 모두 경기에 나간다(입력 기록 비트 4 = 자리에 사람이 있음)
    ('menu.c', '\t\t\t\t\t\tplayer[c1].enabled = 1;\n\t\t\t\t\t}\n\t\t\t\t\tif (!player[c1].action_up) {',
     '\t\t\t\t\t\tplayer[c1].enabled = 1;\n\t\t\t\t\t}\n'
     '\t\t\t\t\tif (jnb_web_seated(c1)) player[c1].enabled = 1; /* 웹: 방에 있는 토끼는 모두 참가 */\n'
     '\t\t\t\t\tif (!player[c1].action_up) {'),
    # 네트워크 모드는 쓰지 않는다(USE_NET 없이 빌드): 미리 선언이 없어 생기는 오류만 막음
    ('network.c', 'static int buggered_off = 0;\n', 'static int buggered_off = 0;\nvoid processKillPacket(NetPacket *pkt);\n'),
    # 시드는 페이지가 준다(jnb_seed)
    ('main.c', '\tsrand(time(NULL));\n', '\t/* 웹: 시드는 페이지가 jnb_seed()로 준다(각자 실행) */\n'),
    # rnd(): libc rand() 대신 전용 난수(소리 라이브러리가 rand()를 불러도 게임 난수가 흔들리지 않게)
    ('main.c', 'return (unsigned short) ((rand() * 2) % (int) max);',
     'return (unsigned short) ((jnb_web_rand() * 2) % (int) max);'),
    ('main.c', 'return (unsigned short) (rand() % (int) max);',
     'return (unsigned short) (jnb_web_rand() % (int) max);'),
    # main 맨 앞에서 시작 신호(시드)를 기다린다
    ('main.c', 'int main(int argc, char *argv[])\n{\n\tint result;\n\n',
     'int main(int argc, char *argv[])\n{\n\tint result;\n\n\tjnb_web_wait_start();\n'),
    # 메뉴가 끝난 순간 ESC가 눌려 있으면 프로그램이 끝나던 것: 웹에서는 끝내지 않는다
    ('main.c', '\t\tif (key_pressed(1) == 1) {\n\t\t\treturn 0;\n\t\t}\n\t\tif (init_level(0, pal) != 0) {',
     '\t\tif (init_level(0, pal) != 0) {'),
    # 메뉴의 ESC = 프로그램 끝내기 → 웹에서는 무시
    ('menu.c', 'if (key_pressed(1) == 1 && esc_pressed == 0) {', 'if (0 && key_pressed(1) == 1 && esc_pressed == 0) {'),
    # 프레임 경계: 실제 시간·SDL 이벤트 대신 페이지가 주는 한 프레임 입력
    ('sdl/interrpt.c', 'int intr_sysupdate()\n{',
     'int intr_sysupdate() { return jnb_web_sysupdate(); }\n\n'
     '/* 원래(PC) 코드: 웹에서는 쓰지 않음 */\nstatic int intr_sysupdate_pc(void)\n{'),
    ('sdl/interrpt.c', '\treturn i;\n}\n', '\treturn i;\n}\nint (*jnb_unused_sysupdate_pc)(void) = intr_sysupdate_pc;\n'),
    # 조이스틱을 읽지 않는다(휴대폰마다 연결 여부가 달라도 같게)
    ('sdl/input.c', '\tnum_joys = SDL_NumJoysticks();', '\tnum_joys = 0; /* 웹: 조이스틱은 페이지가 읽어 입력 기록으로 보낸다 */'),
    # 음악을 바꿀 때 페이드아웃(1.5초)을 기다리면 Mix_FreeMusic이 SDL_Delay로 실제 시간을 기다린다
    # (소리를 끄면 끝나지 않음, 각자 실행의 프레임 경계도 어긋남) → 바로 멈춘다
    ('sdl/sound.c', '\tif (Mix_PlayingMusic())\n\t\tMix_FadeOutMusic(1500);',
     '\tif (Mix_PlayingMusic())\n\t\tMix_HaltMusic(); /* 웹: 페이드아웃 기다림(SDL_Delay)을 피함 */'),
    # 소리 끔(이 휴대폰만): 섞은 소리를 0으로
    ('sdl/sound.c', '\t\tleftout += step;\n\t\trightout += step;\n\t}\n}',
     '\t\tleftout += step;\n\t\trightout += step;\n\t}\n\tif (jnb_web_muted)\n\t\tmemset(stream, 0, len);\n}'),
]


def patch_regex(text, path):
    """정규식이 필요한 큰 고침(gfx.c: 창·렌더러를 만들지 않음, 화면은 페이지가 그림)."""
    if path == 'sdl/gfx.c':
        pat = re.compile(r'\tlval = SDL_Init\(SDL_INIT_TIMER.*?(?=\tvinited = 1;)', re.S)
        new = ('\t(void) flags;\n'
               '\t/* 웹: SDL 창·렌더러를 만들지 않는다. 화면은 jnb_present()로 페이지가 그리고, SDL은 소리만 쓴다 */\n'
               '\tlval = SDL_Init(SDL_INIT_AUDIO);\n'
               '\tif (lval < 0)\n\t\tfprintf(stderr, "SDL ERROR: %s\\n", SDL_GetError());\n'
               '\tjnb_surface = SDL_CreateRGBSurface(0, screen_width, screen_height, 8, 0, 0, 0, 0);\n'
               '\tif (!jnb_surface) {\n\t\tfprintf(stderr, "SDL ERROR: %s\\n", SDL_GetError());\n\t\texit(EXIT_FAILURE);\n\t}\n\n')
        text, n = pat.subn(lambda m: new, text)
        assert n == 1, 'gfx.c open_screen 고침 실패'
        pat = re.compile(r'\tsurface = SDL_ConvertSurfaceFormat\(jnb_surface.*?SDL_RenderPresent\(sdlRenderer\);\n', re.S)
        text, n = pat.subn(lambda m: '\t(void) surface; /* 웹: 페이지가 jnb_present()로 그린다 */\n', text)
        assert n == 1, 'gfx.c flippage 고침 실패'
        text += '\n/* 웹: 화면(8비트)과 팔레트를 jnb_web.c에 넘긴다 */\nSDL_Surface *jnb_web_surface(void)\n{\n\treturn jnb_surface;\n}\n'
    if path == 'main.c':
        text += HASH_GAME
    return text


def env():
    e = dict(os.environ)
    em = os.path.join(EMSDK, 'upstream', 'emscripten')
    node = os.path.join(EMSDK, 'node', '24.19.0_64bit', 'bin')
    py = os.path.join(EMSDK, 'python', '3.13.3_64bit')
    e['PATH'] = os.pathsep.join([em, node, py, e['PATH']])
    e['EMSDK'] = EMSDK
    if os.path.isfile(os.path.join(EMSDK, '.emscripten')):
        e['EM_CONFIG'] = os.path.join(EMSDK, '.emscripten')
    if os.path.isfile(os.path.join(py, 'python.exe')):
        e['EMSDK_PYTHON'] = os.path.join(py, 'python.exe')
    if os.path.isfile(os.path.join(node, 'node.exe')):
        e['EMSDK_NODE'] = os.path.join(node, 'node.exe')
    return e


def make_work_src():
    src_w = os.path.join(WORK, 'src')
    if os.path.isdir(src_w):
        shutil.rmtree(src_w)
    os.makedirs(os.path.join(src_w, 'sdl'))
    names = [f for f in os.listdir(SRC) if f.endswith(('.c', '.h'))]
    names += ['sdl/' + f for f in os.listdir(os.path.join(SRC, 'sdl')) if f.endswith(('.c', '.h', '.xpm'))]
    files = {}
    for n in names:
        with open(os.path.join(SRC, n), encoding='utf-8', newline='') as f:
            files[n] = f.read()
    for path, old, new in PATCHES:
        c = files[path].count(old)
        assert c == 1, f'{path}: 고칠 곳이 {c}번 나옴 — {old[:60]!r}'
        files[path] = files[path].replace(old, new)
    for path in list(files):
        files[path] = patch_regex(files[path], path)
    for n, t in files.items():
        with open(os.path.join(src_w, n), 'w', encoding='utf-8', newline='') as f:
            f.write(t)
    for fn in ('jnb_web.c', 'jnb_lib.js'):
        shutil.copyfile(os.path.join(WEB, fn), os.path.join(src_w, fn))
    for fn in ('COPYING', 'AUTHORS', 'README.md'):
        if os.path.exists(os.path.join(SRC, fn)):
            shutil.copyfile(os.path.join(SRC, fn), os.path.join(src_w, fn))
    return src_w


def main():
    global EMSDK, EMCC
    import argparse
    ap = argparse.ArgumentParser(description='점프 앤 범프 한글판 웹 빌드')
    ap.add_argument('--from-src', help='이미 웹용으로 고친 소스 폴더(배포 저장소의 src)에서 바로 빌드한다(고치기·소스 공개 단계를 건너뜀)')
    ap.add_argument('--data', default=DAT, help='한글판 jumpbump.dat(배포 저장소에서는 site/game/jnb.data와 같은 파일)')
    ap.add_argument('--out', default=SITE_GAME, help='jnb.js·jnb.wasm·jnb.data를 둘 폴더')
    ap.add_argument('--emsdk', default=EMSDK, help='Emscripten SDK 폴더')
    a = ap.parse_args()
    EMSDK = os.path.abspath(a.emsdk)
    em = os.path.join(EMSDK, 'upstream', 'emscripten')
    EMCC = os.path.join(em, 'emcc.exe') if os.path.isfile(os.path.join(em, 'emcc.exe')) else os.path.join(em, 'emcc')
    dat, out_dir = os.path.abspath(a.data), os.path.abspath(a.out)
    if not os.path.isfile(dat):
        raise SystemExit(f'게임 데이터가 없습니다: {dat} (먼저 build.py)')
    if a.from_src:
        src_w = os.path.abspath(a.from_src)
        # 같은 폴더를 --out으로 줄 때 jnb.data를 자기 자신 위에 덮어쓰지 않게, 데이터를 임시로 복사해 둔다
        os.makedirs(out_dir, exist_ok=True)
        tmp_dat = os.path.join(out_dir, '_jumpbump_build.dat')
        shutil.copyfile(dat, tmp_dat)
        dat = tmp_dat
    else:
        src_w = make_work_src()
    os.makedirs(out_dir, exist_ok=True)
    # 출력 폴더에서 상대 경로로 내보낸다: jnb.js 안에 이 PC의 폴더 경로가 들어가지 않고, 어디서 빌드해도 같은 결과
    cwd = out_dir
    srcs = [os.path.join(src_w, s) for s in GAME_SOURCES] + [os.path.join(src_w, 'jnb_web.c')]
    cmd = [EMCC] + srcs + [
        '-O2', '-o', 'jnb.js', '-I' + src_w,
        '-Dstricmp=strcasecmp', '-Dstrnicmp=strncasecmp', '-DNDEBUG', '-DUSE_SDL', '-DUSE_SDL_MIXER=1',
        # 초기화 안 된 지역 변수를 0으로(휴대폰마다 다른 값이 들어가는 일을 막음, 결정론)
        '-ftrivial-auto-var-init=zero', '-fno-strict-aliasing', '-Wno-everything', '-Wimplicit-function-declaration',
        '-sUSE_SDL=2', '-sUSE_SDL_MIXER=2', '-sSDL2_MIXER_FORMATS=["mod"]',
        # 프레임 경계(intr_sysupdate)에서 멈춰 페이지로 돌아가기
        '-sASYNCIFY=1', '-sASYNCIFY_IGNORE_INDIRECT=1', '-sASYNCIFY_STACK_SIZE=65536',
        '--js-library', os.path.join(src_w, 'jnb_lib.js'),
        '-sDEFAULT_TO_CXX=1', '-sMODULARIZE=1', '-sEXPORT_NAME=createJNB', '-sENVIRONMENT=web,node',
        '-sALLOW_MEMORY_GROWTH=0', '-sINITIAL_MEMORY=67108864', '-sSTACK_SIZE=1048576',
        '-sINVOKE_RUN=0', '-sEXIT_RUNTIME=0',
        '-sEXPORTED_FUNCTIONS=' + ','.join(EXPORTS),
        '-sEXPORTED_RUNTIME_METHODS=callMain,HEAPU8,FS',
        '--preload-file', dat + '@/data/jumpbump.dat',
    ]
    print('emcc 실행 중…(처음이면 SDL2 포트를 받아 빌드하느라 오래 걸림)')
    try:
        r = subprocess.run(cmd, env=env(), cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    finally:
        if a.from_src:
            os.remove(dat)
    if r.returncode:
        raise SystemExit(f'빌드 실패\n{r.stdout[-6000:]}\n{r.stderr[-6000:]}')
    warn = [ln for ln in (r.stdout + r.stderr).splitlines() if 'warning' in ln or '>>>' in ln]
    if warn:
        print('경고:\n  ' + '\n  '.join(warn[:40]))
    if not a.from_src:
        publish_src(src_w)
    for fn in ('jnb.js', 'jnb.wasm', 'jnb.data'):
        p = os.path.join(out_dir, fn)
        print(f'  {fn}: {os.path.getsize(p):,}바이트  sha1 {hashlib.sha1(open(p, "rb").read()).hexdigest()[:12]}')


def publish_src(src_w):
    # GPL: 배포 저장소(모바일\)에 웹용으로 고친 소스 전부와 이 스크립트를 둔다
    pub = os.path.join(MOBILE, 'src')
    if os.path.isdir(pub):
        for n in os.listdir(pub):
            p = os.path.join(pub, n)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    shutil.copytree(src_w, pub, dirs_exist_ok=True)
    shutil.copyfile(os.path.abspath(__file__), os.path.join(pub, 'build_web.py'))
    shutil.copyfile(os.path.join(SRC, 'COPYING'), os.path.join(MOBILE, 'site', 'COPYING-GPL-2.0.txt'))


if __name__ == '__main__':
    main()
