# -*- coding: utf-8 -*-
"""디어도란 2027 우리 가족 생일 달력 — '10장 사진판' A3 타공형 13장.

사용자 요청(2026-12-14 22:57):
  박창수 1960.03.08(음) · 최순화 1962.06.28(음) · 박여빈 1992.04.29(양)
  박상훈 1989.12.10(양) · 이은별 1989.12.18(양) · 박이한 2025.10.01(양)
  정상준은 생일 미상 → 표지에만. 박이한은 표지에 4장, 10/1 칸에는 꼬물이 1장만.

양식은 최신 확정본(2026-12-14) 그대로: 영어 월 이름 밑 소제목 없음 · 헤더 우측 MMXXVII 없음,
재단 297×420mm / 작업 301×424mm(도련 2mm) / 상단 24mm 비움(타공 Ø6mm, 상단 6mm).
"""
import calendar
import datetime
import json
import os
import re
import sys

from korean_lunar_calendar import KoreanLunarCalendar

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import build_calendar as bc  # noqa: E402

YEAR = 2027
FACE_DIR = '../faces10'          # build_calendar.month_page 기본값('../faces')을 치환
HTML_OUT = os.path.join(BASE, 'calendar-family10.html')

# ── 월별 생일 (사진 6장) ─────────────────────────────────────
# face 값 = faces10/{번호}_{이름}.png
BIRTHDAYS = [
    dict(name='박창수', face='02_박창수', lunar=(3, 8),  solar=None),
    dict(name='박여빈', face='03_박여빈', lunar=None,    solar=(4, 29)),
    # 2026-12-14 22:5x 사용자 정정: 음 6.28 → 양력 1962.03.15 (2027-03-15)
    dict(name='최순화', face='04_최순화', lunar=None,    solar=(3, 15)),
    dict(name='박이한', face='09_박이한·꼬물이', lunar=None, solar=(10, 1)),
    dict(name='박상훈', face='05_박상훈', lunar=None,    solar=(12, 10)),
    dict(name='이은별', face='06_이은별', lunar=None,    solar=(12, 18)),
]

# 기대값 (사용자 제시 · korean_lunar_calendar 로 재검증)
EXPECT = {'박창수': (4, 14), '박여빈': (4, 29), '최순화': (3, 15),
          '박이한': (10, 1), '박상훈': (12, 10), '이은별': (12, 18)}

# ── 표지 사진 10장 (순서 = 표지 왼→오, 위→아래) ──────────
# 2026-12-14 23:1x 사용자 재지정 순서: 1줄 박창수·최순화·박상훈·이은별·박이한(웃는 얼굴) /
#                              2줄 정상준·박여빈·박이한(머그컵·꼬물이·한복 돌사진)
# dt 는 BIRTHDAYS 환산값에서 자동 생성한다(손으로 적어 오기나는 일 방지).
COVER = [
    dict(name='박창수', face='02_박창수',            caption=None),
    dict(name='최순화', face='04_최순화',            caption=None),
    dict(name='박상훈', face='05_박상훈',            caption=None),
    dict(name='이은별', face='06_이은별',            caption=None),
    dict(name='박이한', face='07_박이한·웃는얼굴',    caption='웃는 얼굴'),
    dict(name='정상준', face='01_정상준',            caption=None),
    dict(name='박여빈', face='03_박여빈',            caption=None),
    dict(name='박이한', face='08_박이한·머그컵',      caption='머그컵'),
    dict(name='박이한', face='09_박이한·꼬물이',      caption='꼬물이'),
    dict(name='박이한', face='10_박이한·한복돌사진',  caption='한복 돌사진'),
]

# 소제목·MMXXVII 제거 (최신 확정 양식)
RE_SUBTITLE = re.compile(r'\n\s*<span class="kr">[^<]*번째 달[^<]*</span>')
RE_YEAR_RN = re.compile(r'FAMILY BIRTHDAY CALENDAR(?:\s|&nbsp;|·)*MMXXVII')


def lunar_to_solar(m, d):
    c = KoreanLunarCalendar()
    if not c.setLunarDate(YEAR, m, d, False):
        raise ValueError(f'음력 {YEAR}-{m}-{d} 변환 실패')
    chk = KoreanLunarCalendar()          # 왕복 검증
    chk.setSolarDate(c.solarYear, c.solarMonth, c.solarDay)
    assert (chk.lunarMonth, chk.lunarDay) == (m, d), (chk.lunarMonth, chk.lunarDay)
    return c.solarMonth, c.solarDay


def resolve():
    out = []
    for p in BIRTHDAYS:
        q = dict(p)
        if p['lunar']:
            q['month'], q['day'] = lunar_to_solar(*p['lunar'])
        else:
            q['month'], q['day'] = p['solar']
        out.append(q)
    return out


