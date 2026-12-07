# -*- coding: utf-8 -*-
"""점프 앤 범프 추가 맵(데비안 jumpnbump-levels, GPL-2+)을 한글판 데이터로 만든다.

원작의 추가 맵 .dat는 게임 데이터 전체(메뉴·글꼴·토끼·소리 포함)를 통째로 담고 있다.
그대로 쓰면 메뉴와 글꼴이 영문 원본으로 돌아가므로, 한글판 jumpbump.dat를 바탕으로
  - 맵 쪽 항목(배경 level.pcx, 앞가림 mask.pcx, 배치 levelmap.txt, 맵이 바꾼 토끼·물건 그림·음악·효과음)은 맵 것을 쓰고
  - 메뉴(menu.pcx, menumask.pcx)·글꼴(font.gob)·조이스틱 보정(calib.dat)은 한글판 것을 그대로 둔다.
  - 배경 오른쪽 돌판의 영문 이름(DOTT/JIFFY/FIZZ/MIJJI)은 지우고 Galmuri7 한글 이름을 그린다.
몇 번을 돌려도 결과가 같다.

실행(개발 PC):
  py -B -I "D:\\한글화 프로젝트\\점프 앤 범프\\한글화작업\\build_maps.py"
배포 저장소(모바일\\src)에서:
  python src/maps/build_maps.py --data site/game/jnb.data --out site/game/maps
  (src/maps에 이 스크립트, 넣는 맵 10개의 원본 levels/<id>.dat.bz2, 데비안 저작권 파일, 글꼴 도우미 hl_font.py, Galmuri7.bdf가 함께 있다.
   원본 꾸러미 .deb에는 뺀 5개 맵도 들어 있어 배포 저장소에는 올리지 않는다)
"""
import argparse
import hashlib
import io
import os
import struct
import sys
import tarfile
import bz2
from collections import Counter

from PIL import Image

WORK = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(WORK)
DEB = os.path.join(WORK, '추가맵', 'jumpnbump-levels_20191112_all.deb')
DEB_SHA256 = '352ab8999449f648d85377d227f617e771b2c379296431cd68f62d45533ee1b3'
BASE_DAT = os.path.join(ROOT, '게임', 'data', 'jumpbump.dat')
OUT = os.path.join(ROOT, '모바일', 'site', 'game', 'maps')
SKILL_SCRIPTS = r'D:\한글화 프로젝트\.claude\skills\retro-game-localization\scripts'
HERE = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(ROOT, '모바일', 'src', 'maps')   # GPL: 배포 저장소에 함께 두는 변환 재료

# 넣는 맵(웹판 site/js/common.js MAPS와 같은 순서·이름이어야 한다)
MAPS = [
    ('blutopia', '블루토피아'),
    ('castle2', '성'),
    ('crystal2', '연필 그림'),
    ('green', '초록 언덕'),
    ('iceberg', '빙산'),
    ('newarena', '새 경기장'),
    ('rabtown', '토끼 마을'),
    ('stilts', '장대 마을'),
    ('terra', '정글'),
    ('topsy', '뒤죽박죽'),
]
# 뺀 맵: 다른 회사 게임의 캐릭터·그림을 그대로 따온 팬 맵(꾸러미의 GPL 표기와 별개로 그림의 권리는 원래 회사에 있다)
#   mariodm1·smb1(슈퍼 마리오), kirbydm1(커비), mslug3(메탈슬러그), bubble100(버블보블)
EXCLUDED = ['bubble100', 'kirbydm1', 'mariodm1', 'mslug3', 'smb1']
# 넣는 맵 원본(.dat, 압축 풀린 것)의 SHA256 — 꾸러미에서 꺼낸 것이든 levels/에 둔 것이든 이 값과 같아야 한다
LEVEL_SHA256 = {
    'blutopia': '97b0b36c75e91af235a14238bf11d06040c834fdbe4d3a0cd15d0ca2fec77fe4',
    'castle2': '9dc156888469a2557a4af642fb089e641da516ab3275f8f0810f9d9bc8a9ee61',
    'crystal2': '0f703d62328271b9f65a06053782c8f2ce5fc7a1f03bb0c500bd140112252732',
    'green': '85fd9341cddfc36bc4f83215c2bb9fcb5ef411e574525e0463cfaae1a9629e41',
    'iceberg': 'c6c6daaa63c1bdf25f8848b57821d13a642cb88a10597dff19756ecc22c60ed2',
    'newarena': '245ef46d2ae57a761f25d5aea3b9332875a409bdb7e6789a1fbdead1d461244b',
    'rabtown': '832e37ca7fcd3be8fe7ab316eb8654c51da379ed2890ee40cc4ff53199c297f9',
    'stilts': 'f97d09d1c219ca45541087acd13f365e45d69abc46724badcb47ab9dbd584227',
    'terra': 'a5ff9c1fb328cc148aeb180422666dba478339458b26e80e29a42790d4c7527d',
    'topsy': '727111cdf3b1f6c7a393911442d7aa058bacd2bef21202621c69dc28678226c2',
}

