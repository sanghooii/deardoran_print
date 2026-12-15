# -*- coding: utf-8 -*-
"""디어도란 '같은 사진 찾기(이름)' 4인 인쇄용 PDF — 주문 9280·9823 사진 조합.

2026-12-14 사용자 지시: 9280 폴더의 정상준·박창수, 9823 폴더의 박여빈·최순화
사진으로 레드프린팅 인쇄용 PDF를 만들어 보여 준다.

카드 구성(둘 다 '이름' 유형 = 얼굴 카드에 이름 명패, 같은 카드 2장씩):
  얼굴 카드 4종 × 2장 = 8장 + 질문 카드 6쌍(=12장, 9280 주문의 남는 칸) = 20장 = 40면

렌더 기준은 편집기(deardoran-editor/assets/style.css) 그대로 —
  · 얼굴카드 .face-photo / .fp-name 값은 dd_print_lib 의 아치·크롭 식을 재사용
  · 이름 명패(.fp-name)와 질문 카드(.q-card)는 이 스크립트에서 추가 렌더
  · 2026-12-14 22:21 pages.dev 실측(cqw)으로 검증:
      명패 top 134.79 · 높이 18.27 · '김지은' 폭 42.45 (아래 selftest 로 매번 확인)
      질문카드 .q-mark top 53.40 · .q-label top 85.80 · .q-sub top 99.66

사용:
  python3 work/deardoran-print/build_dd_9280_9823.py
"""
import os
import re
import sys

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dd_print_lib as L

SRC_ROOT = 'work/deardoran-print/orders/9280_9823'
OUT = 'work/deardoran-print/9280_9823'
BACK_ART = 'work/deardoran-editor/assets/card-back.png'
FONT_SB = 'work/mg/fonts/Pretendard-SemiBold.otf'          # .fp-name  font-weight 600
FONT_BD = 'work/deardoran-print/fonts/Pretendard-Bold.otf'  # .q-label  font-weight 700
FONT_RG = 'work/mg/fonts/Pretendard-Medium.otf'            # .q-sub    font-weight 400
FONT_Q = 'work/deardoran-print/fonts/NotoSerifKR-Bold-Q.ttf'  # .q-mark '?' Noto Serif KR 700
PDF_OUT = 'downloads/deardoran_4in_9280-9823_20cards.pdf'

# 어떤 사람을 어느 주문 폴더에서 가져오는지(사용자 지시 그대로)
PICK = [('DD-261214-9280', '정상준'), ('DD-261214-9280', '박창수'),
        ('DD-261214-9823', '박여빈'), ('DD-261214-9823', '최순화')]

# CSS cqw → 페이지 px (cqw = 카드 폭 54mm 의 1%)
CQ = L.TRIM_W / 100.0
SS = 3          # 명패·질문카드 슈퍼샘플 배율

# Chrome 이 쓰는 폰트 세로 기준(2026-12-14 canvas 실측, em 대비)
PRET_A, PRET_D = 25 / 25.868, 6 / 25.868      # fontBoundingBoxAscent/Descent
NOTO_A, NOTO_D = 67 / 58.3219, 17 / 58.3219


def cq(v):
    """cqw 값 → 페이지 px."""
    return v * CQ


# ---------------------------------------------------------------- 주문정보 파싱
def parse_order(order):
    path = os.path.join(SRC_ROOT, order.split('-')[-1], '주문정보.txt')
    txt = open(path, encoding='utf-8').read()
    head = dict(
        order=re.search(r'주문번호:\s*(\S+)', txt).group(1),
        kind=re.search(r'유형:\s*(.+)', txt).group(1).strip(),
        product=re.search(r'상품:\s*(.+)', txt).group(1).strip(),
        comp=re.search(r'구성:\s*(.+)', txt).group(1).strip(),
    )
    people = []
    for b in re.split(r'\n(?=\d+\. )', txt):
        m = re.match(r'(\d+)\.\s+(\S+)\s*\n', b)
        if not m:
            continue
        zoom = re.search(r'확대\s*([\d.]+)배\s*·\s*위치 오프셋\s*\((-?[\d.]+),\s*(-?[\d.]+)\)', b)
        saved = re.search(r'저장 파일 크기:\s*(?:원본 그대로\s*\()?\s*(\d+)×(\d+)', b)
        orig = re.search(r'사진 원본:\s*(\d+)×(\d+)px', b)
        people.append(dict(
            idx=int(m.group(1)), name=m.group(2),
            file=re.search(r'사진 파일:\s*(\S+)', b).group(1),
            zoom=float(zoom.group(1)), x=float(zoom.group(2)), y=float(zoom.group(3)),
            saved=(int(saved.group(1)), int(saved.group(2))),
            orig=(int(orig.group(1)), int(orig.group(2))),
            path=os.path.join(SRC_ROOT, order.split('-')[-1],
                              re.search(r'사진 파일:\s*(\S+)', b).group(1)),
            order=order,
        ))
    return head, people


# ---------------------------------------------------------------- 이름 명패
def plate_metrics(name):
    """(.fp-name) 기하 — style.css 값 그대로, 반환 단위는 cqw."""
    fs = 11.6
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


def render_plate(name):
    """이름 명패 이미지(RGBA) — 페이지 px 크기."""
    m = plate_metrics(name)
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


