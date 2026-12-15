# -*- coding: utf-8 -*-
"""편집기 달력 페이지용 음력 표 (editor/assets/lunar-table.js) 만들기.

인쇄 생성기(dd/calendar.py)와 같은 korean_lunar_calendar 로 뽑아, 고객이 확인 화면에서 보는 양력 날짜와
인쇄되는 날짜가 반드시 같게 한다. 평달만 (윤달 생일도 평달로 처리 — CLAUDE.md 확정 규칙).

    python3 tools/make_lunar_table.py            # 2025~2029 음력년
"""
import datetime
import json
import os
import sys

from korean_lunar_calendar import KoreanLunarCalendar

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'editor', 'assets', 'lunar-table.js')


def main(y0=2025, y1=2029):
    tbl = {}
    for ly in range(y0, y1 + 1):
        rows = []
        for lm in range(1, 13):
            c = KoreanLunarCalendar()
            assert c.setLunarDate(ly, lm, 1, False), (ly, lm)
            day1 = datetime.date(c.solarYear, c.solarMonth, c.solarDay)
            big = KoreanLunarCalendar().setLunarDate(ly, lm, 30, False)
            rows.append([day1.isoformat(), 30 if big else 29])
        tbl[ly] = rows
    js = ('/* 음력(평달) → 양력 표 — tools/make_lunar_table.py 가 만든 파일. 손으로 고치지 마세요.\n'
          '   LUNAR_TABLE[음력년][월-1] = [그 달 1일의 양력 날짜, 그 달 일수(29|30)] */\n'
          f'const LUNAR_TABLE = {json.dumps(tbl, separators=(",", ":"))};\n')
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(js)
    print(OUT, len(js), 'bytes')


if __name__ == '__main__':
    main(*map(int, sys.argv[1:3]))