KEEP_BASE = {'menu.pcx', 'menumask.pcx', 'font.gob', 'calib.dat'}
NAMES = ['도트', '지피', '피즈', '미지']          # 1P~4P (번역표 translation.tsv의 돌판 이름과 같음)
PLATE_Y0 = [0, 64, 128, 192]
TEXT_X = (358, 384)       # 이름 글자를 찾는 가로 범위(돌판 왼쪽 테두리 x=355~357, 오른쪽 테두리 제외)
TEXT_ROWS = (20, 32)      # 돌판 위쪽 기준 이름 글자를 찾는 세로 범위(위: 토끼 그림 아래, 아래: 밑줄 위)
# 원작 돌판의 영문 이름 글자 자리(build.py PLATES와 같음): 줄 범위와 글자·그림자 색
TEMPLATE_MAP = 'blutopia'  # 돌판 이름 칸이 원작 level.pcx와 픽셀까지 같은 맵
TEMPLATE_ROWS = [(23, 30), (24, 30), (22, 29), (23, 30)]
TEMPLATE_ERASE = [{192, 193, 194, 199}, {64, 66, 68, 79}, {16, 21, 22, 25, 26, 31}, {16, 19, 216, 217, 223}]


def read_dat(b):
    n = struct.unpack_from('<i', b, 0)[0]
    out = []
    for i in range(n):
        nm, ofs, sz = struct.unpack_from('<12sii', b, 4 + i * 20)
        out.append((nm.split(b'\0')[0].decode('latin1').lower(), b[ofs:ofs + sz]))
    return out


def write_dat(entries):
    head = struct.pack('<i', len(entries))
    ofs = 4 + 20 * len(entries)
    body = b''
    for name, data in entries:
        head += struct.pack('<12sii', name.encode('latin1'), ofs + len(body), len(data))
        body += data
    return head + body


def deb_levels(path):
    b = open(path, 'rb').read()
    if hashlib.sha256(b).hexdigest() != DEB_SHA256:
        raise SystemExit(f'맵 꾸러미 SHA256이 다릅니다: {path}')
    p, levels = 8, {}
    assert b[:8] == b'!<arch>\n'
    while p < len(b):
        name = b[p:p + 16].decode().strip().rstrip('/')
        size = int(b[p + 48:p + 58])
        data = b[p + 60:p + 60 + size]
        p += 60 + size + (size & 1)
        if name.startswith('data.tar'):
            with tarfile.open(fileobj=io.BytesIO(data)) as t:
                for m in t.getmembers():
                    fn = os.path.basename(m.name)
                    if m.isfile() and fn.endswith('.dat.bz2'):
                        levels[fn[:-8]] = bz2.decompress(t.extractfile(m).read())
                    elif m.isfile() and fn.endswith('.dat'):
                        levels[fn[:-4]] = t.extractfile(m).read()
    return levels


