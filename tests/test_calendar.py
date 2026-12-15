# -*- coding: utf-8 -*-
"""달력 생성기 점검.

1) 회귀: 피클 확정본(2027 가족 10컷판)을 새 생성기로 다시 만들어 원본 PDF와 픽셀 비교.
   준비물(저장소 밖, 개인정보라 커밋 안 함): 기준 폴더의 family10.json, faces10/*.png, ref_cal.pdf.
   없으면 건너뛴다.
2) 합성 주문: 30명·같은 날 생일·음력 30일·윤년 2/29·두 해에 걸친 시작월 → 점검 문제 0 이어야 함.

    python3 tests/test_calendar.py [--ref /path/to/ref]
"""
import argparse
import datetime
import json
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dd import calendar as C  # noqa: E402
from dd import holidays as H  # noqa: E402
from dd.paths import OUT  # noqa: E402

TMP = os.path.join(OUT, '_test_calendar')


# ---------------------------------------------------------------- 1) 회귀
def family10_spec(ref):
    """기준 폴더의 family10.json 으로 피클 확정본과 같은 입력을 만든다.
    (실제 가족 이름·생일이라 저장소에 두지 않는다 — 기준 폴더에만 있다.)
    family10.json = {"people": [{"key", "name", "cal"(solar|lunar|null), "month", "day",
                                 "photos": [[얼굴 파일 이름, 설명], ...]}],
                     "order": [사람 순서], "cover": [[key, 사진 번호], ...], "expect": {이름: 날짜}}"""
    with open(os.path.join(ref, 'family10.json'), encoding='utf-8') as f:
        j = json.load(f)
    faces = os.path.join(ref, 'faces10')
    by = {}
    for q in j['people']:
        photos = [C.Photo(os.path.join(faces, fn + '.png'), cap or '') for fn, cap in q['photos']]
        by[q['key']] = C.Person(q['name'], q['cal'], q['month'], q['day'], photos)
    cover = [(by[k], by[k].photos[i]) for k, i in j['cover']]
    spec = C.Spec(order='REGRESSION-family10', start=(2027, 1), people=[by[k] for k in j['order']],
                  allow_no_birthday=True, cover_items=cover)
    return spec, j['expect']


def page_diff(a_pdf, b_pdf, dpi=60):
    import pymupdf
    A, B = pymupdf.open(a_pdf), pymupdf.open(b_pdf)
    assert A.page_count == B.page_count == 13, (A.page_count, B.page_count)
    out = []
    for i in range(13):
        pa = A[i].get_pixmap(dpi=dpi)
        pb = B[i].get_pixmap(dpi=dpi)
        ia = np.frombuffer(pa.samples, np.uint8).reshape(pa.h, pa.w, pa.n)[..., :3].astype(int)
        ib = np.frombuffer(pb.samples, np.uint8).reshape(pb.h, pb.w, pb.n)[..., :3].astype(int)
        out.append(float((np.abs(ia - ib).max(axis=2) > 40).mean() * 100))
    return out


def test_regression(ref):
    ref_pdf = os.path.join(ref, 'ref_cal.pdf')
    if not (os.path.exists(os.path.join(ref, 'family10.json')) and os.path.exists(ref_pdf)):
        print('회귀: 기준 자료 없음 → 건너뜀')
        return
    spec, expect = family10_spec(ref)
    rep, pdf = C.build(spec, os.path.join(TMP, 'family10'), render_pngs=False)
    assert not rep['issues'], rep['issues']
    got = {b['name']: b['date'] for b in rep['birthdays']}
    assert got == expect, got
    d = page_diff(pdf, ref_pdf)
    print('회귀: 피클 확정본 대비 페이지별 차이(%)', [round(x, 2) for x in d])
    assert max(d) < 1.0, d


# ---------------------------------------------------------------- 2) 합성 주문
NAMES = ['김하늘', '이서준', '박지우', '최도윤', '정하은', '강시우', '조서연', '윤예준', '장하린', '임주원',
         '한지호', '오수아', '서건우', '신유나', '권민재', '황채원', '안우진', '송지아', '류태윤', '전다은',
         '홍길동', '고은서', '문현우', '양소율', '손이안', '배아린', '백도현', '허나윤', '남궁민수', '선우하람']


def synth_photo(path, i, w=1200, h=1600):
    im = Image.new('RGB', (w, h), tuple(int(c) for c in np.random.RandomState(i).randint(120, 230, 3)))
    d = ImageDraw.Draw(im)
    d.ellipse([w * .25, h * .2, w * .75, h * .6], fill=(240, 205, 175))
    d.text((w * .45, h * .38), str(i), fill=(60, 40, 30))
    im.save(path, quality=90)


def make_order(folder, start, people, **kw):
    if os.path.exists(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)
    pj = []
    for i, (name, cal, m, d, nphoto) in enumerate(people, 1):
        photos = []
        for k in range(1, nphoto + 1):
            fn = f'{i:02d}_{name}_{k}.jpg'
            synth_photo(os.path.join(folder, fn), i * 10 + k)
            photos.append({'file': fn, 'zoom': 1.2, 'x': 0, 'y': 0.05})
        pj.append({'name': name, 'birth': {'cal': cal, 'month': m, 'day': d}, 'photos': photos})
    j = {'order': os.path.basename(folder), 'start': start, 'consent': True, 'people': pj}
    j.update(kw)
    with open(os.path.join(folder, '달력주문.json'), 'w', encoding='utf-8') as f:
        json.dump(j, f, ensure_ascii=False, indent=1)


