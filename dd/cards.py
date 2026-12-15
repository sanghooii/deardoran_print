# -*- coding: utf-8 -*-
"""가족 메모리 게임 카드 — 주문 1건을 레드프린팅 인쇄용 40면 PDF로.

    python3 -m dd.cards orders/DD-261214-9823          # 주문 폴더
    python3 -m dd.cards orders/DD-261214-9823 --out out

결과 (out/DD-…/):
    DD-…_카드_인쇄용.pdf   레드프린팅 업로드용 40면 (58×90mm, 앞-뒤 교대)
    DD-…_검수_앞면.png     앞면 20장 한눈에 (사람 확인용)
    DD-…_검수_40면.png     PDF 40면 실제 출력 축소본
    DD-…_검수.json         카드별 기록 (사진 실효 해상도, 명패 축소 여부, 경고)

면 순서 (레드프린팅 포토카드 20장 양면):
    이름형·호칭형  [얼굴A, 뒷면][얼굴A, 뒷면][얼굴B, 뒷면][얼굴B, 뒷면] … [질문, 뒷면] …
    매칭형        [얼굴01, 뒷면] … [얼굴10, 뒷면] [정보01, 뒷면] … [정보10, 뒷면]
                  (빈 칸은 얼굴 쪽·정보 쪽 모두 질문 카드)
"""
import argparse
import json
import os
import tempfile

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import cardlib as L
from . import cardparts as C
from . import order as O
from .paths import FONT_SB, FONT_MD, OUT

PAGE_PT = (58 / 25.4 * 72, 90 / 25.4 * 72)
DPI_WARN = 200      # 이보다 낮으면 경고 (흐릿할 수 있음)
DPI_BAD = 150       # 이보다 낮으면 강한 경고 (교체 요청 권장)

# ---------------------------------------------------------------- 기본 그림 (편집기 avatarArt)
SKINS = ["#f2c9a4", "#e8b58c", "#d99e6f", "#c98a56"]
HAIRS = ["#3a2a1e", "#5a4030", "#8a8a8a", "#1f1a16", "#6e5138", "#b5b5b5"]
CLOTHES = ["#a4553f", "#5d7052", "#46617e", "#8a6742", "#7a5570", "#546e7a"]


def avatar_svg(index):
    """editor/assets/app.js avatarArt(index) 그대로. index = 칸 번호 - 1."""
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


def render_avatar_face(index):
    """기본 그림 얼굴카드 (legacy build_dd_9488.render_placeholder_face 와 같음)."""
    W, H = L.PAGE_W * L.S, L.PAGE_H * L.S
    card = Image.new('RGB', (W, H), L.PAPER)
    rim = L.rounded_rect_mask(W, H, (L.BLEED + L.RIM_INSET) * L.S, (L.BLEED + L.RIM_INSET) * L.S,
                              (L.TRIM_W - 2 * L.RIM_INSET) * L.S, (L.TRIM_H - 2 * L.RIM_INSET) * L.S,
                              L.RIM_RADIUS * L.S, ss=1, lw=L.RIM_WIDTH * L.S)
    card = L.apply_mask(card, rim, L.RIM)
    clip, ring = L.frame_masks()
    card = L.apply_mask(card, clip, L.FRAME_BG)
    cw, ch = L.FW - 2 * L.FB, L.FH - 2 * L.FB
    sw, sh = 0.92 * cw, 0.92 * ch
    s = min(sw / 200.0, sh / 260.0)
    aw, ah = 200 * s, 260 * s
    ax = L.FL + L.FB + (cw - aw) / 2.0
    ay = L.FY + L.FB + ch - sh + (sh - ah) / 2.0
    doc = pymupdf.open(stream=avatar_svg(index).encode(), filetype='svg')
    zoom = (aw * L.S) / 200.0
    pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    av = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    layer = Image.new('RGB', (W, H), L.FRAME_BG)
    layer.paste(av, (int(round(ax * L.S)), int(round(ay * L.S))))
    arr = np.asarray(layer, np.float32) * clip[..., None]
    base = np.asarray(card, np.float32)
    card = Image.fromarray(np.clip(base * (1 - clip[..., None]) + arr + 0.5, 0, 255).astype(np.uint8), 'RGB')
    card = L.apply_mask(card, ring, L.FRAME_EDGE)
    return card.resize((L.PAGE_W, L.PAGE_H), Image.LANCZOS)


# ---------------------------------------------------------------- 카드 1장씩
def _photo_path(p, tmp):
    """EXIF 회전이 있는 원본이면 회전을 적용한 사본을 쓴다 (편집기 브라우저 표시와 같게)."""
    im = Image.open(p.path)
    if im.size == p.saved:
        return p.path, None
    t = ImageOps.exif_transpose(im)
    if t.size == p.saved:
        out = os.path.join(tmp, f'exif_{p.idx:02d}.png')
        t.save(out)
        return out, 'EXIF 회전 적용'
    raise O.OrderError(f'{p.idx}번 사진 크기 불일치 {im.size} ≠ {p.saved}')


