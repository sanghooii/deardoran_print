# -*- coding: utf-8 -*-
"""디어도란 '같은 사진 찾기(이름)' 최종 10종 × 2장 = 20장(40면) 인쇄용 PDF.

2026-12-14 22:44 사용자 지시(정상준 1안 확정 + 박이한 3장 추가):
  1 정상준(9280 1안) 2 박창수 3 박여빈 4 최순화 5 박상훈 6 이은별
  7 박이한(기존 웃는 사진) 8 박이한(머그컵) 9 박이한(꼬물이 신생아) 10 박이한(한복·복건 돌사진)
  · 질문 카드 없음 — 10종 전부 얼굴카드, 이름 명패는 모두 '박이한' 포함 실명 그대로
  · 카드 20장(40면): 카드마다 [앞면, 뒷면] × 2

크롭 방식 두 가지
  (A) aim/frac — 기존 7인본과 같은 식(build_dd_7in.py)
  (B) crop   — 원본에서 '이 창을 보여라' 를 직접 지정. 창의 가로세로는 아치틀
              (FW×FH) 비율에 맞춘다. 3장의 새 사진은 이 방식(눈으로 실측한 좌표).

새 사진 처리
  · 머그컵 사진: 폰 스크린샷이라 위아래 검은 레터박스가 있다 → 레터박스를 잘라낸
    사본(10in/src/박이한_머그_clean.jpg)을 원본으로 쓰고, 그 안쪽만 창으로 잡는다.
  · 꼬물이 사진: EXIF Orientation 없음 · YuNet 이 0°에서 score 1.448 로 가장 높게
    검출(90/180/270°는 1.03~1.13) → 회전 없이 그대로. 얼굴+배냇저고리 이름표가 창 안.
  · 한복 사진: 복건(모자) 윗면과 양옆 늘어뜨린 끝까지 창 안에 들어오게 잡았다.

사용:
  python3 work/deardoran-print/build_dd_10in.py
"""
import os
import sys

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dd_print_lib as L
import build_dd_9280_9823 as B      # 명패 · 뒷면 · selftest 재사용

OUT = 'work/deardoran-print/10in'
SRC = os.path.join(OUT, 'src')
PDF_OUT = 'downloads/deardoran_10in_final_20cards.pdf'
PREVIEW_OUT = 'downloads/deardoran_10in_preview_cards.png'

FONT_SB = 'work/mg/fonts/Pretendard-SemiBold.otf'
FONT_RG = 'work/mg/fonts/Pretendard-Medium.otf'

FW, FH = L.FW, L.FH
CX, CY = L.FL + FW / 2.0, L.FY + FH / 2.0
DPI = L.DPI
ASPECT = FW / FH                      # 0.7647

# ------------------------------------------------------------------ 원본
J_OLD = 'work/deardoran-print/orders/9280_9823/9280/02_정상준.jpg'
P_CHANG = 'work/deardoran-print/orders/9280_9823/9280/03_박창수.jpg'
P_YEOBIN = 'work/deardoran-print/orders/9280_9823/9823/01_박여빈.jpg'
P_SUNHWA = 'work/deardoran-print/orders/9280_9823/9823/02_최순화.jpg'
SANGHUN = 'work/deardoran-print/7in/src/박상훈.jpg'
EUNBYEOL = 'work/deardoran-print/7in/src/이은별.jpg'
IHAN_SMILE = 'work/deardoran-print/7in/src/박이한.jpg'
IHAN_MUG_RAW = 'attachments/2026-12-14/1000197634-a4d6dfa7e40942dfb91cb1be44b01b1c.jpg'
IHAN_NEWBORN = 'attachments/2026-12-14/1000195500-4001badd497748ddb53e06c16afebc94.jpg'
IHAN_HANBOK = 'attachments/2026-12-14/1000195018-2f3d2e3a19b54a9b99b56953c0784aae.jpg'
IHAN_MUG = os.path.join(SRC, '박이한_머그_clean.jpg')

MUG_CONTENT = (184, 1864)             # 레터박스 안 실제 사진 행 범위(실측: 183/1864 는 어두운 경계)


def base_scale(w, h):
    return max(FW / w, FH / h)