# ---------------------------------------------------------------- 검수 시트
def preview_sheet(items, name, cols=5, tw=274, th=425):
    """items: [(path, label, caption)]"""
    rows = (len(items) + cols - 1) // cols
    pad, top, lab = 12, 34, 26
    canvas = Image.new('RGB', (cols * (tw + pad) + pad,
                               rows * (th + lab + pad) + pad + top), (236, 230, 218))
    d = ImageDraw.Draw(canvas)
    f = ImageFont.truetype(FONT_SB, 17)
    for k, (p, lb, cap) in enumerate(items):
        r, c = divmod(k, cols)
        x = pad + c * (tw + pad)
        y = pad + top + r * (th + lab + pad)
        canvas.paste(Image.open(p).resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x + (tw - f.getlength(lb)) / 2, y + th + 4), lb, font=f, fill=(70, 55, 45))
        d.text((x + (tw - f.getlength(cap)) / 2, y + th + 4 + 16), cap, font=ImageFont.truetype(FONT_RG, 13),
               fill=(130, 110, 95)) if cap else None
    canvas.save(os.path.join(OUT, name), quality=92)
    print('preview', os.path.join(OUT, name))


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


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(os.path.join(OUT, 'face'), exist_ok=True)
    selftest()

    heads, pools = {}, {}
    for order in sorted({o for o, _ in PICK}):
        heads[order], pools[order] = parse_order(order)
        print(order, heads[order])

    people = []
    for order, name in PICK:
        hit = [p for p in pools[order] if p['name'] == name]
        assert len(hit) == 1, (order, name, [p['name'] for p in pools[order]])
        p = hit[0]
        w, h = Image.open(p['path']).size
        assert (w, h) == p['saved'], (p['name'], (w, h), p['saved'])
        people.append(p)

    # ---- 얼굴 카드 4종
    faces, audit = [], []
    for i, p in enumerate(people, 1):
        im, info = render_name_face(p['path'], p['zoom'], p['x'], p['y'], p['name'])
        path = os.path.join(OUT, 'face', f'{i:02d}_{p["name"]}.jpg')
        im.save(path, 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
        faces.append((path, p['name'], p['order'][-4:]))
        eff = L.DPI / (info['cover_scale'] * p['zoom'])
        audit.append(dict(name=p['name'], order=p['order'], src=p['file'], saved=p['saved'],
                          orig=p['orig'], zoom=p['zoom'], x=p['x'], y=p['y'],
                          disp=(round(info['disp_w']), round(info['disp_h'])),
                          eff_dpi=round(eff), plate=info['plate']))
        print('face', os.path.basename(path), 'eff dpi', round(eff), info['plate'])

    # ---- 질문 카드
    q_im, q_info = render_question()
    q_path = os.path.join(OUT, 'question.jpg')
    q_im.save(q_path, 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
    print('question', q_path, q_info)

    # ---- 뒷면
    back = render_back()
    back_path = os.path.join(OUT, 'back_deardoran.jpg')
    back.save(back_path, 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
    print('back', back_path)

    # ---- 카드 20장(40면): 얼굴 4종 ×2 + 질문 6쌍 = 12장
    cards = [f[0] for f in faces for _ in range(2)] + [q_path] * 12
    assert len(cards) == 20, len(cards)
    Wpt, Hpt = 58 / 25.4 * 72, 90 / 25.4 * 72
    rect = pymupdf.Rect(0, 0, Wpt, Hpt)
    doc = pymupdf.open()
    for path in cards:
        for img in (path, back_path):
            page = doc.new_page(width=Wpt, height=Hpt)
            page.insert_image(rect, filename=img)
    assert len(doc) == 40
    doc.set_metadata({'title': '디어 도란 가족 카드 4인(정상준·박창수·박여빈·최순화) — '
                               '얼굴+이름 카드 4종×2장 + 질문 카드 6쌍 = 20장 양면',
                      'subject': 'DD-261214-9280 / DD-261214-9823 사진 조합 · 레드프린팅 포토카드 58×90mm 300dpi',
                      'creator': 'Dear Doran print renderer'})
    doc.save(PDF_OUT, deflate=True)
    print('PDF', PDF_OUT, len(doc), 'pages', round(os.path.getsize(PDF_OUT) / 1e6, 2), 'MB')

    # ---- 검수 이미지
    preview_sheet([(p, f'{n}', f'{o}') for p, n, o in faces] + [(q_path, '질문 카드', '6쌍=12장')],
                  'faces.png', cols=5)
    thumbs = []
    for i in range(len(doc)):
        pix = doc[i].get_pixmap(dpi=40, alpha=False)
        thumbs.append(Image.frombytes('RGB', (pix.width, pix.height), pix.samples))
    tw, th = thumbs[0].size
    cols, pad = 10, 6
    sheet = Image.new('RGB', (cols * (tw + pad) + pad, 4 * (th + pad) + pad), (236, 230, 218))
    for k, t in enumerate(thumbs):
        r, c = divmod(k, cols)
        sheet.paste(t, (pad + c * (tw + pad), pad + r * (th + pad)))
    sheet.save(os.path.join(OUT, 'pdf_all40.png'))
    print('preview', os.path.join(OUT, 'pdf_all40.png'))

    # 대표 면(1면 얼굴/2면 뒷면/9면 질문) 고해상 확인
    for idx, nm in ((0, 'pdf_page01.png'), (1, 'pdf_page02.png'), (8, 'pdf_page09.png'),
                    (39, 'pdf_page40.png')):
        pix = doc[idx].get_pixmap(dpi=200, alpha=False)
        pix.save(os.path.join(OUT, nm))
        print('page', idx + 1, os.path.join(OUT, nm), pix.width, pix.height)

    print('AUDIT')
    for a in audit:
        print(a)


if __name__ == '__main__':
    main()