def validate(people):
    errs = []
    for p in people:
        if (p['month'], p['day']) != EXPECT[p['name']]:
            errs.append(f"{p['name']} {p['month']:02d}.{p['day']:02d} ≠ 기대 {EXPECT[p['name']]}")
        if p['day'] > calendar.monthrange(YEAR, p['month'])[1]:
            errs.append(f"{p['name']} 날짜 범위 초과")
        wd = datetime.date(YEAR, p['month'], p['day']).weekday()
        print(f"  {p['name']:4s} {'음 ' + '.'.join(map(str, p['lunar'])) if p['lunar'] else '양력':8s}"
              f" → 2027 {p['month']:02d}.{p['day']:02d} ({'월화수목금토일'[wd]})")
    if len({p['name'] for p in people}) != 6:
        errs.append('생일 인원 6명 아님')
    # 사진 파일 존재
    faces = [p['face'] for p in people] + [c['face'] for c in COVER]
    for f in faces:
        fp = os.path.join(os.path.dirname(BASE), 'faces10', f + '.png')
        if not os.path.exists(fp):
            errs.append(f'얼굴 PNG 없음: {fp}')
    # 표지: 10장 · 사진 중복 없음 · 생일 아는 사람은 날짜가 붙이
    if len(COVER) != 10:
        errs.append(f'표지 사진 {len(COVER)}장')
    faces_cover = [c['face'] for c in COVER]
    if len(set(faces_cover)) != 10:
        errs.append('표지 사진 중복')
    by_name = {p['name'] for p in people}
    for c in COVER:
        if c['name'] != '정상준' and c['name'] not in by_name:
            errs.append(f"표지 인물 {c['name']} 생일 누락")
    print('표지:', ', '.join(
        f"{c['name']}" + (f"({p['month']:02d}.{p['day']:02d})" if (p := next(
            (q for q in people if q['name'] == c['name']), None)) else '(날짜없음)')
        + (f"·{c['caption']}" if c['caption'] else '')
        for c in COVER))
    return errs


# ── 월 페이지 ───────────────────────────────────────────────
def month_page(m):
    html = bc.month_page(m)
    html, n_sub = RE_SUBTITLE.subn('', html)
    html, n_rn = RE_YEAR_RN.subn('FAMILY BIRTHDAY CALENDAR', html)
    html = html.replace('src="../faces/', f'src="{FACE_DIR}/')
    if n_sub != 1 or n_rn != 1:
        raise RuntimeError(f'{m}월 치환 이상: 소제목={n_sub}, MMXXVII={n_rn}')
    if '../faces/' in html:
        raise RuntimeError(f'{m}월 얼굴 경로 치환 누락')
    return html


COVER_CSS = r"""
/* ── 표지(10장 사진판) ─────────────────────────────── */
.cpeople{top:196mm;left:18mm;right:18mm;gap:13mm}
.crow{justify-content:space-between}
.crow .per{width:47mm}
.crow .fw{width:41mm;height:41mm}
.crow .face{width:39.4mm;height:39.4mm}
.crow .nm{font-size:4.3mm;margin-top:3mm}
.crow .dt{font-size:2.5mm;letter-spacing:.16em;color:var(--latte);margin-top:1.3mm;
  white-space:nowrap}
.crow .dt.cap{font-size:2.3mm;letter-spacing:.06em;color:var(--latte-lt)}
.crow .dt.none{visibility:hidden}
.cline{top:352mm}
.foot .mid{letter-spacing:.14em}
"""


def cover_dt(p, by_name):
    """표지 날짜줄 — 생일 아는 사람은 'MM.DD [· 캐설]', 모르는 사람(정상준)은 빈 줄."""
    if p['name'] not in by_name:
        return '', 'none'
    m, d = by_name[p['name']]
    dt = f'{m:02d}.{d:02d}'
    if p.get('caption'):
        return f'{dt} · {p["caption"]}', 'cap'
    return dt, ''


def cover_page(people):
    by_name = {p['name']: (p['month'], p['day']) for p in people}
    rows = [COVER[0:5], COVER[5:10]]
    grid = ''
    for row in rows:
        cells = ''
        for p in row:
            dt, tone = cover_dt(p, by_name)
            cells += (f'<div class="per"><div class="fw">'
                      f'<img class="face" src="{FACE_DIR}/{p["face"]}.png" alt=""></div>'
                      f'<span class="nm">{p["name"]}</span>'
                      f'<span class="dt {tone}">{dt or "&nbsp;"}</span></div>')
        grid += f'<div class="crow">{cells}</div>'
    return f'''<section class="page page-cover">
  <div class="cmark"><img src="../../deardoran-logo/monogram-cocoa.png" alt="DD"></div>
  <div class="cbrand"><span class="en">DEAR DORAN</span><span class="kr">디어도란</span></div>
  <div class="crule"></div>
  <div class="cyear">2027</div>
  <div class="ctitle">FAMILY BIRTHDAY CALENDAR</div>
  <div class="ckr">우리 가족의 열두 달, 여섯 번의 생일</div>
  <div class="cpeople">{grid}</div>
  <div class="cline">한 사람 한 사람, 잊지 않고 싶은 날</div>
  <div class="foot">
    <img class="fmark" src="../../deardoran-logo/monogram-cocoa.png" alt="">
    <span>DEAR DORAN</span>
    <span class="mid">2027 우리 가족 생일 달력</span>
    <span>A3 &nbsp;·&nbsp; 13 SHEETS</span>
  </div>
</section>'''


def build():
    people = resolve()
    errs = validate(people)
    print('검증:', errs if errs else '없음')
    if errs:
        raise SystemExit('검증 실패')

    bc.PEOPLE_2027 = people
    pages = [cover_page(people)] + [month_page(m) for m in range(1, 13)]
    html = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<title>Dear Doran · 2027 우리 가족 생일 달력 (10장 사진판) A3 13p</title>
<style>{bc.CSS}{COVER_CSS}</style></head><body>
{''.join(pages)}
</body></html>"""
    with open(HTML_OUT, 'w', encoding='utf-8') as f:
        f.write(html)
    print('html', HTML_OUT, len(html), 'bytes')

    data = dict(year=YEAR, version='10photos',
                people=[dict(name=p['name'], month=p['month'], day=p['day'],
                             lunar=list(p['lunar']) if p['lunar'] else None,
                             face=p['face']) for p in people],
                cover=[dict(name=c['name'], face=c['face'], caption=c['caption']) for c in COVER],
                holidays={f'{m:02d}-{d:02d}': v for (m, d), v in sorted(bc.HOLIDAYS.items())})
    with open(os.path.join(BASE, 'calendar-family10.json'), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return HTML_OUT


if __name__ == '__main__':
    build()