def aim(w, h, zoom, fx, fy, u=0.5, v=0.42):
    """얼굴 중심 (fx, fy) 가 틀 안 (u, v) 에 오도록 하는 위치 오프셋."""
    s = base_scale(w, h) * zoom
    dw, dh = w * s, h * s
    return ((u - 0.5) + (dw / 2.0 - fx * s) / FW,
            (v - 0.5) + (dh / 2.0 - fy * s) / FH)


def zoom_for_face(w, h, face_h, frac):
    return frac * FH / (face_h * base_scale(w, h))


def from_crop(w, h, crop):
    """원본에서 보여줄 창 (x0, y0, cw, ch) → (zoom, ox, oy). 창은 아치 비율."""
    x0, y0, cw, ch = crop
    scale = FW / cw
    zoom = scale / base_scale(w, h)
    ox = -((x0 + cw / 2.0) - w / 2.0) * scale / FW
    oy = -((y0 + ch / 2.0) - h / 2.0) * scale / FH
    return zoom, ox, oy


def to_page(w, h, zoom, ox, oy, sx, sy):
    """원본 좌표 → 페이지 좌표(px)."""
    s = base_scale(w, h) * zoom
    return CX + ox * FW + (sx - w / 2.0) * s, CY + oy * FH + (sy - h / 2.0) * s


# ------------------------------------------------------------------ 준비
def prepare_sources():
    """머그컵 스크린샷에서 위아래 검은 레터박스를 잘라낸 사본을 만든다."""
    os.makedirs(SRC, exist_ok=True)
    im = Image.open(IHAN_MUG_RAW).convert('RGB')
    a = np.asarray(im).astype(np.int16)
    # 행 평균 밝기 기준 — 레터박스 경계의 반쯤 어두운 1px(183·1864행)까지 걷어낸다
    bright = a.mean(axis=(1, 2)) > 60
    rows = np.where(bright)[0]
    y0, y1 = int(rows.min()), int(rows.max()) + 1
    # 실측 경계(183·1864)와 일치하는지 확인 — 어긋나면 손대지 않고 멈춘다
    assert y0 == MUG_CONTENT[0] and y1 == MUG_CONTENT[1], (y0, y1)
    im.crop((0, y0, im.width, y1)).save(IHAN_MUG, 'JPEG', quality=97, subsampling=0)
    print('mug clean', IHAN_MUG, Image.open(IHAN_MUG).size, f'(letterbox {y0}~{y1} 제거)')


# ------------------------------------------------------------------ 10종 정의
PEOPLE = [
    dict(name='정상준', label='정상준', note='9280 · 1안 5.2배', path=J_OLD,
         aim=dict(zoom=5.2, face=(521, 872, 96, 119), u=0.50, v=0.34)),
    dict(name='박창수', label='박창수', note='9280 · 주문 크롭', path=P_CHANG,
         fixed=dict(zoom=2.5, ox=0.758, oy=0.607)),
    dict(name='박여빈', label='박여빈', note='9823 · 주문 크롭', path=P_YEOBIN,
         fixed=dict(zoom=2.46, ox=0.458, oy=-0.012)),
    dict(name='최순화', label='최순화', note='9823 · 주문 크롭', path=P_SUNHWA,
         fixed=dict(zoom=3.0, ox=1.171, oy=0.194)),
    dict(name='박상훈', label='박상훈', note='얼굴 30%', path=SANGHUN,
         frac=dict(face=(195, 231, 159, 208), frac=0.30, u=0.50, v=0.42)),
    dict(name='이은별', label='이은별', note='얼굴 42%', path=EUNBYEOL,
         frac=dict(face=(432, 256, 455, 564), frac=0.42, u=0.50, v=0.42)),
    dict(name='박이한', label='박이한 · 웃는 얼굴', note='기존 웃는 사진', path=IHAN_SMILE,
         frac=dict(face=(831, 824, 854, 1080), frac=0.32, u=0.50, v=0.42)),
    # 새 3장 — crop 창은 눈으로 실측(위·아래 여유, 아치 반원 안쪽) 후 렌더로 확인
    dict(name='박이한', label='박이한 · 머그컵', note='머그컵 · 레터박스 제거', path=IHAN_MUG,
         crop=(190, 94, 740, 968),
         keep={'머리 top': (600, 180), '머리 좌': (435, 300), '머리 우': (762, 300),
               '컴 바닥': (450, 900), '왼손': (300, 930), '오른손': (590, 935)}),
    dict(name='박이한', label='박이한 · 꼬물이', note='신생아 · 607 이은별', path=IHAN_NEWBORN,
         crop=(420, 314, 961, 1257),
         keep={'머리 top': (900, 425), '머리 좌': (612, 720), '머리 우': (1228, 700),
               '이름표 좌': (560, 1400), '이름표 우': (832, 1400), '이름표 아래': (700, 1500)}),
    dict(name='박이한', label='박이한 · 한복 돌사진', note='복건 · 상반신', path=IHAN_HANBOK,
         crop=(294, 387, 792, 1036),
         keep={'복건 top': (680, 473), '복건 좌상': (562, 516), '복건 좌끝': (470, 950),
               '복건 좌끝2': (520, 1120), '복건 우끝': (884, 700), '복건 우끝2': (858, 1010),
               '얼굴 좌': (585, 700), '왼손': (600, 1290), '오른손': (770, 1290)}),
]