def render_face(p, kind, tmp):
    """얼굴 카드 1장 → (이미지, 기록)."""
    rec = dict(칸=p.idx, 이름=p.name, 호칭=p.rel, 사진=p.file or '기본 그림')
    if p.path:
        src, note = _photo_path(p, tmp)
        card, info = L.render_face(src, p.zoom, p.ox, p.oy)
        eff = L.DPI / (info['cover_scale'] * p.zoom)
        rec.update(확대=p.zoom, 오프셋=[p.ox, p.oy], 실효dpi=round(eff))
        if note:
            rec['메모'] = note
        if eff < DPI_BAD:
            rec['경고'] = f'사진 해상도 매우 낮음 ({round(eff)}dpi) — 교체 요청 권장'
        elif eff < DPI_WARN:
            rec['경고'] = f'사진 해상도 낮음 ({round(eff)}dpi) — 미리보기로 선명도 확인'
    else:
        card = render_avatar_face(p.idx - 1)
    text = p.card_text(kind)
    if text:
        plate, m = C.render_plate(text)
        card = card.convert('RGBA')
        card.alpha_composite(plate, (int(round(L.BLEED + C.cq(m['left']))),
                                     int(round(L.BLEED + C.cq(m['top'])))))
        card = card.convert('RGB')
        _, shrunk = C.plate_fit(text)
        rec['명패'] = dict(글자=text, 크기cqw=round(m['fs'], 2), 폭cqw=round(m['w'], 1))
        if shrunk:
            rec['경고'] = (rec.get('경고', '') + ' / ' if rec.get('경고') else '') + \
                f'명패 글자가 길어 {round(m["fs"], 1)}cqw로 줄임 — 미리보기 확인'
    return card, rec


def info_dict(p):
    return dict(name=p.name, birth=p.birth_text, cal=p.cal, rel=p.rel, job=p.job, trait=p.trait)


def render_infos(people):
    """매칭형 정보 카드들 — 값 글자 크기는 한 주문 안에서 통일 (legacy 9488 방식)."""
    lay = L.info_layout()
    ds = [info_dict(p) for p in people]
    fsize, lim = L.common_value_size(ds, lay, FONT_SB)
    out = []
    for p, d in zip(people, ds):
        fs_name = L.info_name_size(d['name'], FONT_SB, lay)
        im, rep = L.render_info(d, fsize, FONT_SB, FONT_MD, fs_name=fs_name)
        bad = [r for r in rep if r['gap'] < lay['min_gap'] - 0.5]
        rec = dict(칸=p.idx, 이름=p.name, 줄수=len(rep), 값글자px=fsize,
                   이름글자px=round(fs_name, 1))
        if fs_name < lay['fs_name'] * 0.99:
            rec['메모'] = '이름이 길어 배지 글자 축소'
        if bad:
            rec['경고'] = '정보 값이 라벨과 너무 가까움 — 미리보기 확인'
        out.append((im, rec))
    return out


# ---------------------------------------------------------------- 검수 이미지
def contact_sheet(items, path, cols=5, tw=274, th=425):
    """items: [(PIL.Image, 윗줄, 아랫줄, 경고여부)]"""
    rows = (len(items) + cols - 1) // cols
    pad, lab = 12, 44
    sheet = Image.new('RGB', (cols * (tw + pad) + pad, rows * (th + lab + pad) + pad), (236, 230, 218))
    d = ImageDraw.Draw(sheet)
    f1 = ImageFont.truetype(FONT_SB, 17)
    f2 = ImageFont.truetype(FONT_MD, 13)
    for k, (im, l1, l2, warn) in enumerate(items):
        r, c = divmod(k, cols)
        x, y = pad + c * (tw + pad), pad + r * (th + lab + pad)
        sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y))
        if warn:
            d.rectangle([x - 4, y - 4, x + tw + 3, y + th + 3], outline=(200, 40, 30), width=4)
        d.text((x + (tw - f1.getlength(l1)) / 2, y + th + 4), l1, font=f1, fill=(70, 55, 45))
        if l2:
            d.text((x + (tw - f2.getlength(l2)) / 2, y + th + 25), l2, font=f2,
                   fill=(200, 40, 30) if warn else (130, 110, 95))
    sheet.save(path)


def pdf_sheet(doc, path, cols=10):
    thumbs = []
    for i in range(len(doc)):
        pix = doc[i].get_pixmap(dpi=40, alpha=False)
        thumbs.append(Image.frombytes('RGB', (pix.width, pix.height), pix.samples))
    tw, th = thumbs[0].size
    pad = 6
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * (tw + pad) + pad, rows * (th + pad) + pad), (236, 230, 218))
    for k, t in enumerate(thumbs):
        r, c = divmod(k, cols)
        sheet.paste(t, (pad + c * (tw + pad), pad + r * (th + pad)))
    sheet.save(path)


