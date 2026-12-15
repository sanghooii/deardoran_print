# -*- coding: utf-8 -*-
"""달력에 빨간 날로 표시할 공휴일.

근거: 「관공서의 공휴일에 관한 규정」 제2조(공휴일), 제3조(대체공휴일).
날짜: 한국천문연구원(KASI) 달력자료 '국경일과 공휴일' 표 (2026-12-15 조회, 자료생성 V1.0a 2026-06-30).
  KASI 페이지 자체에 "공식 발표 자료가 아닙니다 … 공식 발표 자료는 월력요항을 확인" 이라고 적혀 있다.
  → 두 해 모두 '월력요항 대조 필요' 상태로 둔다. 대조를 마치면 CONFIRMED 에 기록한다.

표에 없는 해는 만들지 않는다(KeyError). 손으로 추정해 넣지 말고 KASI 자료를 받아 추가할 것.
"""
import datetime

# 칸에 찍히는 글자. 연휴 첫날·끝날은 '설 연휴'/'추석 연휴'로 적는다 (확정 양식 2027판 표기).
HOLIDAYS = {
    2027: {
        (1, 1): '신정',
        (2, 6): '설 연휴', (2, 7): '설날', (2, 8): '설 연휴', (2, 9): '대체공휴일',
        (3, 1): '삼일절',
        (5, 1): '노동절', (5, 3): '대체공휴일', (5, 5): '어린이날', (5, 13): '부처님오신날',
        (6, 6): '현충일',
        (7, 17): '제헌절', (7, 19): '대체공휴일',
        (8, 15): '광복절', (8, 16): '대체공휴일',
        (9, 14): '추석 연휴', (9, 15): '추석', (9, 16): '추석 연휴',
        (10, 3): '개천절', (10, 4): '대체공휴일',
        (10, 9): '한글날', (10, 11): '대체공휴일',
        (12, 25): '기독탄신일', (12, 27): '대체공휴일',
    },
    2028: {
        (1, 1): '신정',
        (1, 26): '설 연휴', (1, 27): '설날', (1, 28): '설 연휴',
        (3, 1): '삼일절',
        (4, 12): '국회의원선거일',
        (5, 1): '노동절', (5, 2): '부처님오신날', (5, 5): '어린이날',
        (6, 6): '현충일',
        (7, 17): '제헌절',
        (8, 15): '광복절',
        # 추석(음 8.15)이 개천절과 겹침 → 10/5 대체공휴일 (규정 제3조)
        (10, 2): '추석 연휴', (10, 3): '추석·개천절', (10, 4): '추석 연휴', (10, 5): '대체공휴일',
        (10, 9): '한글날',
        (12, 25): '기독탄신일',
    },
}

# 월력요항(우주항공청 공식 발표)과 대조를 마친 해. 대조 전이면 검수 미리보기에 경고를 남긴다.
CONFIRMED = set()

SOURCE = 'KASI 달력자료 V1.0a (2026-06-30 생성, 2026-12-15 조회)'


def for_month(year, month):
    """{일: 이름} — 표에 없는 해면 KeyError."""
    if year not in HOLIDAYS:
        raise KeyError(f'{year}년 공휴일 자료가 없습니다. dd/holidays.py 에 KASI 자료를 먼저 넣으세요.')
    return {d: name for (m, d), name in HOLIDAYS[year].items() if m == month}


def warnings(years):
    return [f'{y}년 공휴일은 {SOURCE} 기준 — 월력요항 공식 발표와 대조 전' for y in sorted(set(years))
            if y not in CONFIRMED]


def selfcheck():
    """대체공휴일은 평일이어야 하고, 연휴 가운데 날은 음력 1.1 / 8.15 이어야 한다."""
    from korean_lunar_calendar import KoreanLunarCalendar
    errs = []
    for y, tbl in HOLIDAYS.items():
        for (m, d), name in tbl.items():
            wd = datetime.date(y, m, d).weekday()
            if name == '대체공휴일' and wd >= 5:
                errs.append(f'{y}-{m}-{d} 대체공휴일이 주말')
        for lm, ld, key in ((1, 1, '설날'), (8, 15, '추석')):
            c = KoreanLunarCalendar()
            c.setLunarDate(y, lm, ld, False)
            got = tbl.get((c.solarMonth, c.solarDay), '')
            if key not in got:
                errs.append(f'{y} {key} 위치 불일치: 음 {lm}.{ld} = {c.solarMonth}/{c.solarDay} ({got!r})')
        c = KoreanLunarCalendar()
        c.setLunarDate(y, 4, 8, False)
        if tbl.get((c.solarMonth, c.solarDay)) != '부처님오신날':
            errs.append(f'{y} 부처님오신날 위치 불일치')
    return errs


if __name__ == '__main__':
    print(selfcheck() or '공휴일 표 자체 점검: 이상 없음')