def resolve(p):
    p = dict(p)
    w, h = Image.open(p['path']).size
    if 'crop' in p:
        x0, y0, cw, ch = p['crop']
        # 창이 아치 비율에서 벗어나면 세로를 비율에 맞춰 보정(가로 기준)
        ch2 = cw / ASPECT
        if abs(ch2 - ch) > 1.0:
            print(f'  ! {p["label"]}: 창 비율 보정 {ch} → {ch2:.1f}')
            p['crop'] = (x0, y0, cw, ch2)
        p['zoom'], p['ox'], p['oy'] = from_crop(w, h, p['crop'])
    elif 'fixed' in p:
        p.update(p['fixed'])
    else:
        if 'frac' in p:
            fx, fy, fw, fh = p['frac']['face']
            p['zoom'] = zoom_for_face(w, h, fh, p['frac']['frac'])
            p['u'], p['v'] = p['frac'].get('u', 0.5), p['frac'].get('v', 0.42)
        a = p.get('aim') or p['frac']
        if 'zoom' in a:
            p.setdefault('zoom', a['zoom'])
        fx, fy, fw, fh = a['face']
        p['ox'], p['oy'] = aim(w, h, p['zoom'], fx + fw / 2.0, fy + fh / 2.0,
                               p.get('u', 0.5), p.get('v', 0.42))
    p['zoom'] = round(p['zoom'], 4)
    p['ox'], p['oy'] = round(p['ox'], 4), round(p['oy'], 4)
    p['size'] = (w, h)
    p['dpi'] = round(DPI / (base_scale(w, h) * p['zoom']))
    return p


# ------------------------------------------------------------------ 검수
def arch_margin(dst=None):
    """아치 사진영역(내부) 안쪽 여백 지도 — 경계까지의 거리(px)."""
    if dst is None:
        import cv2
        inner, _ = L.frame_masks(ss=1)
        m = (inner >= 0.999).astype(np.uint8)
        dst = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    return dst


def point_margins(w, h, zoom, ox, oy, pts, dst):
    """원본의 지정 점들 → 아치 경계까지의 여백(px). 음수면 프레임 밖."""
    out = {}
    for k, (x, y) in pts.items():
        px, py = to_page(w, h, zoom, ox, oy, x, y)
        ix, iy = int(round(px)), int(round(py))
        if 0 <= ix < L.PAGE_W and 0 <= iy < L.PAGE_H:
            out[k] = round(float(dst[iy, ix]), 1)
        else:
            out[k] = -99.0
    return out


def visible_window(w, h, zoom, ox, oy):
    """아치에 실제로 보이는 원본 창 (x0, y0, x1, y1)."""
    s = base_scale(w, h) * zoom
    x0 = (L.FL - (CX + ox * FW - w * s / 2.0)) / s
    x1 = (L.FL + FW - (CX + ox * FW - w * s / 2.0)) / s
    y0 = (L.FY - (CY + oy * FH - h * s / 2.0)) / s
    y1 = (L.FY + FH - (CY + oy * FH - h * s / 2.0)) / s
    return tuple(round(v, 1) for v in (x0, y0, x1, y1))


