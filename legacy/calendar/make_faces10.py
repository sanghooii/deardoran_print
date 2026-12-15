# -*- coding: utf-8 -*-
"""2027 가족 생일 달력(10장 사진판)용 얼굴 원형 PNG 10장.

카드 10종(build_dd_10in.py)과 **완전히 같은 크롭·정방향·레터박스 제거 상태**를 쓰기 위해,
카드 렌더 결과(10in/face/*.jpg)에서 YuNet 으로 얼굴을 찾고 그 좌표를 원본 좌표로 되돌린 뒤
원본에서 정사각 창을 잘라 원형으로 만든다(카드 아치틀·명패는 들어가지 않는다).

출력: work/deardoran-poster/faces10/{01..10}_{이름}.png  (640×640 RGBA, 원 밖 투명)
"""
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = '/workspace'
sys.path.insert(0, os.path.join(ROOT, 'work/deardoran-print'))
import build_dd_10in as B10  # noqa: E402  (PEOPLE·resolve·기하 재사용, main() 은 돌지 않는다)

import build_calendar as bc  # noqa: E402

OUT = os.path.join(ROOT, 'work/deardoran-poster/faces10')
SIZE = 640
SS = 4            # 원 마스크 슈퍼샘플
FACE_FRAC = 0.52  # 원 지름 대비 얼굴 높이
FACE_CY = 0.46    # 얼굴 중심의 세로 위치(원 안 비율) — 살짝 위
YUNET = os.path.join(ROOT, 'work/mg/yunet.onnx')

# per-photo 미세 조정: side 배율 · 세로 위치 (기본값으로 먼저 뽑고 눈으로 보고 조정)
TUNE = {
    '정상준': dict(side=1.95, cy=0.46),
    '박창수': dict(side=1.95, cy=0.46),
    '박여빈': dict(side=2.35, cy=0.47),   # 베일 윗면까지 원 안에 (잘림 방지)
    '최순화': dict(side=1.95, cy=0.46),
    '박상훈': dict(side=1.95, cy=0.46),
    '이은별': dict(side=1.95, cy=0.46),
    '박이한 · 웃는 얼굴': dict(side=1.95, cy=0.46),
    '박이한 · 머그컵': dict(side=1.95, cy=0.46),
    '박이한 · 꼬물이': dict(side=1.60, cy=0.50),   # 아기 얼굴이 커서 조금 넓게, 이름표까지
    '박이한 · 한복 돌사진': dict(side=1.95, cy=0.46),
}


def detect_card_face(card_jpg):
    det = cv2.FaceDetectorYN.create(YUNET, '', (320, 320), 0.5, 0.3, 5000)
    im = Image.open(card_jpg).convert('RGB')
    a = np.array(im)
    bgr = cv2.cvtColor(a, cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    det.setInputSize((w, h))
    _, fs = det.detect(bgr)
    if fs is None or len(fs) == 0:
        raise RuntimeError(f'얼굴 검출 실패: {card_jpg}')
    fs = sorted(fs, key=lambda f: -f[-1])
    x, y, fw, fh = [float(v) for v in fs[0][:4]]
    return x, y, fw, fh, float(fs[0][-1])


def circle(src_img, side, cx, cy):
    """원본에서 side×side 창(중심 cx,cy) → 640 원형 PNG."""
    w, h = src_img.size
    side = min(side, w, h)
    left = cx - side / 2
    top = cy - side / 2
    left = max(0, min(left, w - side))
    top = max(0, min(top, h - side))
    box = (int(round(left)), int(round(top)),
           int(round(left + side)), int(round(top + side)))
    crop = src_img.crop(box).resize((SIZE, SIZE), Image.LANCZOS)
    # 원본이 목표 해상도보다 작으면 살짝 샤픈해서 업스케일 뭉개짐을 줄인다
    if side < SIZE * 0.9:
        crop = crop.filter(ImageFilter.UnsharpMask(radius=1.6, percent=95, threshold=2))

    m = Image.new('L', (SIZE * SS, SIZE * SS), 0)
    d = ImageDraw.Draw(m)
    c, r = SIZE * SS / 2, SIZE * SS / 2 - 2 * SS
    d.ellipse([c - r, c - r, c + r, c + r], fill=255)
    m = m.resize((SIZE, SIZE), Image.LANCZOS)

    out = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    out.paste(crop.convert('RGB'), (0, 0), m)
    return out, side, box


def main():
    os.makedirs(OUT, exist_ok=True)
    people = [B10.resolve(p) for p in B10.PEOPLE]
    FW, FH, CX, CY = B10.FW, B10.FH, B10.CX, B10.CY

    audit = []
    for i, p in enumerate(people, 1):
        label = p['label']
        tune = TUNE[label]
        card_jpg = os.path.join(ROOT, 'work/deardoran-print/10in/face',
                                f'{i:02d}_{label.replace(" ", "")}.jpg')
        fx, fy, fw, fh, score = detect_card_face(card_jpg)

        # 카드 좌표 → 원본 좌표
        w, h = Image.open(os.path.join(ROOT, p['path'])).size
        s = B10.base_scale(w, h) * p['zoom']

        def to_src_x(cx_card):
            return (cx_card - CX - p['ox'] * FW) / s + w / 2.0

        def to_src_y(cy_card):
            return (cy_card - CY - p['oy'] * FH) / s + h / 2.0

        fcx, fcy = fx + fw / 2.0, fy + fh / 2.0
        scx, scy = to_src_x(fcx), to_src_y(fcy)
        face_h_src = fh / s
        side = face_h_src * tune['side']        # 1.95 → 원 지름의 약 51%가 얼굴
        cy = scy + (tune['cy'] - 0.5) * side

        src = ImageOps.exif_transpose(Image.open(os.path.join(ROOT, p['path']))).convert('RGB')
        img, used, box = circle(src, side, scx, cy)
        name = f'{i:02d}_{label.replace(" ", "")}'
        path = os.path.join(OUT, name + '.png')
        img.save(path)
        eff = used / (38.4 / 25.4)   # 표지 원 38.4mm 기준 실효 dpi
        audit.append((i, label, round(score, 2), (w, h), round(face_h_src, 0),
                      round(used, 0), box, round(eff), name))
        print(f'{i:02d} {label:16s} score {score:.2f} src {w}x{h} '
              f'face {face_h_src:.0f}px side {used:.0f}px box {box} ≈{eff:.0f}dpi → {name}.png')

    # 검수용 시트 (크림 배경 위 10개)
    cols, tw, pad, top = 5, 300, 24, 60
    rows = (len(audit) + cols - 1) // cols
    W = cols * (tw + pad) + pad
    H = top + rows * (tw + 54 + pad) + pad
    cv = Image.new('RGB', (W, H), (250, 245, 236))
    d = ImageDraw.Draw(cv)
    for k, (i, label, *_rest) in enumerate(audit):
        r, c = divmod(k, cols)
        x = pad + c * (tw + pad)
        y = top + r * (tw + 54 + pad)
        ic = Image.open(os.path.join(OUT, _rest[-1] + '.png')).resize((tw, tw), Image.LANCZOS)
        bg = Image.new('RGB', (tw, tw), (250, 245, 236))
        bg.paste(ic, (0, 0), ic)
        cv.paste(bg, (x, y))
        d.text((x + tw / 2, y + tw + 12), f'{i}. {label}', anchor='ma', fill=(61, 44, 37))
    cv.save(os.path.join(OUT, '_check_faces10.png'))
    print('sheet', os.path.join(OUT, '_check_faces10.png'), cv.size)


if __name__ == '__main__':
    main()
