# -*- coding: utf-8 -*-
"""디어도란 '같은 사진 찾기(이름)' 7인 인쇄용 PDF + 정상준 사진 비교 시트.

2026-12-14 사용자 지시:
  · 7인 = 정상준 · 박창수 · 박여빈 · 최순화 · 박상훈 · 이은별 · 박이한
  · 정상준은 1안(기존 9280 사진을 얼굴 중앙 4.3~4.5배 확대 → 신부 어깨·CCTV 제거)을 기본
  · 박상훈 · 이은별 · 박이한도 아치틀 안에서 얼굴·어깨 균형이 자연스럽게
  · 카드 20장(40면): [얼굴,뒤]×2 × 7명 + [질문,뒤]×6

크롭 기준은 편집기(deardoran-editor) layoutPhoto 와 같은 식(dd_print_lib.render_face).
이 스크립트는 인물별로 '얼굴 높이가 아치틀 높이의 몇 %' 로 확대배율을 정하고,
얼굴 중심이 틀 안 (u, v) 로 오도록 위치 오프셋을 역산한다(재현 가능).

사용:
  python3 work/deardoran-print/build_dd_7in.py
"""
import os
import sys

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dd_print_lib as L
import build_dd_9280_9823 as B      # 이름 명패 · 질문카드 · 뒷면 렌더 재사용

OUT = 'work/deardoran-print/7in'
SRC = os.path.join(OUT, 'src')
PDF_OUT = 'downloads/deardoran_7in_20cards.pdf'
PREVIEW_OUT = 'downloads/deardoran_7in_preview_cards.png'
COMPARE_OUT = 'downloads/jeong_compare.png'

FONT_SB = 'work/mg/fonts/Pretendard-SemiBold.otf'
FONT_RG = 'work/mg/fonts/Pretendard-Medium.otf'

# ------------------------------------------------------------------ geometry
FW, FH, FL, FY = L.FW, L.FH, L.FL, L.FY
CX, CY = FL + FW / 2.0, FY + FH / 2.0
DPI = L.DPI


def base_scale(img_w, img_h):
    """layoutPhoto 의 cover 배율(zoom 1)."""
    return max(FW / img_w, FH / img_h)


def aim(img_w, img_h, zoom, fx, fy, u=0.5, v=0.42):
    """얼굴 중심 (fx, fy) 가 틀 안 (u, v) 에 오도록 하는 위치 오프셋."""
    s = base_scale(img_w, img_h) * zoom
    dw, dh = img_w * s, img_h * s
    ox = (u - 0.5) + (dw / 2.0 - fx * s) / FW
    oy = (v - 0.5) + (dh / 2.0 - fy * s) / FH
    return ox, oy


def zoom_for_face(img_w, img_h, face_h, frac):
    """얼굴(검출 박스) 높이가 아치틀 높이의 frac 이 되는 확대배율."""
    return frac * FH / (face_h * base_scale(img_w, img_h))


def eff_dpi(img_w, img_h, zoom):
    return DPI / (base_scale(img_w, img_h) * zoom)


# ------------------------------------------------------------------ 인물 정의
# face = YuNet 검출 박스 (x, y, w, h) — 얼굴 중심은 박스 중심
J_OLD = 'work/deardoran-print/orders/9280_9823/9280/02_정상준.jpg'
J_NEW = 'attachments/2026-12-14/1000198535-2754d94158ab4433b6a676c7f1fe9152.jpg'

PEOPLE = [
    # 정상준 1안 — 기존 9280 사진, 얼굴 중앙 확대.
    # 2026-12-14 실측: CCTV 는 얼굴 중심 위 160px(원본 y 700~770), 신부 베일·드레스는
    #   얼굴 중심 오른쪽 171px(원본 x ≈740)부터. 4.3~4.5배(가시폭 409px)로는 둘 다 남아서,
    #   둘 다 프레임 밖으로 나가는 최소 배율 5.2배(가시폭 346px)로 잡았다(≈230dpi).
    dict(name='정상준', path=J_OLD, zoom=5.2, face=(521, 872, 96, 119), u=0.50, v=0.34,
         note='9280 · 5.2배 확대 · 중앙'),
    # 이하 3명은 이전 4인본과 같은 크롭(사용자 확인분)
    dict(name='박창수', path='work/deardoran-print/orders/9280_9823/9280/03_박창수.jpg',
         zoom=2.5, ox=0.758, oy=0.607, note='9280 · 주문 크롭'),
    dict(name='박여빈', path='work/deardoran-print/orders/9280_9823/9823/01_박여빈.jpg',
         zoom=2.46, ox=0.458, oy=-0.012, note='9823 · 주문 크롭'),
    dict(name='최순화', path='work/deardoran-print/orders/9280_9823/9823/02_최순화.jpg',
         zoom=3.0, ox=1.171, oy=0.194, note='9823 · 주문 크롭'),
    # 우리 가족 3명 — 사진에서 얼굴 크기를 기준으로 배율을 잡고 얼굴을 중앙에
    dict(name='박상훈', path=os.path.join(SRC, '박상훈.jpg'), face=(195, 231, 159, 208),
         frac=0.30, u=0.50, v=0.42, note='얼굴 30%'),
    dict(name='이은별', path=os.path.join(SRC, '이은별.jpg'), face=(432, 256, 455, 564),
         frac=0.42, u=0.50, v=0.42, note='얼굴 42%'),
    dict(name='박이한', path=os.path.join(SRC, '박이한.jpg'), face=(831, 824, 854, 1080),
         frac=0.32, u=0.50, v=0.42, note='얼굴 32%'),
]