def load_levels(deb, levels_dir):
    """넣는 맵 10개의 원본 .dat. 꾸러미(.deb)가 있으면 거기서, 없으면 levels/<id>.dat.bz2에서 읽고 SHA256을 확인한다."""
    if deb and os.path.exists(deb):
        allv = deb_levels(deb)
        got = {m: allv[m] for m, _ in MAPS}
    else:
        got = {m: bz2.decompress(open(os.path.join(levels_dir, m + '.dat.bz2'), 'rb').read()) for m, _ in MAPS}
    for m, b in got.items():
        if hashlib.sha256(b).hexdigest() != LEVEL_SHA256[m]:
            raise SystemExit(f'맵 원본 SHA256이 다릅니다: {m}')
    return got


def lum(pal, c):
    r, g, b = pal[c * 3:c * 3 + 3]
    return r * 3 + g * 6 + b


def green(pal, c):
    r, g, b = pal[c * 3:c * 3 + 3]
    return g > r + 24 and g > b + 24


def plate_template(pcx):
    """원작과 같은 돌판을 쓰는 맵(블루토피아)의 영문 이름 글자 자리: 돌판마다 {(x, 돌판 기준 y)}."""
    im = Image.open(io.BytesIO(pcx))
    im.load()
    out = []
    for y0, (r0, r1), erase in zip(PLATE_Y0, TEMPLATE_ROWS, TEMPLATE_ERASE):
        out.append({(x, y - y0) for y in range(y0 + r0, y0 + r1 + 1) for x in range(*TEXT_X)
                    if im.getpixel((x, y)) in erase})
    return out


def find_text(im, pal, y0, bg, mask):
    """돌판의 영문 이름 픽셀과 그 위치 종류를 찾는다.
    원작 돌판 꼴이면 틀(mask)을 위아래로 맞춰 본 자리(+그림자 자리)에서, 아니면 줄 단위로 찾는다."""
    def on(x, y):
        c = im.getpixel((x, y))
        return c != bg and not green(pal, c)
    best_d, best = 0, -1
    for d in range(-2, 3):
        k = sum(1 for x, y in mask if on(x, y0 + y + d))
        if k > best:
            best_d, best = d, k
    if best >= 0.9 * len(mask):
        area = {(x + dx, y + best_d + dy) for x, y in mask for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1))}
        tpx = [(x, y0 + y) for x, y in sorted(area) if TEXT_X[0] <= x < TEXT_X[1] and on(x, y0 + y)]
        return tpx, 'tmpl', best_d
    # 다른 꼴의 돌판(정글 맵 등): 글자가 있는 줄을 찾는다
    ys = range(y0 + TEXT_ROWS[0], y0 + TEXT_ROWS[1] + 1)
    rows = {y: [x for x in range(TEXT_X[0], 394) if on(x, y)] for y in ys}   # 가운데 맞춤 글자는 오른쪽으로 더 나간다
    # 밑줄처럼 가로로 길게 이어진 줄, 밑줄 끝 모서리처럼 몇 픽셀뿐인 줄은 글자가 아니다
    text_rows = [y for y, r in rows.items() if 4 <= len(r) < 22]
    run, cur = [], []
    for y in ys:
        cur = cur + [y] if y in text_rows else []
        if len(cur) > len(run):
            run = list(cur)
    if len(run) < 5:
        raise SystemExit(f'돌판(y={y0})의 이름 글자를 찾지 못했습니다(행 {text_rows})')
    return [(x, y) for y in run for x in rows[y]], 'rows', 0


