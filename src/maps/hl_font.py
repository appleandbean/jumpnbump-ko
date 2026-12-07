"""BDF 비트맵 글꼴(Galmuri)과 팔레트 이미지에 글자를 찍는 도우미.

2026-12-06 재작성: Windows 재설치로 원래 파일이 사라져, 남은 build.py들의 호출 방식과
기존 빌드 결과(각 게임 `게임\\` 폴더)에 맞춰 다시 만들었다.

좌표 약속
- BDF.pixels(ch) -> (px, xo, top, w, h)
  px  : 글리프 상자 안의 켜진 픽셀 {(x, y)}, 상자 왼쪽 위가 (0, 0), y는 아래로 +.
  xo  : 상자 왼쪽 x(BBX x오프셋, 글자 원점 기준).
  top : 상자 윗변 y(베이스라인 기준, 위가 음수) = -(BBX y오프셋 + 높이).
  즉 글자 원점(펜 위치, 베이스라인)에서 본 픽셀 좌표는 (xo + x, top + y).
- BDF.glyphs[코드포인트] = (w, h, xo, yo, advance, rows). advance = DWIDTH x.
"""
import os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
GALMURI_DIR = os.path.normpath(os.path.join(HERE, '..', 'assets', 'fonts', 'galmuri'))


class BDF:
    """BDF 2.1 글꼴. 글리프 비트맵을 행(int, 왼쪽 비트가 MSB) 목록으로 들고 있다."""

    _cache = {}

    def __init__(self, path):
        self.path = path
        self.glyphs = {}
        self.ascent = self.descent = 0
        self.bbox = (0, 0, 0, 0)
        self._parse(path)

    @classmethod
    def galmuri(cls, name):
        """'Galmuri7', 'Galmuri9', 'Galmuri11', 'Galmuri11-Bold', 'Galmuri14' 등."""
        path = os.path.join(GALMURI_DIR, name + '.bdf')
        if path not in cls._cache:
            if not os.path.exists(path):
                raise FileNotFoundError(f'Galmuri 글꼴 파일이 없음: {path}')
            cls._cache[path] = cls(path)
        return cls._cache[path]

    def _parse(self, path):
        with open(path, encoding='latin-1') as f:
            lines = f.read().splitlines()
        i, n = 0, len(lines)
        while i < n:
            parts = lines[i].split()
            if not parts:
                i += 1
                continue
            key = parts[0]
            if key == 'FONTBOUNDINGBOX':
                self.bbox = tuple(int(v) for v in parts[1:5])
            elif key == 'FONT_ASCENT':
                self.ascent = int(parts[1])
            elif key == 'FONT_DESCENT':
                self.descent = int(parts[1])
            elif key == 'STARTCHAR':
                enc = adv = None
                bw = bh = bx = by = 0
                rows = []
                i += 1
                while i < n and not lines[i].startswith('ENDCHAR'):
                    p = lines[i].split()
                    if p and p[0] == 'ENCODING':
                        enc = int(p[1])
                        if enc == -1 and len(p) > 2:      # 'ENCODING -1 n' 대체 형식
                            enc = int(p[2])
                    elif p and p[0] == 'DWIDTH':
                        adv = int(p[1])
                    elif p and p[0] == 'BBX':
                        bw, bh, bx, by = (int(v) for v in p[1:5])
                    elif p and p[0] == 'BITMAP':
                        nbytes = (bw + 7) // 8
                        k = 0
                        while len(rows) < bh and i + 1 + k < n:
                            hexrow = lines[i + 1 + k].strip()
                            k += 1
                            if not hexrow or hexrow.startswith('COMMENT'):
                                continue
                            if hexrow.startswith('ENDCHAR'):
                                raise ValueError(f'{path}: 비트맵 행이 모자람(ENCODING {enc})')
                            # 짧게 적힌 행은 오른쪽을 0으로 채워 nbytes 바이트로 맞춘다
                            v = int(hexrow.ljust(nbytes * 2, '0')[:nbytes * 2], 16) if nbytes else 0
                            # 행 폭을 정확히 bw비트로: 바이트 단위 패딩 비트를 버린다
                            rows.append(v >> (nbytes * 8 - bw) if bw else 0)
                        i += k
                    i += 1
                if enc is not None and enc >= 0:
                    if adv is None:
                        adv = bw
                    self.glyphs[enc] = (bw, bh, bx, by, adv, tuple(rows))
            i += 1

    # ------------------------------------------------------------ 조회
    def has(self, ch):
        return ord(ch) in self.glyphs

    def advance(self, ch):
        return self.glyphs[ord(ch)][4]

    def pixels(self, ch):
        """(px, xo, top, w, h) — 모듈 설명 참고. 없는 글자는 KeyError."""
        cp = ord(ch)
        if cp not in self.glyphs:
            raise KeyError(f'글꼴에 없는 글자: {ch!r} (U+{cp:04X}) — {os.path.basename(self.path)}')
        w, h, xo, yo, adv, rows = self.glyphs[cp]
        px = {(x, y) for y, r in enumerate(rows) for x in range(w) if r >> (w - 1 - x) & 1}
        return px, xo, -(yo + h), w, h