def resolve(p):
    """배율·오프셋 확정."""
    w, h = Image.open(p['path']).size
    if 'frac' in p:
        fx_y, fy_y, fw, fh = p['face']
        p['zoom'] = round(zoom_for_face(w, h, fh, p['frac']), 3)
        p['u'], p['v'] = p.get('u', 0.5), p.get('v', 0.42)
    if 'ox' not in p:
        fx, fy, fw, fh = p['face']
        p['ox'], p['oy'] = aim(w, h, p['zoom'], fx + fw / 2.0, fy + fh / 2.0,
                               p.get('u', 0.5), p.get('v', 0.42))
    p['ox'], p['oy'] = round(p['ox'], 4), round(p['oy'], 4)
    p['size'] = (w, h)
    p['dpi'] = round(eff_dpi(w, h, p['zoom']))
    return p


def render(p):
    im, info = B.render_name_face(p['path'], p['zoom'], p['ox'], p['oy'], p['name'])
    return im, info


# ------------------------------------------------------------------ 검수 시트
def grid(paths, labels, out, cols=4, tw=300, th=466, pad=20, top=70, title='',
         sub=None, bg=(236, 230, 218)):
    rows = (len(paths) + cols - 1) // cols
    lab_h = 56
    W = cols * (tw + pad) + pad
    H = top + rows * (th + lab_h + pad) + pad
    cv = Image.new('RGB', (W, H), bg)
    d = ImageDraw.Draw(cv)
    if title:
        f = ImageFont.truetype(FONT_SB, 30)
        d.text((W / 2, 26), title, font=f, fill=(70, 55, 45), anchor='ms')
    ft = ImageFont.truetype(FONT_SB, 20)
    fs = ImageFont.truetype(FONT_RG, 15)
    for k, (p, lb) in enumerate(zip(paths, labels)):
        r, c = divmod(k, cols)
        x = pad + c * (tw + pad)
        y = top + r * (th + lab_h + pad)
        cv.paste(Image.open(p).resize((tw, th), Image.LANCZOS), (x, y))
        main, sm = lb if isinstance(lb, tuple) else (lb, '')
        d.text((x + tw / 2, y + th + 14), main, font=ft, fill=(61, 44, 37), anchor='ms')
        if sm:
            d.text((x + tw / 2, y + th + 38), sm, font=fs, fill=(130, 110, 95), anchor='ms')
    cv.save(out)
    print('sheet', out, cv.size)