def dark_in_arch(path, band=0.10):
    """아치 사진영역 위·아래 띠에서 가장 어두운 밝기 — 검은 레터박스 노출 확인용."""
    inner, _ = L.frame_masks(ss=1)
    a = np.asarray(Image.open(path).convert('L')).astype(np.float32)
    m = inner >= 0.999
    ys = np.where(m.any(axis=1))[0]
    y0, y1 = ys.min(), ys.max()
    nb = max(1, int((y1 - y0) * band))
    top = m.copy(); top[y0 + nb:] = False
    bot = m.copy(); bot[:y1 - nb] = False
    return (float(a[top].min()), float(a[bot].min()))


# ------------------------------------------------------------------ 미리보기 시트
def grid(paths, labels, out, cols=5, tw=280, th=435, pad=22, top=96, title='', sub=''):
    rows = (len(paths) + cols - 1) // cols
    lab_h = 62
    W = cols * (tw + pad) + pad
    H = top + rows * (th + lab_h + pad) + pad
    cv = Image.new('RGB', (W, H), (236, 230, 218))
    d = ImageDraw.Draw(cv)
    if title:
        f = ImageFont.truetype(FONT_SB, 34)
        d.text((W / 2, 30), title, font=f, fill=(70, 55, 45), anchor='ms')
    if sub:
        fs = ImageFont.truetype(FONT_RG, 19)
        d.text((W / 2, 68), sub, font=fs, fill=(130, 110, 95), anchor='ms')
    ft = ImageFont.truetype(FONT_SB, 20)
    fs = ImageFont.truetype(FONT_RG, 15)
    for k, (p, lb) in enumerate(zip(paths, labels)):
        r, c = divmod(k, cols)
        x = pad + c * (tw + pad)
        y = top + r * (th + lab_h + pad)
        cv.paste(Image.open(p).resize((tw, th), Image.LANCZOS), (x, y))
        d.rectangle([x, y, x + tw - 1, y + th - 1], outline=(214, 202, 186))
        main, sm = lb if isinstance(lb, tuple) else (lb, '')
        d.text((x + tw / 2, y + th + 12), f'{k + 1}. {main}', font=ft,
               fill=(61, 44, 37), anchor='ms')
        if sm:
            d.text((x + tw / 2, y + th + 38), sm, font=fs, fill=(130, 110, 95), anchor='ms')
    cv.save(out)
    print('sheet', out, cv.size)