def render_cell(font, ch, w=8, h=8, origin=(0, 0), bold=False):
    """w×h 칸에 글자 한 개를 그린 켜진 픽셀 목록 [(x, y)] (칸 왼쪽 위 = (0, 0)).

    origin = 칸 안에서 글자 '윗변·왼쪽'이 놓일 자리. 윗변은 글꼴의 한글 기준 글자('가')의
    윗변, 왼쪽은 글자 원점(펜 위치)이다. bold=True면 오른쪽으로 1px 겹쳐 가짜 굵게(8px 한글에는 쓰지 않는다).
    칸 밖으로 나가는 픽셀은 버린다.
    """
    px, xo, top, gw, gh = font.pixels(ch)
    ref_top = _ref_top(font)
    ox, oy = origin
    pts = {(ox + xo + x, oy + (top - ref_top) + y) for x, y in px}
    if bold:
        pts |= {(x + 1, y) for x, y in pts}
    return sorted((x, y) for x, y in pts if 0 <= x < w and 0 <= y < h)


def _ref_top(font):
    if not hasattr(font, '_ref_top_cache'):
        ref = '가' if font.has('가') else 'A'
        font._ref_top_cache = font.pixels(ref)[2]
    return font._ref_top_cache


# ---------------------------------------------------------------- 이미지 도우미
def cell_from_image(img, x0, y0, w, h, ink):
    """img의 (x0, y0) w×h 칸에서 ink 색 픽셀 좌표 집합(칸 기준)."""
    return {(x, y) for y in range(h) for x in range(w) if img.getpixel((x0 + x, y0 + y)) == ink}


def bbox_of(px):
    """픽셀 집합의 (x0, y0, x1, y1) — x1·y1은 끝 다음 칸. 비어 있으면 None."""
    if not px:
        return None
    xs = [x for x, _ in px]
    ys = [y for _, y in px]
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


def fill(img, box, color):
    """box=(x0, y0, x1, y1) 영역(끝 제외)을 color로 채운다."""
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        for x in range(x0, x1):
            img.putpixel((x, y), color)


def stamp(img, px, x, y, ink, shadow=None, shadow_off=(-1, 0)):
    """픽셀 집합 px를 (x, y)에 ink로 찍는다. shadow가 있으면 먼저 shadow_off만큼 옮겨 그림자를 찍는다."""
    if shadow is not None:
        dx, dy = shadow_off
        for a, b in px:
            img.putpixel((x + a + dx, y + b + dy), shadow)
    for a, b in px:
        img.putpixel((x + a, y + b), ink)


def find_subimage(img, tpl):
    """img 안에서 tpl과 픽셀이 완전히 같은 위치 [(x, y)] (왼쪽 위부터 행 순서)."""
    W, H = img.size
    w, h = tpl.size
    big = img.load()
    t = tpl.load()
    first = [t[x, 0] for x in range(w)]
    hits = []
    for y in range(H - h + 1):
        for x in range(W - w + 1):
            if any(big[x + i, y] != first[i] for i in range(w)):
                continue
            if all(big[x + i, y + j] == t[i, j] for j in range(1, h) for i in range(w)):
                hits.append((x, y))
    return hits


def preview(img, path, scale=2):
    """확대(최근접) PNG 미리보기를 저장한다."""
    out = img.convert('RGB').resize((img.width * scale, img.height * scale), Image.NEAREST)
    out.save(path)
    return out
