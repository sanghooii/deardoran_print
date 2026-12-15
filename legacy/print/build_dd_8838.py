# -*- coding: utf-8 -*-
"""DD-261213-8838 인쇄용 카드 20장(앞 20 + 뒷 20 = 40면) 생성.

사용:
  python3 work/deardoran-print/build_dd_8838.py [--alpha cream|black]
"""
import argparse
import os
import re
import sys

import pymupdf
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dd_print_lib as L

ORDER = 'DD-261213-8838'
SRC = 'downloads/dd-order-8838'
OUT = 'downloads/dd-order-8838/cards'
BACK_ART = 'work/deardoran-editor/assets/card-back.png'
FONT_SB = 'work/mg/fonts/Pretendard-SemiBold.otf'
FONT_MD = 'work/mg/fonts/Pretendard-Medium.otf'
PDF_OUT = 'downloads/deardoran_order_DD-261213-8838.pdf'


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
        zoom = re.search(r'확대\s*([\d.]+)배\s*·\s*위치 오프셋\s*\((-?[\d.]+),\s*(-?[\d.]+)\)', b)
        o = re.search(r'사진 원본:\s*(\d+)×(\d+)px', b)
        people.append(dict(
            idx=idx, name=name, rel=rel,
            birth=birth.group(1) if birth else '',
            cal=birth.group(2) if birth else '양',
            job=(job.group(1).strip() if job else ''),
            trait=(trait.group(1).strip() if trait else ''),
            file=ffile.group(1) if ffile else '',
            zoom=float(zoom.group(1)) if zoom else 1.0,
            ox=float(zoom.group(2)) if zoom else 0.0,
            oy=float(zoom.group(3)) if zoom else 0.0,
            ow=int(o.group(1)) if o else 0,
            oh=int(o.group(2)) if o else 0,
        ))
    people.sort(key=lambda p: p['idx'])
    assert len(people) == 10, len(people)
    for p in people:
        p['path'] = os.path.join(SRC, p['file'])
        assert os.path.exists(p['path']), p['path']
        w, h = Image.open(p['path']).size
        assert (w, h) == (p['ow'], p['oh']), (p['file'], (w, h), (p['ow'], p['oh']))
    return people


def main():
    global PDF_OUT
    ap = argparse.ArgumentParser()
    ap.add_argument('--alpha', choices=('cream', 'black'), default='cream')
    ap.add_argument('--outdir', default=None)
    ap.add_argument('--pdf', default=PDF_OUT)
    args = ap.parse_args()

    people = parse_order(os.path.join(SRC, '주문정보.txt'))
    out = args.outdir or (OUT if args.alpha == 'cream' else OUT + '_alpha' + args.alpha)
    if args.pdf != PDF_OUT:
        PDF_OUT = args.pdf
    face_dir = os.path.join(out, 'face')
    info_dir = os.path.join(out, 'info')
    os.makedirs(face_dir, exist_ok=True)
    os.makedirs(info_dir, exist_ok=True)
    os.makedirs(os.path.join(out, 'preview'), exist_ok=True)

    if args.alpha == 'black':
        L.PHOTO_BG = (0, 0, 0)

    # ---- 얼굴카드
    faces, audits = [], []
    for i, p in enumerate(people, 1):
        im, info = L.render_face(p['path'], p['zoom'], p['ox'], p['oy'])
        path = os.path.join(face_dir, f'{i:02d}_{p["name"]}.jpg')
        im.save(path, 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
        faces.append(path)
        audits.append((p['name'], info))
        print('face', os.path.basename(path), {k: round(v, 2) for k, v in info.items()})

    # ---- 정보카드
    lay = L.info_layout()
    fsize, lim = L.common_value_size(people, lay, FONT_SB)
    print('common value font', round(fsize, 1), 'px / room', round(lim, 1))
    infos = []
    for i, p in enumerate(people, 1):
        im, rep = L.render_info(p, fsize, FONT_SB, FONT_MD)
        path = os.path.join(info_dir, f'{i:02d}_{p["name"]}.jpg')
        im.save(path, 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
        infos.append(path)
        bad = [r for r in rep if r['gap'] < lay['min_gap'] - 0.5]
        print('info', os.path.basename(path), rep, 'OVERFLOW' if bad else 'ok')
        assert not bad

    # ---- 뒷면
    back = L.render_back(BACK_ART)
    back_path = os.path.join(out, 'back_deardoran.jpg')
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
    def sheet(paths, name, cols=5):
        thumbs = [Image.open(p) for p in paths]
        tw, th = 274, 425
        rows = (len(thumbs) + cols - 1) // cols
        pad, top = 12, 28
        canvas = Image.new('RGB', (cols * (tw + pad) + pad, rows * (th + pad) + pad + top), (236, 230, 218))
        for k, t in enumerate(thumbs):
            r, c = divmod(k, cols)
            canvas.paste(t.resize((tw, th), Image.LANCZOS),
                         (pad + c * (tw + pad), pad + top + r * (th + pad)))
        canvas.save(os.path.join(out, 'preview', name), quality=92)
        print('preview', os.path.join(out, 'preview', name))

    sheet(faces, 'faces_10.png')
    sheet(infos, 'infos_10.png')
    Image.open(back_path).resize((274, 425), Image.LANCZOS).save(
        os.path.join(out, 'preview', 'back.png'))
    print('settings', dict(alpha=args.alpha, fsize=fsize))


if __name__ == '__main__':
    main()