def redraw_plates(pcx, font, mask, log):
    """돌판 4개의 영문 이름을 바탕색으로 지우고 한글 이름(본색 + 그림자)을 그린다."""
    im = Image.open(io.BytesIO(pcx))
    im.load()
    pal = im.getpalette()
    im = im.copy()
    im.putpalette(pal)
    for slot, y0 in enumerate(PLATE_Y0):
        region = [(x, y) for y in range(y0 + TEXT_ROWS[0], y0 + TEXT_ROWS[1] + 1) for x in range(*TEXT_X)]
        bg = Counter(im.getpixel(p) for p in region).most_common(1)[0][0]
        tpx, how, d = find_text(im, pal, y0, bg, mask[slot])
        cnt = Counter(im.getpixel(p) for p in tpx)
        # 원작 돌판 글자 = 본색(가장 많은 색) + 그림자(가장 어두운 색). 색이 하나뿐이면 그림자 없이
        main = [c for c, k in cnt.most_common() if k >= 5] or [cnt.most_common(1)[0][0]]
        shadow = min(main, key=lambda c: lum(pal, c)) if len(main) > 1 else None
        # 본색은 바탕·그림자와 충분히 구별되는 색 가운데 가장 많은 것(연필 그림 맵처럼 바탕과 비슷한 회색이 많으면 건너뜀)
        far = [c for c in main if c != shadow and abs(lum(pal, c) - lum(pal, bg)) >= 350
               and (shadow is None or lum(pal, c) - lum(pal, shadow) >= 350)]
        ink = far[0] if far else max((c for c in main if c != shadow), key=lambda c: abs(lum(pal, c) - lum(pal, bg)))
        xmin, xmax = min(x for x, _ in tpx), max(x for x, _ in tpx)
        ymin, ymax = min(y for _, y in tpx), max(y for _, y in tpx)
        for p in tpx:
            im.putpixel(p, bg)
        pix = set()
        for i, ch in enumerate(NAMES[slot]):
            gp, xo, top, w, h = font.pixels(ch)
            for x, y in gp:
                pix.add((i * 8 + xo + x, 7 + top + y))
        tw = max(x for x, _ in pix) + 1
        if how == 'tmpl':
            ox, oy = 359, y0 + 24 + d                 # 한글판 원작 맵과 같은 자리(build.py PLATE_TEXT_X/TOP)
        else:
            ox = (xmin + xmax + 1 - tw) // 2           # 가운데 맞춤
            h = ymax - ymin + 1
            oy = ymax - 6 if h >= 7 else ymin + (h - 7) // 2
        if shadow is not None:
            # 그림자는 오른쪽 아래가 바깥인 가장자리에만(build.py redraw_plates와 같은 이유)
            for x, y in pix:
                if (x + 1, y) in pix or (x, y + 1) in pix:
                    continue
                if (x + 1, y + 1) not in pix:
                    im.putpixel((ox + x + 1, oy + y + 1), shadow)
        for x, y in pix:
            im.putpixel((ox + x, oy + y), ink)
        log(f'    돌판 {slot + 1}({how}{d:+d}): 바탕 {bg} 글자 {ink} 그림자 {shadow} 지운 픽셀 {len(tpx)} '
            f'x{xmin}~{xmax} y{ymin - y0}~{ymax - y0} → {NAMES[slot]} ({ox},{oy - y0})')
    buf = io.BytesIO()
    im.save(buf, format='PCX')
    return buf.getvalue(), im


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    here_deb = os.path.join(HERE, os.path.basename(DEB))
    ap.add_argument('--deb', default=here_deb if os.path.exists(here_deb) else DEB, help='원본 꾸러미(없으면 --levels를 씀)')
    ap.add_argument('--levels', default=os.path.join(HERE, 'levels'), help='넣는 맵 원본 <id>.dat.bz2 폴더')
    ap.add_argument('--data', default=BASE_DAT, help='한글판 jumpbump.dat(배포 저장소에서는 site/game/jnb.data)')
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--font-dir', default=None, help='Galmuri BDF 폴더(기본: 스킬 폴더의 글꼴)')
    ap.add_argument('--preview', default=None, help='돌판 확인 그림(PNG)을 둘 폴더')
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    # 글꼴 도우미: 이 스크립트 옆(배포 저장소 src/maps)에 있으면 그것, 없으면 스킬 폴더의 것
    sys.path.insert(0, SKILL_SCRIPTS)
    sys.path.insert(0, HERE)
    import hl_font
    if a.font_dir:
        hl_font.GALMURI_DIR = a.font_dir
    elif os.path.exists(os.path.join(HERE, 'Galmuri7.bdf')):
        hl_font.GALMURI_DIR = HERE
    font = hl_font.BDF.galmuri('Galmuri7')

    levels = load_levels(a.deb, a.levels)
    base = read_dat(open(a.data, 'rb').read())
    base_names = [n for n, _ in base]
    os.makedirs(a.out, exist_ok=True)
    plates = []
    mask = plate_template(dict(read_dat(levels[TEMPLATE_MAP]))['level.pcx'])
    for mid, title in MAPS:
        lv = dict(read_dat(levels[mid]))
        missing = set(base_names) - set(lv)
        out, took = [], []
        for name, data in base:
            if name in KEEP_BASE or name in missing:
                out.append((name, data))
                continue
            if name == 'level.pcx':
                print(f'  {mid} ({title})')
                data, im = redraw_plates(lv[name], font, mask, print)
                plates.append(im.crop((352, 0, 400, 256)).convert('RGB'))
            else:
                data = lv[name]
            if data != dict(base)[name]:
                took.append(name)
            out.append((name, data))
        b = write_dat(out)
        dst = os.path.join(a.out, mid + '.dat')
        if not (os.path.exists(dst) and open(dst, 'rb').read() == b):
            with open(dst, 'wb') as f:
                f.write(b)
        print(f'    → {mid}.dat {len(b):,}바이트, 맵에서 가져온 항목: {" ".join(took)}')
    # 뺀 맵 이름의 옛 결과만 지운다(출력 폴더의 다른 파일은 건드리지 않음)
    for m in EXCLUDED:
        old = os.path.join(a.out, m + '.dat')
        if os.path.exists(old):
            os.remove(old)
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        sheet = Image.new('RGB', (48 * len(plates), 256))
        for i, p in enumerate(plates):
            sheet.paste(p, (i * 48, 0))
        sheet.resize((sheet.width * 3, sheet.height * 3), Image.NEAREST).save(os.path.join(a.preview, 'maps_plates.png'))
    print(f'추가 맵 {len(MAPS)}개 → {a.out}')
    if os.path.abspath(a.out) == os.path.abspath(OUT) and HERE == WORK:
        publish(hl_font)


