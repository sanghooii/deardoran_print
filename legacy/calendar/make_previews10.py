# -*- coding: utf-8 -*-
"""10장 사진판 달력 미리보기 2종.

① downloads/deardoran_2027_calendar_10photos_preview.png — 표지 크게 + 생일 있는 달(3·4·10·12월)
② downloads/deardoran_2027_calendar_10photos_all13.png — 표지 + 1~12월 13장 한눈에
"""
import os

from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = '/workspace'
SRC = os.path.join(BASE, 'pages10')
FONT = '/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf'
BG = '#EFE7DA'
INK = '#3D2C25'
GREY = '#6B5748'


def load(i):
    return Image.open(os.path.join(SRC, f'page-{i:02d}.png')).convert('RGB')


def fit(im, w):
    return im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)


def sheet_main():
    """표지 + 3·4·10·12월"""
    COVER_W, MON_W = 900, 560
    GAP, PAD, CAP = 30, 56, 46
    cover = fit(load(0), COVER_W)
    months = [(m, fit(load(m), MON_W)) for m in (3, 4, 10, 12)]
    mh = months[0][1].height

    right_w = MON_W * 2 + GAP
    right_h = mh * 2 + CAP + GAP + CAP
    top_h = 134
    W = PAD * 2 + COVER_W + GAP * 2 + right_w
    H = top_h + max(cover.height + CAP, right_h) + PAD
    cv = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(cv)

    f_title = ImageFont.truetype(FONT, 40)
    f_sub = ImageFont.truetype(FONT, 22)
    f_cap = ImageFont.truetype(FONT, 24)

    d.text((PAD, 20), '2027 우리 가족 생일 달력 · 10장 사진판', font=f_title, fill=INK)
    d.text((PAD, 82), 'A3 13장(표지 + 1~12월) · 레드프린팅 타공형 벽걸이 캘린더 규격 301×424mm',
           font=f_sub, fill=GREY)

    # 표지
    x = PAD
    cv.paste(cover, (x, top_h))
    d.rectangle([x - 1, top_h - 1, x + cover.width, top_h + cover.height], outline='#D6C9B6')
    d.text((x + cover.width // 2, top_h + cover.height + 12), '표지 — 가족 10장 사진',
           font=f_cap, fill=INK, anchor='ma')

    # 생일 있는 달 2×2
    labels = {3: '3월 · 15일 최순화', 4: '4월 · 14일 박창수(음 3.8) · 29일 박여빈',
              10: '10월 · 1일 박이한', 12: '12월 · 10일 박상훈 · 18일 이은별'}
    rx = PAD + COVER_W + GAP * 2
    for k, (m, im) in enumerate(months):
        r, c = divmod(k, 2)
        x = rx + c * (MON_W + GAP)
        y = top_h + r * (mh + CAP + GAP)
        cv.paste(im, (x, y))
        d.rectangle([x - 1, y - 1, x + MON_W, y + im.height], outline='#D6C9B6')
        d.text((x + MON_W // 2, y + im.height + 10), labels[m], font=f_cap, fill=GREY, anchor='ma')

    out = os.path.join(ROOT, 'downloads/deardoran_2027_calendar_10photos_preview.png')
    cv.save(out, optimize=True)
    print('preview', out, cv.size, f'{os.path.getsize(out)/1e6:.2f}MB')


def sheet_all13():
    CW = 560
    GAP, M, CAP = 26, 50, 30
    TW = [load(i) for i in range(13)]
    TH = round(CW * 424 / 301)
    cols, rows = 5, 3
    W = M * 2 + CW * cols + GAP * (cols - 1)
    H = M * 2 + (TH + CAP) * rows + GAP * (rows - 1)
    cv = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(cv)
    f = ImageFont.truetype(FONT, 22)
    titles = ['표지'] + [f'2027 · {m:02d}월' for m in range(1, 13)]
    for i, im in enumerate(TW):
        r, c = divmod(i, cols)
        x = M + c * (CW + GAP)
        y = M + r * (TH + CAP + GAP)
        cv.paste(im.resize((CW, TH), Image.LANCZOS), (x, y))
        d.rectangle([x - 1, y - 1, x + CW, y + TH], outline='#D6C9B6')
        d.text((x + 2, y + TH + 6), titles[i], font=f, fill=GREY)
    out = os.path.join(ROOT, 'downloads/deardoran_2027_calendar_10photos_all13.png')
    cv.save(out, optimize=True)
    print('all13', out, cv.size, f'{os.path.getsize(out)/1e6:.2f}MB')


if __name__ == '__main__':
    sheet_main()
    sheet_all13()