def run(folder, **kw):
    no = os.path.basename(folder)
    out = os.path.join(TMP, no)
    spec = C.load_order(folder, os.path.join(out, 'faces'))
    for k, v in kw.items():
        setattr(spec, k, v)
    return C.build(spec, out)[0]


def test_synthetic(pngs=True):
    base = os.path.join(TMP, 'orders')
    # A. 유치원 30명: 3월 시작(2027-03~2028-02), 같은 날 2·3·4명, 6줄 달 포함, 음력 30일, 2/29
    ppl = []
    days = [(3, 2), (3, 2), (3, 9), (3, 9), (3, 9), (5, 20), (5, 20), (5, 20), (5, 20),
            (10, 30), (10, 30), (10, 30), (10, 30), (1, 3), (1, 3), (2, 29)]     # 2027-10 은 6줄 달
    for i, (m, d) in enumerate(days):
        ppl.append((NAMES[i], 'solar', m, d, 1))
    ppl.append((NAMES[16], 'lunar', 6, 30, 1))        # 2027 음 6월은 작은달 → 29일로 표시 + 경고
    ppl.append((NAMES[17], 'lunar', 12, 30, 1))
    ppl.append((NAMES[18], 'lunar', 1, 1, 1))         # 설날 = 공휴일 칸과 겹침
    for i in range(19, 30):
        ppl.append((NAMES[i], 'solar', (i % 12) + 1, (i * 7) % 28 + 1, 1))
    make_order(os.path.join(base, 'TEST-30명'), '2027-03', ppl, group='햇살반', line='함께 자라는 우리, 고마운 하루하루')
    rep = run(os.path.join(base, 'TEST-30명'))
    print('A 30명:', rep['cover_layout'], '\n  문제:', rep['issues'] or '없음')
    for w in rep['warnings']:
        print('  경고:', w)
    assert not rep['issues'], rep['issues']
    assert any('30일이 없어 29일' in w for w in rep['warnings']), rep['warnings']
    assert len(rep['months']) == 12 and rep['months'][0] == '2027-03' and rep['months'][-1] == '2028-02'

    # B. 가족 6명 + 사진 여러 장(표지 12장), 1월 시작
    ppl = [('한봄', 'lunar', 3, 8, 3), ('윤여름', 'solar', 3, 15, 2), ('한가을', 'solar', 4, 29, 2),
           ('서겨울', 'solar', 12, 10, 1), ('한새벽', 'solar', 12, 18, 1), ('한노을', 'solar', 10, 1, 3)]
    make_order(os.path.join(base, 'TEST-가족6'), '2027-01', ppl)
    rep = run(os.path.join(base, 'TEST-가족6'))
    print('B 가족 6명:', rep['cover_layout'], '문제:', rep['issues'] or '없음')
    assert not rep['issues'], rep['issues']

    # C. 예외: 동의 없음 / 31장 / 같은 날 5명 / 생일 없음
    for label, start, p, kw, expect in [
        ('동의없음', '2027-01', [('가', 'solar', 1, 1, 1)], {'consent': False}, '동의'),
        ('사진31', '2027-01', [(NAMES[i], 'solar', 1, i + 1, 1) for i in range(29)] + [('마지막', 'solar', 2, 1, 2)], {}, '최대 30장'),
        ('같은날5', '2027-01', [(NAMES[i], 'solar', 6, 6, 1) for i in range(5)], {}, '한 칸 최대'),
    ]:
        f = os.path.join(base, f'TEST-{label}')
        make_order(f, start, p, **kw)
        try:
            run(f)
        except C.CalendarError as e:
            assert expect in str(e), (label, e)
            print(f'C {label}: 멈춤 확인 — {e}')
        else:
            raise AssertionError(f'{label}: 멈춰야 하는데 통과')


def test_lunar_rules():
    # 2027년 음력 달 크기 표에서 작은달(29일) 하나를 골라 30일 → 29일 처리 확인
    from korean_lunar_calendar import KoreanLunarCalendar
    small = [m for m in range(1, 13) if not KoreanLunarCalendar().setLunarDate(2027, m, 30, False)]
    assert small, '2027년에 작은달이 없다?'
    d, used, note = C.lunar_to_solar(2027, small[0], 30)
    assert used == 29 and note, (d, used, note)
    print(f'음력: 2027년 {small[0]}월 30일 → 29일({d}) 처리 확인, 작은달 {small}')
    p = C.Person('윤년', 'solar', 2, 29, [])
    bs = C.birthdays_in_span(p, C.span_months((2027, 1)))
    assert bs[0].date == datetime.date(2027, 2, 28) and bs[0].notes
    bs = C.birthdays_in_span(p, C.span_months((2027, 3)))
    assert bs[0].date == datetime.date(2028, 2, 29) and not bs[0].notes
    print('양력 2/29: 평년 28일, 2028 윤년 29일 확인')
    assert not H.selfcheck(), H.selfcheck()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--ref', default=os.environ.get('DD_CAL_REF', ''))
    a = ap.parse_args()
    test_lunar_rules()
    if a.ref:
        test_regression(a.ref)
    test_synthetic()
    print('달력 점검 통과')