def publish(hl_font):
    """배포 저장소(모바일/src/maps)에 다시 만들 수 있는 재료를 둔다(내용이 같으면 다시 쓰지 않음)."""
    os.makedirs(PUB, exist_ok=True)
    files = {
        'build_maps.py': os.path.abspath(__file__),
        'copyright.debian.txt': os.path.join(WORK, '추가맵', 'copyright.debian.txt'),
        'hl_font.py': hl_font.__file__,
        'Galmuri7.bdf': os.path.join(hl_font.GALMURI_DIR, 'Galmuri7.bdf'),
    }
    blobs = {name: open(src, 'rb').read() for name, src in files.items()}
    # 맵 원본은 넣는 10개만(꾸러미째 올리면 뺀 5개도 함께 퍼진다). bz2 9단계 — 같은 입력이면 같은 결과
    for m, b in load_levels(DEB, None).items():
        blobs[os.path.join('levels', m + '.dat.bz2')] = bz2.compress(b, 9)
    os.makedirs(os.path.join(PUB, 'levels'), exist_ok=True)
    for name, b in blobs.items():
        dst = os.path.join(PUB, name)
        if not (os.path.exists(dst) and open(dst, 'rb').read() == b):
            with open(dst, 'wb') as f:
                f.write(b)
    old_deb = os.path.join(PUB, os.path.basename(DEB))
    if os.path.exists(old_deb):
        os.remove(old_deb)
    print(f'재료 → {PUB}')


if __name__ == '__main__':
    main()