# ------------------------------------------------------------------ main
def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(os.path.join(OUT, 'face'), exist_ok=True)
    B.selftest()
    prepare_sources()

    people = [resolve(p) for p in PEOPLE]
    dst = arch_margin()
    faces, labels, audit = [], [], []
    for i, p in enumerate(people, 1):
        im, info = B.render_name_face(p['path'], p['zoom'], p['ox'], p['oy'], p['name'])
        path = os.path.join(OUT, 'face', f'{i:02d}_{p["label"].replace(" ", "")}.jpg')
        im.save(path, 'JPEG', quality=95, subsampling=0, dpi=(DPI, DPI))
        faces.append(path)
        labels.append((p['label'], f'{p["note"]} · ≈{p["dpi"]}dpi'))
        row = dict(idx=i, label=p['label'], name=p['name'], zoom=p['zoom'],
                   ox=p['ox'], oy=p['oy'], size=p['size'], eff_dpi=p['dpi'],
                   plate=info['plate'], window=visible_window(*p['size'], p['zoom'], p['ox'], p['oy']))
        if 'keep' in p:
            p['margin'] = point_margins(*p['size'], p['zoom'], p['ox'], p['oy'], p['keep'], dst)
            row['margin'] = p['margin']
        audit.append(row)
        print(f'face {i:02d}', p['label'], 'zoom', p['zoom'], 'offset',
              (p['ox'], p['oy']), 'dpi', p['dpi'])
        print('     창', row['window'], '여백', row.get('margin', ''))

    back = B.render_back()
    back_path = os.path.join(OUT, 'back.jpg')
    back.save(back_path, 'JPEG', quality=95, subsampling=0, dpi=(DPI, DPI))

    # ---------------- 미리보기 5×2
    grid(faces, labels, PREVIEW_OUT, cols=5,
         title='디어 도란 가족 카드 최종 10종 — 20장 / 40면',
         sub='카드마다 앞·뒷면 × 2장 · 58×90mm(도련 포함) 300dpi')

    # ---------------- PDF 40면: 카드마다 [앞, 뒤] × 2
    Wpt, Hpt = 58 / 25.4 * 72, 90 / 25.4 * 72
    rect = pymupdf.Rect(0, 0, Wpt, Hpt)
    doc = pymupdf.open()
    for front in faces:
        for _ in range(2):
            for img in (front, back_path):
                doc.new_page(width=Wpt, height=Hpt).insert_image(rect, filename=img)
    assert len(doc) == 40, len(doc)
    doc.set_metadata({
        'title': '디어 도란 가족 카드 최종 10종 — 정상준·박창수·박여빈·최순화·박상훈·이은별'
                 '·박이한(웃는·머그컵·꼬물이·한복) 각 2장 = 20장 양면(40면)',
        'subject': 'DD-261214-9280 / DD-261214-9823 + 가족 사진 · 레드프린팅 포토카드 58×90mm 300dpi',
        'creator': 'Dear Doran print renderer'})
    doc.save(PDF_OUT, deflate=True)
    print('PDF', PDF_OUT, len(doc), 'pages', round(os.path.getsize(PDF_OUT) / 1e6, 2), 'MB')

    # ---------------- 40면 확인 + 대표 면
    thumbs = []
    for i in range(len(doc)):
        pix = doc[i].get_pixmap(dpi=40, alpha=False)
        thumbs.append(Image.frombytes('RGB', (pix.width, pix.height), pix.samples))
    tw2, th2 = thumbs[0].size
    cols, pad = 10, 6
    sheet = Image.new('RGB', (cols * (tw2 + pad) + pad, 4 * (th2 + pad) + pad), (236, 230, 218))
    for k, t in enumerate(thumbs):
        r, c = divmod(k, cols)
        sheet.paste(t, (pad + c * (tw2 + pad), pad + r * (th2 + pad)))
    sheet.save(os.path.join(OUT, 'pdf_all40.png'))
    print('preview', os.path.join(OUT, 'pdf_all40.png'))
    for i in range(10):
        pix = doc[i * 4].get_pixmap(dpi=200, alpha=False)
        pix.save(os.path.join(OUT, f'pdf_front_{i + 1:02d}.png'))
    pix = doc[1].get_pixmap(dpi=200, alpha=False)
    pix.save(os.path.join(OUT, 'pdf_back_01.png'))

    print('AUDIT')
    for a_ in audit:
        print(a_)
    print('FRAME MARGIN (px, 음수면 프레임 밖) / WINDOW-BAND BRIGHTNESS')
    for p, fp in zip(people, faces):
        mn_top, mn_bot = dark_in_arch(fp)
        print(f'  {p["label"]}: 여백 {p.get("margin", "-")} | 창 상단 최저밝기 {mn_top:.0f} 하단 {mn_bot:.0f}')
        if 'keep' in p:
            assert min(p['margin'].values()) >= 8, (p['label'], p['margin'])
        if '머그' in p['label']:
            # 레티박스는 사본에서 잘라냈고, 보이는 원본 창이 그 안쪽인지 다시 확인
            w, h = p['size']
            x0, y0, x1, y1 = visible_window(w, h, p['zoom'], p['ox'], p['oy'])
            assert x0 >= 0 and y0 >= 0 and x1 <= w and y1 <= h, (x0, y0, x1, y1)
            print(f'     창 {x0:.0f},{y0:.0f} ~ {x1:.0f},{y1:.0f} ⊂ 사진 {w}×{h} (위아래 검은 여백 없음 확인)')

    # 페이지 = 삽입 이미지 685×1063 인지 확인
    d0 = doc[0].get_images(full=True)[0]
    print('page size pt', round(doc[0].rect.width, 2), round(doc[0].rect.height, 2),
          '| image', d0[2], d0[3])


if __name__ == '__main__':
    main()
