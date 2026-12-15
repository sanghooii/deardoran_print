# -*- coding: utf-8 -*-
"""채팅 전송용 미리보기 PNG · 타공 가이드(참고용) 생성."""
import os

from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "pages")
SERIF = "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.otf"

# 3x 원본(3414px 폭) → 채팅용 2x(2276px 폭, 약 192dpi)
WEB_W = 2276


def web(src, dst):
    im = Image.open(os.path.join(SRC, src)).convert("RGB")
    h = round(im.height * WEB_W / im.width)
    im.resize((WEB_W, h), Image.LANCZOS).save(dst, optimize=True)
    print(" ", os.path.basename(dst), im.size, "→", (WEB_W, h), f"{os.path.getsize(dst)/1e6:.2f}MB")


PICKS = [
    ("page-00.png", "page-00-cover.png"),
    ("page-06.png", "page-06-june-appa.png"),
    ("page-07.png", "page-07-july-grandma.png"),
    ("page-09.png", "page-09-september-mom.png"),
    ("page-12.png", "page-12-december.png"),
]
for s, d in PICKS:
    web(s, os.path.join(BASE, d))

# ── 타공 가이드 (참고용, 인쇄본에는 없음) ───────────────────
base = Image.open(os.path.join(SRC, "page-07.png")).convert("RGB")
W, H = base.size
ppm = W / 301.0                     # px per mm
ghost = Image.blend(base, Image.new("RGB", base.size, "white"), 0.72)
im = ghost.copy()
d = ImageDraw.Draw(im)
BLUE = (28, 94, 168)
RED = (196, 62, 40)
GREEN = (24, 120, 84)
FT = ImageFont.truetype(SERIF, 38)
FS = ImageFont.truetype(SERIF, 40)

# 작업 사이즈(도련 포함) 테두리 · 재단선
m = 2 * ppm
d.rectangle([2, 2, W - 3, H - 3], outline=GREEN, width=4)
d.rectangle([m, m, W - m, H - m], outline=BLUE, width=4)

# 타공: 상단 끝에서 6mm, 지름 6mm
cx, cy, r = W / 2, 8 * ppm, 3 * ppm
d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=RED, width=6)
d.line([cx - 60, cy, cx + 60, cy], fill=RED, width=3)
d.line([cx, cy - 60, cx, cy + 60], fill=RED, width=3)

# 상단 안전 여백 24mm
sz = 24 * ppm
d.line([0, sz, W, sz], fill=RED, width=4)
d.rectangle([0, 0, W, sz], outline=RED, width=3)

# 안전 여백 안쪽(실제 요소가 시작되는 곳)
im2 = ImageDraw.Draw(im)
im2.line([0, 26 * ppm, W, 26 * ppm], fill=(120, 120, 120), width=2)

def mm(x, y):
    return x * ppm, y * ppm

def tag(xy, text, color, pad=14):
    bb = d.textbbox((0, 0), text, font=FT)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    x, y = xy
    d.rectangle([x - pad, y - pad, x + w + pad, y + h + pad], fill=(255, 255, 255),
                outline=color, width=2)
    d.text((x, y), text, font=FT, fill=color)

tag(mm(cx / ppm + 9, 3.0), "타공 Ø6mm · 상단 끝에서 6mm", RED)
tag(mm(8, 3.0), "작업 301×424mm · 재단 297×420mm · 사방 도련 2mm", GREEN)
tag(mm(8, 13.0), "상단 24mm는 비워 둠 — 로고·글자 없음 (요소는 26mm부터)", RED)
tag(mm(8, 416.5), "※ 위치 확인용 이미지입니다. 인쇄 PDF 에는 타공 구멍·가이드선이 들어가지 않습니다.", RED)

out = os.path.join(BASE, "preview-punch-guide.png")
im.resize((WEB_W, round(H * WEB_W / W)), Image.LANCZOS).save(out, optimize=True)
print("guide", out, f"{os.path.getsize(out)/1e6:.2f}MB")

# ── 첫 페이지 PDF 와 동일한 크기의 인쇄 미리보기(선 없음) ──
print("done")
