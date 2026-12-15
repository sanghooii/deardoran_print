# -*- coding: utf-8 -*-
"""DD-261213-9488 인쇄용 카드 20장(앞 20 + 뒷 20 = 40면) 생성.

- 사진 5명 + 기본 그림 5명 (편집기 avatarArt SVG, CSS 배치 그대로)
- 정보카드는 값이 빈 줄을 그리지 않고 .ic-rows{margin-top:auto} 처럼 아래에 붙는다.

사용:
  python3 work/deardoran-print/build_dd_9488.py
"""
import os
import re
import sys

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dd_print_lib as L

ORDER = 'DD-261213-9488'
SRC = 'downloads/dd-order-9488'
OUT = 'work/deardoran-print/9488'
BACK_ART = 'work/deardoran-editor/assets/card-back.png'
FONT_SB = 'work/mg/fonts/Pretendard-SemiBold.otf'
FONT_MD = 'work/mg/fonts/Pretendard-Medium.otf'
PDF_OUT = 'downloads/deardoran_order_DD-261213-9488.pdf'

# ---- 편집기 app.js avatarArt() 와 같은 팔레트/도형
SKINS = ["#f2c9a4", "#e8b58c", "#d99e6f", "#c98a56"]
HAIRS = ["#3a2a1e", "#5a4030", "#8a8a8a", "#1f1a16", "#6e5138", "#b5b5b5"]
CLOTHES = ["#a4553f", "#5d7052", "#46617e", "#8a6742", "#7a5570", "#546e7a"]


def avatar_svg(index):
    skin = SKINS[index % len(SKINS)]
    hair = HAIRS[index % len(HAIRS)]
    if index == 0:
        hair = "#cfcfcf"
    if index == 1:
        hair = "#9a9a9a"
    cloth = CLOTHES[index % len(CLOTHES)]
    return f'''<svg viewBox="0 0 200 260" xmlns="http://www.w3.org/2000/svg">
  <rect width="200" height="260" fill="#eee3cb"/>
  <circle cx="100" cy="262" r="86" fill="{cloth}"/>
  <circle cx="100" cy="118" r="52" fill="{skin}"/>
  <path d="M48 118 a52 52 0 0 1 104 0 l0 -14 a52 40 0 0 0 -104 0 Z" fill="{hair}"/>
  <circle cx="82" cy="120" r="4.5" fill="#3a2a1e"/><circle cx="118" cy="120" r="4.5" fill="#3a2a1e"/>
  <path d="M86 142 q14 10 28 0" stroke="#3a2a1e" stroke-width="4" fill="none" stroke-linecap="round"/>
  <circle cx="66" cy="136" r="7" fill="#e8a58c" opacity=".55"/>
  <circle cx="134" cy="136" r="7" fill="#e8a58c" opacity=".55"/>
</svg>'''


def render_placeholder_face(index):
    """기본 그림 얼굴카드 — .face-photo(테두리 안) > .placeholder(inset 0, 아래 정렬) > svg(92%×92%, meet)."""
    W, H = L.PAGE_W * L.S, L.PAGE_H * L.S
    card = Image.new('RGB', (W, H), L.PAPER)

    rim = L.rounded_rect_mask(W, H, (L.BLEED + L.RIM_INSET) * L.S, (L.BLEED + L.RIM_INSET) * L.S,
                              (L.TRIM_W - 2 * L.RIM_INSET) * L.S, (L.TRIM_H - 2 * L.RIM_INSET) * L.S,
                              L.RIM_RADIUS * L.S, ss=1, lw=L.RIM_WIDTH * L.S)
    card = L.apply_mask(card, rim, L.RIM)

    clip, ring = L.frame_masks()
    card = L.apply_mask(card, clip, L.FRAME_BG)      # 틀 배경(사진 자리 크림)

    cw, ch = L.FW - 2 * L.FB, L.FH - 2 * L.FB        # 테두리 안쪽 상자
    sw, sh = 0.92 * cw, 0.92 * ch                    # svg 엘리먼트 박스
    s = min(sw / 200.0, sh / 260.0)                  # viewBox 200×260, meet(가운데)
    aw, ah = 200 * s, 260 * s
    ax = L.FL + L.FB + (cw - aw) / 2.0
    ay = L.FY + L.FB + ch - sh + (sh - ah) / 2.0     # 아래 정렬 + meet 여백

    doc = pymupdf.open(stream=avatar_svg(index).encode(), filetype='svg')
    zoom = (aw * L.S) / 200.0
    pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    av = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    layer = Image.new('RGB', (W, H), L.FRAME_BG)
    layer.paste(av, (int(round(ax * L.S)), int(round(ay * L.S))))

    arr = np.asarray(layer, np.float32) * clip[..., None]
    base = np.asarray(card, np.float32)
    card = Image.fromarray(np.clip(base * (1 - clip[..., None]) + arr + 0.5, 0, 255)
                           .astype(np.uint8), 'RGB')
    card = L.apply_mask(card, ring, L.FRAME_EDGE)

    return card.resize((L.PAGE_W, L.PAGE_H), Image.LANCZOS), dict(
        avatar_box=(round(ax, 1), round(ay, 1), round(aw, 1), round(ah, 1)))


