# -*- coding: utf-8 -*-
"""(legacy/print/dd_print_lib.py 2026-12-14 확정본에서 옮김. 변경점은 표시 [dd])
디어도란 주문 인쇄용 카드 렌더러 — 편집기(deardoran-editor) 화면과 같은 크롭.

판형: 레드프린팅 포토카드 — 재단 54×86mm / 작업(도련 포함) 58×90mm, 300dpi
      → 페이지 685×1063px, 재단 영역은 사방 2mm(23.62px) 안쪽.

얼굴카드는 편집기 CSS 좌표계를 그대로 옮긴다(.face-card / .face-photo).
  · 카드 폭 = 637.8px(54mm) = 100cqw
  · 아치 사진틀: 폭 70.8cqw(=485/685), 높이 92.6cqw(=634/685), 위에서 28.6cqw(=196/685)
    — 실물 cocoa_arch 세트와 같은 넓은 아치 (좁히면 안 됨, 사용자 지시)
  · 틀 테두리 max(1px, .35cqw) #C9AE8E, 틀 배경 #F1EAD9
  · 모서리 반경 50%/25.3% (위), 9%/4.4% (아래)
  · 카드 테두리(림) inset 8.6cqw, 반경 6.7cqw, 두께 .29cqw #BFA382
사진 크롭(layoutPhoto 와 같은 식):
  base = max(틀W/imgW, 틀H/imgH); scale = base*zoom
  표시 크기 = img*scale, 중심 = 틀 중심 + (x*틀W, y*틀H)
정보카드는 cocoa_info_5rows(685×1063 기준) 값을 재단 영역에 맞춰 옮긴다.
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------- 판형 상수
DPI = 300
MM = DPI / 25.4                     # 11.811 px/mm
PAGE_W = int(round(58 * MM))        # 685
PAGE_H = int(round(90 * MM))        # 1063
BLEED = 2 * MM                      # 23.62
TRIM_W = 54 * MM                    # 637.80
TRIM_H = 86 * MM                    # 1015.75

PAPER = (250, 247, 240)             # #FAF7F0 카드 바탕
RIM = (191, 163, 130)               # #BFA382 카드 테두리
FRAME_BG = (241, 234, 217)          # #F1EAD9 아치 사진틀 배경
PHOTO_BG = (241, 234, 217)          # 투명 PNG 뒤에 깔 색(편집기 미리보기는 검정으로 JPEG 저장)
FRAME_EDGE = (201, 174, 142)        # #C9AE8E 아치틀 테두리
BAND = (239, 230, 216)              # #EFE6D8
LINE = (232, 220, 203)              # #E8DCCB
INK = (61, 44, 37)                  # #3D2C25
LAB = (143, 118, 94)                # #8F765E
BAND_BACK = (61, 44, 37)            # 뒷면 바탕 #3D2C25

# 카드 테두리(림) — 얼굴/정보 공통
RIM_INSET = 0.086 * TRIM_W          # 54.85px = 4.64mm
RIM_RADIUS = 0.067 * TRIM_W         # 42.73px = 3.62mm
RIM_WIDTH = max(1.0, 0.0029 * TRIM_W)   # 1.85px

# 아치 사진틀 — 실물 cocoa_arch 그대로 (685 기준 485×634px, 위 196px)
FW = 0.708 * TRIM_W                 # 451.56 (=485/685)
FH = 0.926 * TRIM_W                 # 590.60 (=634/685)
FL = BLEED + (TRIM_W - FW) / 2      # 가로 가운데
FY = BLEED + 0.286 * TRIM_W         # 위에서 196/685
FB = max(1.0, 0.0044 * TRIM_W)      # 2.83px 틀 테두리 (685 기준 3px)

# 정보카드(cocoa_info_5rows, 685×1063 좌표) → 재단 영역 배율
KX_STD, KY_STD = TRIM_W / 685.0, TRIM_H / 1063.0

S = 3                                # 슈퍼샘플 배율


# ---------------------------------------------------------------- 도형 유틸
def _row_extents(h, w, rx_t, ry_t, rx_b, ry_b, ox=0.0, oy=0.0):
    """아치형 라운드 사각형의 행별 [x0, x1) 연속 좌표."""
    ys = np.arange(h) + 0.5
    x0 = np.zeros(h, np.float64)
    x1 = np.full(h, float(w), np.float64)
    if ry_t > 0:
        m = ys < ry_t
        if m.any():
            t = np.clip(1 - ((ry_t - ys[m]) / ry_t) ** 2, 0, 1)
            x0[m] = w / 2 - (w / 2) * np.sqrt(t)
            x1[m] = w - x0[m]
    if ry_b > 0:
        m = ys > h - ry_b
        if m.any():
            dy = ys[m] - (h - ry_b)
            e = rx_b * (1 - np.sqrt(np.clip(1 - (dy / ry_b) ** 2, 0, 1)))
            x0[m] = e
            x1[m] = w - e
    return x0 + ox, x1 + ox


def arch_mask(canvas_w, canvas_h, x, y, w, h, rx_t, ry_t, rx_b, ry_b):
    """canvas 전체 크기의 0~1 커버리지 마스크."""
    x0, x1 = _row_extents(h, w, rx_t, ry_t, rx_b, ry_b, ox=x, oy=y)
    xs = np.arange(canvas_w)[None, :]
    cov = np.clip(np.minimum(x1[:, None], xs + 1.0) - np.maximum(x0[:, None], xs), 0, 1)
    m = np.zeros((canvas_h, canvas_w), np.float32)
    yi = int(round(y))
    a, b = max(0, yi), min(canvas_h, yi + h)
    if b > a:
        m[a:b] = cov[a - yi:b - yi]
    return m


def rounded_rect_mask(canvas_w, canvas_h, x, y, w, h, r, ss=1, lw=None):
    """균일 반경 라운드 사각형(테두리용). lw=None 이면 채움."""
    im = Image.new('L', (canvas_w * ss, canvas_h * ss), 0)
    d = ImageDraw.Draw(im)
    box = [x * ss, y * ss, (x + w) * ss - 1, (y + h) * ss - 1]
    if lw is None:
        d.rounded_rectangle(box, radius=r * ss, fill=255)
    else:
        d.rounded_rectangle(box, radius=r * ss, outline=255, width=max(1, int(round(lw * ss))))
    if ss != 1:
        im = im.resize((canvas_w, canvas_h), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0


def frame_masks(ss=S):
    """(photo clip, frame ring) — ss 배율 페이지 좌표계 커버리지 마스크."""
    W, H = PAGE_W * ss, PAGE_H * ss
    w, h = FW * ss, FH * ss
    b = FB * ss
    rx_t, ry_t = 0.5 * w, 0.5 * w           # 위는 반원
    rx_b, ry_b = 0.2268 * w, 0.1735 * h     # 아래 모서리 110/485, 110/634
    outer = arch_mask(W, H, FL * ss, FY * ss, int(round(w)), int(round(h)),
                      rx_t, ry_t, rx_b, ry_b)
    inner = arch_mask(W, H, (FL + FB) * ss, (FY + FB) * ss,
                      int(round(w - 2 * b)), int(round(h - 2 * b)),
                      rx_t - b, ry_t - b, rx_b - b, ry_b - b)
    ring = np.clip(outer - inner, 0, 1)
    return inner, ring


def apply_mask(img_rgb, mask, color):
    """mask 커버리지로 color 를 덮어쓴다."""
    a = np.asarray(img_rgb, np.float32)
    m = mask[..., None]
    out = a * (1 - m) + np.array(color, np.float32) * m
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), 'RGB')


# ---------------------------------------------------------------- 얼굴카드
def photo_placement(img_w, img_h, zoom, ox, oy, border_box=True):
    """편집기 layoutPhoto 와 같은 배치. 페이지 좌표 (left, top, disp_w, disp_h)."""
    scale = max(FW / img_w, FH / img_h) * zoom
    dw, dh = img_w * scale, img_h * scale
    cx, cy = FL + FW / 2.0, FY + FH / 2.0
    return cx + ox * FW - dw / 2.0, cy + oy * FH - dh / 2.0, dw, dh


def render_face(src, zoom=1.0, ox=0.0, oy=0.0):
    W, H = PAGE_W * S, PAGE_H * S
    card = Image.new('RGB', (W, H), PAPER)

    # 카드 테두리(림)
    rim = rounded_rect_mask(W, H, (BLEED + RIM_INSET) * S, (BLEED + RIM_INSET) * S,
                            (TRIM_W - 2 * RIM_INSET) * S, (TRIM_H - 2 * RIM_INSET) * S,
                            RIM_RADIUS * S, ss=1, lw=RIM_WIDTH * S)
    card = apply_mask(card, rim, RIM)

    # 아치 사진틀 + 사진
    clip, ring = frame_masks()

    card = apply_mask(card, clip, FRAME_BG)      # 틀 배경(사진 뒤 크림)

    im = Image.open(src)
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        base = Image.new('RGBA', im.size, PHOTO_BG + (255,))
        base.alpha_composite(im)
        im = base.convert('RGB')
    else:
        im = im.convert('RGB')

    left, top, dw, dh = photo_placement(im.width, im.height, zoom, ox, oy)
    tw, th = max(1, int(round(dw * S))), max(1, int(round(dh * S)))
    photo = im.resize((tw, th), Image.LANCZOS)
    layer = Image.new('RGB', (W, H), PHOTO_BG)
    layer.paste(photo, (int(round(left * S)), int(round(top * S))))
    photo_m = np.asarray(layer, np.float32) * clip[..., None]
    card_arr = np.asarray(card, np.float32)
    card = Image.fromarray(np.clip(card_arr * (1 - clip[..., None]) + photo_m + 0.5, 0, 255)
                           .astype(np.uint8), 'RGB')

    # 아치 틀 테두리
    card = apply_mask(card, ring, FRAME_EDGE)

    return card.resize((PAGE_W, PAGE_H), Image.LANCZOS), dict(
        left=left, top=top, disp_w=dw, disp_h=dh,
        cover_scale=max(FW / im.width, FH / im.height))


# ---------------------------------------------------------------- 정보카드
def _font(path, size):
    return ImageFont.truetype(path, max(1, int(round(size * S))))


def _label_w(font, text, track):
    return sum(font.getlength(c) for c in text) / S + track * (len(text) - 1)


def info_layout():
    """cocoa_info_5rows 좌표 → 페이지 좌표(mm/px) 변환값."""
    def gx(v):
        return BLEED + v * KX_STD

    def gy(v):
        return BLEED + v * KY_STD

    d = dict(
        x0=gx(96), x1=gx(589), list_top=gy(484), list_bottom=gy(484 + 4 * 110), rh=110 * KY_STD,
        pill_cx=PAGE_W / 2.0, pill_cy=gy(272),
        pill_w=436 * KX_STD, pill_h=160 * KY_STD,
        fs_name=94 * KX_STD, track=3 * KX_STD,
        fs_lab=35 * KX_STD, track_lab=3 * KX_STD,
        fs_sub=32 * KX_STD, sub_gap=6 * KX_STD,
        fs_val_max=48 * KX_STD, fs_val_min=36 * KX_STD,
        min_gap=36 * KX_STD,   # 값과 라벨 사이 최소 여유(약 3mm, 가장 긴 값 기준)
    )
    return d


def info_rows(p):
    """편집기 infoRowsHTML 과 같게, 값이 빈 줄은 그리지 않는다(생일은 항상)."""
    rows = [('생일', p['birth'], '(양)' if p['cal'] == '양' else '(음)'),
            ('관계', p['rel'], None),
            ('직업', p['job'], None),
            ('특징', p['trait'], None)]
    return [r for r in rows if (r[1] or '').strip()]


def common_value_size(people, L, font_sb):
    flab = ImageFont.truetype(font_sb, max(1, int(round(L['fs_lab'] * S))))
    lab_max = max(_label_w(flab, lab, L['track_lab'])
                  for q in people for lab, _, _ in info_rows(q))
    lim = (L['x1'] - L['x0']) - lab_max - L['min_gap']
    fsub = ImageFont.truetype(font_sb, max(1, int(round(L['fs_sub'] * S))))
    need = []
    for p in people:
        for _, v, sub in info_rows(p):
            w = 0
            for s in range(int(round(L['fs_val_max'])), 19, -1):
                f = ImageFont.truetype(font_sb, max(1, int(round(s * S))))
                w = f.getlength(v) / S + ((L['sub_gap'] + fsub.getlength(sub) / S) if sub else 0)
                if w <= lim:
                    break
            need.append(s)
    return min(need), lim


def info_name_size(name, font_sb, L=None):
    """[dd] 정보카드 이름 배지 글자 크기(px).
    편집기 nameFontSize() 와 같은 비율로 줄이고(4자 12.4 · 5자 11.4 · 6자 이상 10.2 / 기본 13.4cqw),
    그래도 배지 안쪽 폭(63.6cqw - 좌우 3cqw)을 넘으면 넘지 않을 때까지 더 줄인다(말줄임 없음)."""
    L = L or info_layout()
    n = len(name.strip())
    ratio = 1.0
    if n >= 6:
        ratio = 10.2 / 13.4
    elif n == 5:
        ratio = 11.4 / 13.4
    elif n == 4:
        ratio = 12.4 / 13.4
    fs = L['fs_name'] * ratio
    room = L['pill_w'] - 2 * 3 * (TRIM_W / 100.0)
    while fs > 8:
        f = ImageFont.truetype(font_sb, max(1, int(round(fs * S))))
        w = sum(f.getlength(c) for c in name) / S + L['track'] * (len(name) - 1)
        if w <= room:
            break
        fs -= 0.5
    return fs


def render_info(p, fsize, font_sb, font_md, fs_name=None):
    L = info_layout()
    if fs_name is not None:  # [dd] 긴 이름은 배지 글자를 줄인다
        L['fs_name'] = fs_name
    W, H = PAGE_W * S, PAGE_H * S
    im = Image.new('RGB', (W, H), PAPER)
    d = ImageDraw.Draw(im)

    rim = rounded_rect_mask(W, H, (BLEED + RIM_INSET) * S, (BLEED + RIM_INSET) * S,
                            (TRIM_W - 2 * RIM_INSET) * S, (TRIM_H - 2 * RIM_INSET) * S,
                            RIM_RADIUS * S, ss=1, lw=RIM_WIDTH * S)
    im = apply_mask(im, rim, RIM)
    d = ImageDraw.Draw(im)

    # 이름 배지
    cx, cy = L['pill_cx'], L['pill_cy']
    d.rounded_rectangle([(cx - L['pill_w'] / 2) * S, (cy - L['pill_h'] / 2) * S,
                         (cx + L['pill_w'] / 2) * S, (cy + L['pill_h'] / 2) * S],
                        radius=L['pill_h'] / 2 * S, fill=BAND, outline=RIM,
                        width=max(1, int(round(3 * KX_STD * S))))
    fname = _font(font_sb, L['fs_name'])
    adv = [fname.getlength(ch) for ch in p['name']]
    tw = sum(adv) + L['track'] * S * (len(p['name']) - 1)
    cap = int(L['fs_name'] * S * 2.4)
    base = int(L['fs_name'] * S * 1.4)
    pad = 240
    tmp = Image.new('L', (int(tw) + pad * 2, cap), 0)
    td = ImageDraw.Draw(tmp)
    x = pad
    for ch in p['name']:
        td.text((x, base), ch, font=fname, fill=255, anchor='ls')
        x += fname.getlength(ch) + L['track'] * S
    bb = tmp.getbbox()
    iw, ih = bb[2] - bb[0], bb[3] - bb[1]
    px = cx * S - iw / 2 - (bb[0] - pad)
    py = cy * S - ih / 2 - (bb[1] - base)
    x = px
    for ch in p['name']:
        d.text((x, py), ch, font=fname, fill=INK, anchor='ls')
        x += fname.getlength(ch) + L['track'] * S

    # 정보 4줄
    flab = _font(font_md, L['fs_lab'])
    fsub = _font(font_sb, L['fs_sub'])
    fval = _font(font_sb, fsize)
    rows = info_rows(p)
    # .ic-rows{margin-top:auto} — 줄 수와 상관없이 아래 여백(20.3cqw)에 붙는다
    list_top = L['list_bottom'] - len(rows) * L['rh']
    rep = []
    for i, (lab, val, sub) in enumerate(rows):
        row_cy = list_top + L['rh'] / 2 + i * L['rh']
        lx = L['x0'] * S
        for ch in lab:
            bb1 = d.textbbox((0, 0), ch, font=flab)
            d.text((lx, row_cy * S - (bb1[3] - bb1[1]) / 2 - bb1[1]), ch, font=flab, fill=LAB)
            lx += flab.getlength(ch) + L['track_lab'] * S
        wv = fval.getlength(val)
        wsub = (L['sub_gap'] * S + fsub.getlength(sub)) if sub else 0
        vx = L['x1'] * S - wv - wsub
        vb = d.textbbox((0, 0), val, font=fval)
        d.text((vx, row_cy * S - (vb[3] - vb[1]) / 2 - vb[1]), val, font=fval, fill=INK)
        if sub:
            sb = d.textbbox((0, 0), sub, font=fsub)
            d.text((vx + wv + L['sub_gap'] * S, row_cy * S - (sb[3] - sb[1]) / 2 - sb[1]),
                   sub, font=fsub, fill=INK)
        gap = vx / S - (L['x0'] + _label_w(flab, lab, L['track_lab']))
        rep.append(dict(lab=lab, val=val, gap=round(gap, 1), right=round((vx + wv + wsub) / S, 1)))
        if i:
            d.line([L['x0'] * S, (list_top + i * L['rh']) * S,
                    L['x1'] * S, (list_top + i * L['rh']) * S],
                   fill=LINE, width=max(1, int(round(2 * KX_STD * S))))

    out = im.resize((PAGE_W, PAGE_H), Image.LANCZOS)
    return out, rep


# ---------------------------------------------------------------- 뒷면
def render_back(art_path):
    art = Image.open(art_path).convert('RGB')
    W, H = PAGE_W, PAGE_H
    page = Image.new('RGB', (W, H), BAND_BACK)
    # object-fit: cover (54×86 박스에 맞춤 → 좌우 1.3% 크롭)
    sc = max(TRIM_W / art.width, TRIM_H / art.height)
    dw, dh = int(round(art.width * sc)), int(round(art.height * sc))
    a = art.resize((dw, dh), Image.LANCZOS)
    ox, oy = int(round((dw - TRIM_W) / 2)), int(round((dh - TRIM_H) / 2))
    a = a.crop((ox, oy, ox + int(round(TRIM_W)), oy + int(round(TRIM_H))))
    page.paste(a, (int(round(BLEED)), int(round(BLEED))))
    return page