# ------------------------------------------------------------------ 비교 시트
def compare_sheet(a_path, b_path, out):
    """정상준 1안 vs 2안 — 같은 아치 비율·같은 카드로 나란히."""
    tw, th, pad, top = 517, 802, 44, 96
    W = 2 * tw + 3 * pad
    H = top + th + 96 + pad
    cv = Image.new('RGB', (W, H), (236, 230, 218))
    d = ImageDraw.Draw(cv)
    ft = ImageFont.truetype(FONT_SB, 34)
    fl = ImageFont.truetype(FONT_SB, 25)
    fs = ImageFont.truetype(FONT_RG, 19)
    d.text((W / 2, 34), '정상준 카드 — 사진 어느 컷으로 인쇄할까요?', font=ft,
           fill=(61, 44, 37), anchor='ms')
    d.text((W / 2, 70), '왼쪽 1안 / 오른쪽 2안 · 같은 아치 비율·같은 카드 틀',
           font=fs, fill=(130, 110, 95), anchor='ms')
    for i, (p, lab, sub) in enumerate((
            (a_path, '1안: 기존 9280 확대 (화질 우수)', '9280 원본 5.2배 확대 · 얼굴 중앙 · ≈230dpi'),
            (b_path, '2안: 새 정면 사진 확대 (표정 우수)', '새 사진 9.0배 확대 · 정면 표정 · ≈114dpi'))):
        x = pad + i * (tw + pad)
        y = top
        cv.paste(Image.open(p).resize((tw, th), Image.LANCZOS), (x, y))
        d.rectangle([x, y, x + tw - 1, y + th - 1], outline=(205, 190, 170), width=1)
        d.text((x + tw / 2, y + th + 20), lab, font=fl, fill=(61, 44, 37), anchor='ms')
        d.text((x + tw / 2, y + th + 54), sub, font=fs, fill=(130, 110, 95), anchor='ms')
    cv.save(out)
    print('compare', out, cv.size)


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(os.path.join(OUT, 'face'), exist_ok=True)
    B.selftest()

    people = [resolve(dict(p)) for p in PEOPLE]
    faces, labels, audit = [], [], []
    for p in people:
        im, info = render(p)
        path = os.path.join(OUT, 'face', f'{p["name"]}.jpg')
        im.save(path, 'JPEG', quality=95, subsampling=0, dpi=(DPI, DPI))
        faces.append(path)
        labels.append((p['name'], f'{p["note"]} · ≈{p["dpi"]}dpi'))
        audit.append(dict(name=p['name'], zoom=p['zoom'], ox=p['ox'], oy=p['oy'],
                          size=p['size'], eff_dpi=p['dpi']))
        print('face', p['name'], 'zoom', p['zoom'], 'offset', (p['ox'], p['oy']),
              'dpi', p['dpi'], info['plate'])

    q_im, q_info = B.render_question()
    q_path = os.path.join(OUT, 'question.jpg')
    q_im.save(q_path, 'JPEG', quality=95, subsampling=0, dpi=(DPI, DPI))
    print('question', q_path, q_info)

    back = B.render_back()
    back_path = os.path.join(OUT, 'back.jpg')
    back.save(back_path, 'JPEG', quality=95, subsampling=0, dpi=(DPI, DPI))

    # ---------------- 정상준 비교 (1안 / 2안)
    old = people[0]
    a_im, _ = render(old)
    a_path = os.path.join(OUT, 'jeong_1an.jpg')
    a_im.save(a_path, 'JPEG', quality=95, subsampling=0, dpi=(DPI, DPI))

    # 2안: 1안과 얼굴 높이 비율을 같게 맞춘다 (새 사진 검출 박스 높이 59px)
    w2, h2 = Image.open(J_NEW).size
    h_vis1 = FH / (base_scale(*old['size']) * old['zoom'])
    frac1 = 119 / h_vis1
    z2 = round(zoom_for_face(w2, h2, 59, frac1), 3)
    ox2, oy2 = aim(w2, h2, z2, 486 + 48 / 2.0, 489 + 59 / 2.0, 0.5, 0.42)
    p2 = dict(name='정상준', path=J_NEW, zoom=z2, ox=round(ox2, 4), oy=round(oy2, 4))
    b_im, _ = render(p2)
    b_path = os.path.join(OUT, 'jeong_2an.jpg')
    b_im.save(b_path, 'JPEG', quality=95, subsampling=0, dpi=(DPI, DPI))
    print('compare 2안 zoom', z2, 'offset', (p2['ox'], p2['oy']),
          'dpi', round(eff_dpi(w2, h2, z2)), '| 1안 dpi', old['dpi'])
    compare_sheet(a_path, b_path, COMPARE_OUT)

    # ---------------- 미리보기 4×2 (7명 + 질문)
    grid(faces + [q_path], labels + [('질문 카드', '6장 = 3쌍')], PREVIEW_OUT,
         cols=4, tw=300, th=466, title='디어 도란 7인 — 인쇄용 카드 8종')

    # ---------------- PDF 40면
    Wpt, Hpt = 58 / 25.4 * 72, 90 / 25.4 * 72
    rect = pymupdf.Rect(0, 0, Wpt, Hpt)
    doc = pymupdf.open()
    for path in faces:
        for _ in range(2):
            for img in (path, back_path):
                doc.new_page(width=Wpt, height=Hpt).insert_image(rect, filename=img)
    for _ in range(6):
        for img in (q_path, back_path):
            doc.new_page(width=Wpt, height=Hpt).insert_image(rect, filename=img)
    assert len(doc) == 40, len(doc)
    doc.set_metadata({
        'title': '디어 도란 가족 카드 7인 — 정상준·박창수·박여빈·최순화·박상훈·이은별·박이한 '
                 '얼굴+이름 카드 7종×2장 + 질문 카드 6장 = 20장 양면',
        'subject': 'DD-261214-9280 / DD-261214-9823 사진 + 가족 사진 · 레드프린팅 포토카드 58×90mm 300dpi',
        'creator': 'Dear Doran print renderer'})
    doc.save(PDF_OUT, deflate=True)
    print('PDF', PDF_OUT, len(doc), 'pages', round(os.path.getsize(PDF_OUT) / 1e6, 2), 'MB')

    # ---------------- 전체 40면 확인 시트 + 대표 면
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
    for idx, nm in ((0, 'pdf_p01.png'), (1, 'pdf_p02.png'), (26, 'pdf_p27.png'),
                    (28, 'pdf_p29.png'), (39, 'pdf_p40.png')):
        pix = doc[idx].get_pixmap(dpi=200, alpha=False)
        pix.save(os.path.join(OUT, nm))
    print('AUDIT')
    for a in audit:
        print(a)


if __name__ == '__main__':
    main()