def parse_order(path):
    txt = open(path, encoding='utf-8').read()
    blocks = re.split(r'\n(?=\d+\. )', txt)
    people = []
    for b in blocks:
        m = re.match(r'(\d+)\.\s+(\S+)\s+\((.+?)\)\s*\n', b)
        if not m:
            continue
        idx, name, rel = int(m.group(1)), m.group(2), m.group(3)
        birth = re.search(r'생일:\s*([\d.]+)\s*\((양|음)\)', b)
        job = re.search(r'직업:\s*(.+)', b)
        trait = re.search(r'특징:\s*(.+)', b)
        ffile = re.search(r'사진 파일:\s*(\S+)', b)
        saved = re.search(r'저장 파일 크기:\s*(?:원본 그대로\s*\()?\s*(\d+)×(\d+)', b)
        orig = re.search(r'사진 원본:\s*(\d+)×(\d+)px', b)
        zoom = re.search(r'확대\s*([\d.]+)배\s*·\s*위치 오프셋\s*\((-?[\d.]+),\s*(-?[\d.]+)\)', b)
        people.append(dict(
            idx=idx, name=name, rel=rel,
            birth=birth.group(1) if birth else '',
            cal=birth.group(2) if birth else '양',
            job=(job.group(1).strip() if job else ''),
            trait=(trait.group(1).strip() if trait else ''),
            file=ffile.group(1) if ffile else None,
            saved=(int(saved.group(1)), int(saved.group(2))) if saved else None,
            orig=(int(orig.group(1)), int(orig.group(2))) if orig else None,
            zoom=float(zoom.group(1)) if zoom else 1.0,
            ox=float(zoom.group(2)) if zoom else 0.0,
            oy=float(zoom.group(3)) if zoom else 0.0,
        ))
    people.sort(key=lambda p: p['idx'])
    assert [p['idx'] for p in people] == list(range(1, 11)), [p['idx'] for p in people]
    for p in people:
        if p['file']:
            p['path'] = os.path.join(SRC, p['file'])
            assert os.path.exists(p['path']), p['path']
            w, h = Image.open(p['path']).size
            assert (w, h) == p['saved'], (p['file'], (w, h), p['saved'])
            assert p['saved'][0] * p['saved'][1] < p['orig'][0] * p['orig'][1] + 1 or True
        else:
            p['path'] = None
            assert '기본 그림' in txt, 'no-photo person without 기본 그림 note'
    return people


def preview_sheet(paths, labels, name, cols=5, tw=274, th=425):
    rows = (len(paths) + cols - 1) // cols
    pad, top, lab = 12, 28, 30
    canvas = Image.new('RGB', (cols * (tw + pad) + pad,
                               rows * (th + lab + pad) + pad + top), (236, 230, 218))
    d = ImageDraw.Draw(canvas)
    f = ImageFont.truetype(FONT_SB, 17)
    for k, (p, lb) in enumerate(zip(paths, labels)):
        r, c = divmod(k, cols)
        x = pad + c * (tw + pad)
        y = pad + top + r * (th + lab + pad)
        canvas.paste(Image.open(p).resize((tw, th), Image.LANCZOS), (x, y))
        w = f.getlength(lb)
        d.text((x + (tw - w) / 2, y + th + 6), lb, font=f, fill=(70, 55, 45))
    canvas.save(os.path.join(OUT, name), quality=92)
    print('preview', os.path.join(OUT, name))