# ---------------------------------------------------------------- 주문 1건
def build(folder, out_root=OUT):
    o = O.load(folder)
    out = os.path.join(out_root, o.order_no)
    os.makedirs(out, exist_ok=True)
    people = sorted(o.people, key=lambda p: p.idx)
    q_img, _ = C.render_question()
    back = C.render_back()
    records, fronts, sheet_items = [], [], []

    with tempfile.TemporaryDirectory() as tmp:
        faces = []
        for p in people:
            im, rec = render_face(p, o.kind, tmp)
            faces.append((im, rec))

    def add(im, rec, label):
        fronts.append(im)
        records.append(rec)
        warn = rec.get('경고', '')
        sub = warn if warn else (f"{rec['실효dpi']}dpi" if '실효dpi' in rec else rec.get('사진', ''))
        sheet_items.append((im, label, sub, bool(warn)))

    q_rec = dict(카드='질문 카드')
    if o.kind in (O.KIND_NAME, O.KIND_REL):
        for im, rec in faces:
            for k in (1, 2):
                add(im, dict(rec, 카드=f'얼굴 {k}/2'), f"{rec['칸']}. {rec.get('명패', {}).get('글자', '')} ({k}/2)")
        for i in range(o.q_pairs * 2):
            add(q_img, q_rec, f'질문 카드 {i + 1}/{o.q_pairs * 2}')
    else:
        for im, rec in faces:
            add(im, dict(rec, 카드='얼굴'), f"얼굴 {rec['칸']}. {rec['이름']}")
        for i in range(o.q_pairs):
            add(q_img, q_rec, f'질문 카드 (얼굴 쪽 {i + 1})')
        for im, rec in render_infos(people):
            add(im, dict(rec, 카드='정보'), f"정보 {rec['칸']}. {rec['이름']} ({rec['줄수']}줄)")
        for i in range(o.q_pairs):
            add(q_img, q_rec, f'질문 카드 (정보 쪽 {i + 1})')
    if len(fronts) != 20:
        raise O.OrderError(f'카드 수가 20장이 아님: {len(fronts)}')

    # PDF — 면마다 300dpi JPEG 1장 (legacy 와 같은 방식)
    tmpd = os.path.join(out, '_cards')
    os.makedirs(tmpd, exist_ok=True)
    back_path = os.path.join(tmpd, 'back.jpg')
    back.save(back_path, 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
    cache = {}
    doc = pymupdf.open()
    rect = pymupdf.Rect(0, 0, *PAGE_PT)
    for i, im in enumerate(fronts):
        key = id(im)
        if key not in cache:
            cache[key] = os.path.join(tmpd, f'front_{len(cache) + 1:02d}.jpg')
            im.save(cache[key], 'JPEG', quality=95, subsampling=0, dpi=(L.DPI, L.DPI))
        for path in (cache[key], back_path):
            doc.new_page(width=PAGE_PT[0], height=PAGE_PT[1]).insert_image(rect, filename=path)
    assert len(doc) == 40
    doc.set_metadata({'title': f'디어 도란 가족 카드 {o.order_no} — {O.KIND_LABEL[o.kind]} (20장 40면)',
                      'subject': '레드프린팅 포토카드 54×86mm (작업 58×90mm, 도련 2mm) 300dpi',
                      'creator': 'deardoran_print dd.cards'})
    pdf_path = os.path.join(out, f'{o.order_no}_카드_인쇄용.pdf')
    doc.save(pdf_path, deflate=True)

    # 출력 점검: 면 수·크기·이미지 크기
    chk = pymupdf.open(pdf_path)
    problems = []
    for i, pg in enumerate(chk):
        if abs(pg.rect.width - PAGE_PT[0]) > 0.01 or abs(pg.rect.height - PAGE_PT[1]) > 0.01:
            problems.append(f'{i + 1}면 크기 이상')
        imgs = pg.get_images()
        if len(imgs) != 1 or (imgs[0][2], imgs[0][3]) != (L.PAGE_W, L.PAGE_H):
            problems.append(f'{i + 1}면 이미지 이상')
    contact_sheet(sheet_items, os.path.join(out, f'{o.order_no}_검수_앞면.png'))
    pdf_sheet(chk, os.path.join(out, f'{o.order_no}_검수_40면.png'))

    warns = [f"{r.get('칸', '')}번 {r['경고']}" for r in records if r.get('경고')]
    warns = list(dict.fromkeys(warns)) + problems + o.warnings
    summary = dict(주문번호=o.order_no, 유형=O.KIND_LABEL[o.kind], 제출=o.submitted,
                   입력인원=len(people), 질문카드쌍=o.q_pairs, 면수=len(chk),
                   PDF=os.path.basename(pdf_path), 경고=warns, 카드=records)
    with open(os.path.join(out, f'{o.order_no}_검수.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    return summary, out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folder', help='주문 폴더 (주문정보.txt + 사진)')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    s, out = build(a.folder, a.out)
    print(f"{s['주문번호']} · {s['유형']} · 입력 {s['입력인원']}명 + 질문카드 {s['질문카드쌍']}쌍 · {s['면수']}면")
    print('결과 폴더:', out)
    print('경고:', '없음' if not s['경고'] else '')
    for w in s['경고']:
        print('  -', w)


if __name__ == '__main__':
    main()
