# -*- coding: utf-8 -*-
"""카드 부품: 이름·호칭 명패, 질문 카드, 뒷면 (편집기 style.css 실측 좌표).

legacy/print/build_dd_9280_9823.py 의 같은 함수를 옮겼다. 변경점은 [dd] 표시:
  - 명패 글자 크기: 6자 이상 9.6cqw (편집기 faceCardHTML 규칙), 64cqw 를 넘으면 더 줄임
  - 경로: assets/ 기준
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import cardlib as L
from .paths import BACK_ART, FONT_SB, FONT_BD, FONT_RG, FONT_Q

CQ = L.TRIM_W / 100.0
SS = 3          # 명패·질문카드 슈퍼샘플 배율

# Chrome 이 쓰는 폰트 세로 기준(2026-12-14 canvas 실측, em 대비)
PRET_A, PRET_D = 25 / 25.868, 6 / 25.868      # fontBoundingBoxAscent/Descent
NOTO_A, NOTO_D = 67 / 58.3219, 17 / 58.3219


def cq(v):
    """cqw 값 → 페이지 px."""
    return v * CQ


# ---------------------------------------------------------------- 이름 명패
PLATE_MAX_W = 64.0   # .fp-name max-width 64cqw


def plate_metrics(name, fs=None):
    """(.fp-name) 기하 — style.css 값 그대로, 반환 단위는 cqw.
    [dd] fs: 글자 크기(cqw). None 이면 편집기 규칙(6자 이상 9.6, 그 외 11.6)."""
    if fs is None:
        fs = 9.6 if len(name.strip()) >= 6 else 11.6
    ls = 0.02 * fs                                   # letter-spacing .02em
    pad_h, pad_v = 5.4, 2.2
    bw = max(1.0 / CQ, 0.42)                         # max(1px, .42cqw) → cqw
    f = ImageFont.truetype(FONT_SB, int(round(fs * CQ * SS)))
    adv = [f.getlength(ch) / (CQ * SS) for ch in name]
    text_w = sum(adv) + len(name) * ls               # CSS letter-spacing 은 마지막 글자 뒤에도 붙는다
    w = text_w + 2 * pad_h + 2 * bw
    h = 1.12 * fs + 2 * pad_v + 2 * bw               # line-height 1.12
    top = 114.0                                      # 아치 하단(121.2cqw)에 약 40% 걸치도록 실물 카드 비율로 상향
    return dict(fs=fs, ls=ls, pad_h=pad_h, pad_v=pad_v, bw=bw, text_w=text_w,
                w=w, h=h, left=(100 - w) / 2, top=top)


def plate_fit(name):
    """[dd] 편집기는 64cqw 를 넘으면 말줄임하지만, 인쇄물은 글자를 줄여 전부 넣는다."""
    m = plate_metrics(name)
    shrunk = False
    while m['w'] > PLATE_MAX_W and m['fs'] > 6.0:
        m = plate_metrics(name, round(m['fs'] - 0.2, 2))
        shrunk = True
    return m, shrunk


def render_plate(name):
    """이름 명패 이미지(RGBA) — 페이지 px 크기."""
    m, _ = plate_fit(name)
    w_px, h_px = int(round(cq(m['w']))), int(round(cq(m['h'])))
    W, H = w_px * SS, h_px * SS
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bw = cq(m['bw']) * SS
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=H / 2, fill=(239, 230, 216, 255),
                        outline=(191, 163, 130, 255), width=max(1, int(round(bw))))
    fs = cq(m['fs']) * SS
    f = ImageFont.truetype(FONT_SB, int(round(fs)))
    lh = 1.12 * fs
    a, de = PRET_A * fs, PRET_D * fs
    base = bw + cq(m['pad_v']) * SS + (lh - (a + de)) / 2 + a
    x = bw + cq(m['pad_h']) * SS
    for ch in name:
        d.text((x, base), ch, font=f, fill=(61, 44, 37, 255), anchor='ls')
        x += f.getlength(ch) + cq(m['ls']) * SS
    return im.resize((w_px, h_px), Image.LANCZOS), m


def render_name_face(src, zoom, ox, oy, name):
    """얼굴 카드(이름 명패 포함) 685×1063."""
    card, info = L.render_face(src, zoom, ox, oy)
    plate, m = render_plate(name)
    card = card.convert('RGBA')
    card.alpha_composite(plate, (int(round(L.BLEED + cq(m['left']))),
                                 int(round(L.BLEED + cq(m['top'])))))
    return card.convert('RGB'), dict(info, plate=dict(w=round(m['w'], 2), h=round(m['h'], 2),
                                                      top=round(m['top'], 2),
                                                      left=round(m['left'], 2)))


# ---------------------------------------------------------------- 질문 카드
Q_MARK, Q_LABEL, Q_SUB = '?', '질문 카드', '남는 칸은 질문 카드로'


def dashed_round_rect(d, box, radius, width, fill, dash=3.0, gap=2.0):
    """CSS dashed 라운드 사각형(Chrome 관측: dash 3×굵기, gap 2×굵기)."""
    x0, y0, x1, y1 = box
    pts = []
    # 위/아래 직선 + 좌우 직선 + 네 모서리 원호를 순서대로 샘플링
    r = radius
    steps = 48

    def arc(cx, cy, a0, a1):
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            pts.append((cx + r * np.cos(t), cy + r * np.sin(t)))

    pts.append((x0 + r, y0))
    pts.append((x1 - r, y0))
    arc(x1 - r, y0 + r, -np.pi / 2, 0)
    pts.append((x1, y0 + r))
    pts.append((x1, y1 - r))
    arc(x1 - r, y1 - r, 0, np.pi / 2)
    pts.append((x1 - r, y1))
    pts.append((x0 + r, y1))
    arc(x0 + r, y1 - r, np.pi / 2, np.pi)
    pts.append((x0, y1 - r))
    pts.append((x0, y0 + r))
    arc(x0 + r, y0 + r, np.pi, 1.5 * np.pi)
    pts.append((x0 + r, y0))

    segs = [(pts[i], pts[i + 1], float(np.hypot(pts[i + 1][0] - pts[i][0],
                                                pts[i + 1][1] - pts[i][1])))
            for i in range(len(pts) - 1)]
    total = sum(s[2] for s in segs)
    period = dash * width + gap * width
    t = 0.0
    acc = 0.0
    idx = 0
    drawn = 0
    while t < total:
        on_start, on_end = t, min(t + dash * width, total)
        # on 구간을 선분 단위로 그린다
        pos = 0.0
        for (p, q, ln) in segs:
            if ln == 0:
                continue
            seg_start, seg_end = pos, pos + ln
            pos = seg_end
            a = max(on_start, seg_start)
            b = min(on_end, seg_end)
            if b <= a:
                continue
            f0 = (a - seg_start) / ln
            f1 = (b - seg_start) / ln
            d.line([(p[0] + (q[0] - p[0]) * f0, p[1] + (q[1] - p[1]) * f0),
                    (p[0] + (q[0] - p[0]) * f1, p[1] + (q[1] - p[1]) * f1)],
                   fill=fill, width=max(1, int(round(width))))
        drawn += 1
        t += period
    return drawn


def render_question():
    """질문 카드 1종 685×1063 (.q-card)."""
    W, H = L.PAGE_W * SS, L.PAGE_H * SS
    im = Image.new('RGB', (W, H), L.PAPER)
    d = ImageDraw.Draw(im)
    # 카드 림
    rim = L.rounded_rect_mask(W, H, (L.BLEED + L.RIM_INSET) * SS, (L.BLEED + L.RIM_INSET) * SS,
                              (L.TRIM_W - 2 * L.RIM_INSET) * SS, (L.TRIM_H - 2 * L.RIM_INSET) * SS,
                              L.RIM_RADIUS * SS, ss=1, lw=L.RIM_WIDTH * SS)
    im = L.apply_mask(im, rim, L.RIM)
    d = ImageDraw.Draw(im)

    # .q-in — inset 12cqw, 점선 테두리 .29cqw, 반경 6.7cqw, 바탕 #F1EAD9
    inset, bw, radius = cq(12), max(1.0, cq(0.29)), cq(6.7)
    x0, y0 = L.BLEED + inset, L.BLEED + inset
    x1, y1 = L.BLEED + L.TRIM_W - inset, L.BLEED + L.TRIM_H - inset
    d.rounded_rectangle([x0 * SS, y0 * SS, x1 * SS, y1 * SS], radius=radius * SS,
                        fill=L.FRAME_BG, outline=None)
    dashes = dashed_round_rect(d,
                               (x0 * SS + bw * SS / 2, y0 * SS + bw * SS / 2,
                                x1 * SS - bw * SS / 2, y1 * SS - bw * SS / 2),
                               (radius - bw / 2) * SS, bw * SS, L.FRAME_EDGE)

    # 세로 가운데 정렬 스택 — gap 2.4cqw, line-height 1.55(본문) / mark 는 1
    fs_mark, fs_lab, fs_sub = 30.0, 7.4, 4.0
    lh_mark, lh_lab, lh_sub = 1.0, 1.55, 1.55
    h_mark, h_lab, h_sub = fs_mark * lh_mark, fs_lab * lh_lab, fs_sub * lh_sub
    gap = 2.4
    total = h_mark + gap + h_lab + gap + h_sub
    top = 12 + (159.2593 - 24 - total) / 2          # 카드 위쪽 기준 cqw
    inner_w = 100 - 24
    cx = L.BLEED + L.TRIM_W / 2

    def draw_text(text, fs, lh, item_top, font_path, a_r, d_r, color, track_em=0.0):
        fs_px = cq(fs) * SS
        f = ImageFont.truetype(font_path, int(round(fs_px)))
        lh_px = cq(fs * lh) * SS                # lh 는 배수(line-height) — 길이(cqw)로 환산
        a, de = a_r * fs_px, d_r * fs_px
        base = L.BLEED * SS + cq(item_top) * SS + (lh_px - (a + de)) / 2 + a
        ls = track_em * fs_px
        adv = [f.getlength(ch) for ch in text]
        tw = sum(adv) + len(text) * ls
        x = cx * SS - tw / 2
        for ch, a_ in zip(text, adv):
            d.text((x, base), ch, font=f, fill=color, anchor='ls')
            x += a_ + ls

    draw_text(Q_MARK, fs_mark, lh_mark, top, FONT_Q, NOTO_A, NOTO_D, L.FRAME_EDGE)
    draw_text(Q_LABEL, fs_lab, lh_lab, top + h_mark + gap, FONT_BD, PRET_A, PRET_D,
              L.LAB, track_em=0.04)
    draw_text(Q_SUB, fs_sub, lh_sub, top + h_mark + gap + h_lab + gap, FONT_RG, PRET_A, PRET_D,
              (154, 133, 112))

    out = im.resize((L.PAGE_W, L.PAGE_H), Image.LANCZOS)
    return out, dict(mark_top=round(top, 2), label_top=round(top + h_mark + gap, 2),
                     sub_top=round(top + h_mark + gap + h_lab + gap, 2), dashes=dashes)


# ---------------------------------------------------------------- 뒷면
def render_back():
    """card-back.png 는 이미 685×1063(58×90mm 300dpi) 인쇄 원본 — 그대로 1면."""
    art = Image.open(BACK_ART).convert('RGB')
    assert art.size == (L.PAGE_W, L.PAGE_H), art.size
    return art




def selftest():
    """편집기 실측값과 명패·질문카드 기하를 대조(2026-12-14 22:21 pages.dev, cqw)."""
    m = plate_metrics('김지은')
    checks = [('plate.h', m['h'], 18.2735, 0.05), ('plate.top', m['top'], 114.0, 0.05),
              ('plate.w(김지은)', m['w'], 42.4538, 0.15),
              ('plate.left(김지은)', m['left'], 28.7731, 0.10)]
    _, q = render_question()
    checks += [('q.mark_top', q['mark_top'], 53.3998, 0.05),
               ('q.label_top', q['label_top'], 85.7981, 0.05),
               ('q.sub_top', q['sub_top'], 99.6624, 0.05)]
    bad = []
    for k, got, want, tol in checks:
        ok = abs(got - want) <= tol
        print(f'  selftest {k}: {got:.4f} vs 편집기 {want:.4f}  {"ok" if ok else "MISMATCH"}')
        if not ok:
            bad.append(k)
    assert not bad, bad
    print('  selftest: 편집기 실측과 일치')