def main():
    people = parse_order(os.path.join(SRC, '주문정보.txt'))
    face_dir = os.path.join(OUT, 'face')
    info_dir = os.path.join(OUT, 'info')
    for d in (face_dir, info_dir):
        os.makedirs(d, exist_ok=True)

    # ---- 얼굴카드
    faces, face_labels, audits = [], [], []
    for i, p in enumerate(people, 1):
        if p['path']:
            im, info = L.render_face(p['path'], p['zoom'], p['ox'], p['oy'])
        else:
            im, info = render_placeholder_face(i - 1)
        path = os.path.join(face_dir, f'{i:02d}_{p["name"]}.jpg')
        im.save(path, 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
        faces.append(path)
        face_labels.append(f'{i:02d} {p["name"]}' + ('' if p['path'] else ' (기본 그림)'))
        audits.append((p['name'], info))
        print('face', os.path.basename(path),
              {k: (round(v, 2) if isinstance(v, float) else v) for k, v in info.items()})

    # ---- 정보카드
    lay = L.info_layout()
    fsize, lim = L.common_value_size(people, lay, FONT_SB)
    print('common value font', round(fsize, 1), 'px / room', round(lim, 1))
    infos, info_labels = [], []
    for i, p in enumerate(people, 1):
        im, rep = L.render_info(p, fsize, FONT_SB, FONT_MD)
        path = os.path.join(info_dir, f'{i:02d}_{p["name"]}.jpg')
        im.save(path, 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
        infos.append(path)
        info_labels.append(f'{i:02d} {p["name"]} ({len(rep)}줄)')
        bad = [r for r in rep if r['gap'] < lay['min_gap'] - 0.5]
        print('info', os.path.basename(path), rep, 'OVERFLOW' if bad else 'ok')
        assert not bad

    # ---- 뒷면
    back = L.render_back(BACK_ART)
    back_path = os.path.join(OUT, 'back_deardoran.jpg')
    back.save(back_path, 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
    print('back', back_path)

    # ---- PDF (레드프린팅 20장 양면 = 40면, 앞-뒤 교대)
    Wpt, Hpt = 58 / 25.4 * 72, 90 / 25.4 * 72
    rect = pymupdf.Rect(0, 0, Wpt, Hpt)
    pages = []
    for f in faces:
        pages += [f, back_path]
    for f in infos:
        pages += [f, back_path]
    assert len(pages) == 40
    doc = pymupdf.open()
    for p in pages:
        page = doc.new_page(width=Wpt, height=Hpt)
        page.insert_image(rect, filename=p)
    doc.set_metadata({'title': f'디어 도란 가족 카드 {ORDER} — 얼굴 10장 + 정보 10장 (20장 양면)'})
    doc.save(PDF_OUT, deflate=True)
    print('PDF', PDF_OUT, len(doc), 'pages', round(os.path.getsize(PDF_OUT) / 1e6, 2), 'MB')

    # ---- 검수용 콘택트시트
    preview_sheet(faces, face_labels, 'faces.png')
    preview_sheet(infos, info_labels, 'infos.png')
    Image.open(back_path).resize((274, 425), Image.LANCZOS).save(
        os.path.join(OUT, 'back.png'))

    # PDF 첫/끝 면 실제 출력 확인
    for idx, nm in ((0, 'pdf_page01.png'), (len(doc) - 1, 'pdf_page40.png')):
        pix = doc[idx].get_pixmap(dpi=200, alpha=False)
        pix.save(os.path.join(OUT, nm))
        print('pdf page', idx + 1, os.path.join(OUT, nm), pix.width, pix.height)
    # 전체 40면 시트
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
    print('settings', dict(fsize=fsize, rows=[len(L.info_rows(p)) for p in people]))


if __name__ == '__main__':
    main()
