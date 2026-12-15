# -*- coding: utf-8 -*-
"""테스트용 가짜 주문 폴더 만들기 (실제 고객 사진 없이 합성 이미지 사용).

    python3 tests/fixtures.py /tmp/dd-fixtures
"""
import os
import sys

from PIL import Image, ImageDraw


def fake_photo(path, w, h, hue):
    im = Image.new('RGB', (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(90 + 120 * t), int(120 + hue * t), int(160 - 60 * t)))
    r = min(w, h) // 5
    d.ellipse([w // 2 - r, h // 2 - int(r * 1.25), w // 2 + r, h // 2 + int(r * 1.25)], fill=(240, 200, 170))
    d.ellipse([w // 2 - r // 2, h // 2 - r // 3, w // 2 - r // 3, h // 2 - r // 6], fill=(40, 30, 20))
    d.ellipse([w // 2 + r // 3, h // 2 - r // 3, w // 2 + r // 2, h // 2 - r // 6], fill=(40, 30, 20))
    im.save(path, quality=92)


HEAD = """[디어 도란 가족 카드 주문]
주문번호: {no}
제출 시각: 2026년 12월 15일 화요일 오후 9:00
유형: {label}
상품: {product}
구성: 입력한 가족 {n}명{q}
스마트스토어 주문 메모의 주문번호와 대조해 주세요.

"""


def photo_block(i, label, w, h, zoom=1.2, ox=0.0, oy=0.0):
    return (f"   사진 파일: {i:02d}_{label}.jpg\n   사진 원본: {w}×{h}px\n"
            f"   저장 파일 크기: 원본 그대로 ({w}×{h}px)\n"
            f"   확대 {zoom:.2f}배 · 위치 오프셋 ({ox:.3f}, {oy:.3f})\n"
            "   (위치 오프셋은 사진 틀 너비·높이 대비 비율입니다. 편집기 미리보기와 같은 크롭으로 제작해 주세요.)\n")


def order(root, no, kind, people):
    """people: [(칸, 첫째, 둘째, 사진여부, 추가줄들)]"""
    label = {'name': '같은 사진 찾기 (이름)', 'rel': '같은 사진 찾기 (호칭)', 'match': '얼굴·정보 매칭'}[kind]
    product = '디어 도란 가족 메모리 게임 — ' + label
    q = 10 - len(people)
    txt = HEAD.format(no=no, label=label, product=product, n=len(people),
                      q=f' + 질문 카드 {q}쌍 (남는 칸)' if q else ' (10쌍 모두 채움)')
    folder = os.path.join(root, no)
    os.makedirs(folder, exist_ok=True)
    for k, (i, first, second, photo, extra) in enumerate(people):
        txt += f"{i}. {first}{f' ({second})' if second else ''}\n"
        for line in extra:
            txt += f"   {line}\n"
        if photo:
            w, h = photo
            fake_photo(os.path.join(folder, f'{i:02d}_{first}.jpg'), w, h, 40 + 15 * k)
            txt += photo_block(i, first, w, h, zoom=1.1 + 0.1 * k, ox=0.05 * (k % 3 - 1))
        else:
            txt += "   사진: 없음 (기본 그림 사용)\n"
        txt += "\n"
    if q:
        txt += f"[질문 카드 {q}쌍 = {q * 2}장]\n   입력하지 않은 {q}칸은 디어도란 질문 카드로 제작해 주세요.\n"
    open(os.path.join(folder, '주문정보.txt'), 'w', encoding='utf-8').write(txt)
    return folder


def make_all(root):
    order(root, 'DD-000000-0001', 'rel', [
        (1, '할머니', '김복순', (1500, 2000), []),
        (2, '큰외할아버지', '', (2000, 1500), []),
        (3, '우리 집 막내 강아지', '', None, []),
        (5, '엄마', '이은별', (600, 800), []),          # 저해상도
    ])
    order(root, 'DD-000000-0002', 'name', [
        (1, '박이한', '나', (1800, 2400), []),
    ])
    order(root, 'DD-000000-0003', 'match', [
        (1, '김복순', '할머니', (1500, 2000), ['생일: 1948.03.12 (음)', '직업: 전직 초등학교 교사',
                                             '특징: 노래를 아주 잘 부르심']),
        (2, '남궁민수아', '', None, ['생일: 2019.08.19 (양)']),
        (4, '김민준', '아빠', (900, 1200), ['생일: 1982.06.25 (양)', '직업: 회계사']),
    ])


if __name__ == '__main__':
    make_all(sys.argv[1] if len(sys.argv) > 1 else '/tmp/dd-fixtures')
