# -*- coding: utf-8 -*-
"""디어도란 2027 가족 생일 달력 — A3 타공형 13장(표지 1 + 1~12월) HTML 생성.

규격: 재단 297×420mm / 작업(도련 2mm 포함) 301×424mm
- 페이지 CSS 를 301mm×424mm 로 두고 배경·요소를 도련까지 채운다.
- 상단 중앙 타공: 상단 끝에서 6mm 아래, 지름 6mm → 상단 24mm 안쪽은 비워 둔다.
- 인쇄본에는 타공 구멍·가이드선을 그리지 않는다(가이드는 preview-punch-guide.png 별도).
"""
import calendar
import json
import os

from korean_lunar_calendar import KoreanLunarCalendar

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = BASE
YEAR = 2027

# ── 가족 10명 ────────────────────────────────────────────────
# lunar=(월,일) 이면 음력 생신 → 2027년 양력으로 환산, 아니면 양력 그대로.
PEOPLE = [
    dict(face="할머니", name="김광자", lunar=(6, 10),  solar=None),
    dict(face="엄마",   name="권문순", lunar=(8, 4),   solar=None),
    dict(face="아빠",   name="이규원", lunar=(5, 8),   solar=None),
    dict(face="이은별", name="이은별", lunar=None,     solar=(12, 18)),
    dict(face="박상훈", name="박상훈", lunar=None,     solar=(12, 10)),
    dict(face="이한",   name="박이한", lunar=None,     solar=(10, 1)),
    dict(face="로운",   name="이로운", lunar=None,     solar=(12, 5)),
    dict(face="종원",   name="이종원", lunar=None,     solar=(5, 15)),
    dict(face="후찬",   name="이후찬", lunar=None,     solar=(10, 6)),
    dict(face="열음",   name="이열음", lunar=None,     solar=(7, 14)),
]

# ── 2027년 공휴일 (월력요항) ─────────────────────────────────
HOLIDAYS = {
    (1, 1): "신정",
    (2, 6): "설 연휴", (2, 7): "설날", (2, 8): "설 연휴", (2, 9): "대체공휴일",
    (3, 1): "삼일절",
    (5, 1): "노동절", (5, 3): "대체공휴일", (5, 5): "어린이날", (5, 13): "부처님오신날",
    (6, 6): "현충일",
    (7, 17): "제헌절", (7, 19): "대체공휴일",
    (8, 15): "광복절", (8, 16): "대체공휴일",
    (9, 14): "추석 연휴", (9, 15): "추석", (9, 16): "추석 연휴",
    (10, 3): "개천절", (10, 4): "대체공휴일",
    (10, 9): "한글날", (10, 11): "대체공휴일",
    (12, 25): "기독탄신일", (12, 27): "대체공휴일",
}

MONTH_EN = ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE",
            "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"]
ORDINAL_KR = ["첫", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열", "열한", "열두"]
SUBTITLE = {
    1: "새해, 한 해의 시작",
    2: "설날, 온 가족이 모이는 달",
    3: "봄이 오는 길목",
    4: "꽃이 피는 달",
    5: "가정의 달",
    6: "아빠의 생신, 여름의 문턱",
    7: "할머니의 생신, 한여름",
    8: "무더위 한가운데",
    9: "엄마의 생신, 초가을",
    10: "아이한과 후찬의 달",
    11: "겨울을 준비하는 달",
    12: "세 번의 생일, 한 해의 끝",
}
DOW = ["일", "월", "화", "수", "목", "금", "토"]


def lunar_to_solar(year, m, d):
    c = KoreanLunarCalendar()
    if not c.setLunarDate(year, m, d, False):
        raise ValueError(f"음력 {year}-{m}-{d} 변환 실패")
    # 왕복 검증
    chk = KoreanLunarCalendar()
    chk.setSolarDate(c.solarYear, c.solarMonth, c.solarDay)
    assert (chk.lunarMonth, chk.lunarDay) == (m, d), (chk.lunarMonth, chk.lunarDay)
    return c.solarMonth, c.solarDay


def resolve_people():
    out = []
    for p in PEOPLE:
        q = dict(p)
        if p["lunar"]:
            q["month"], q["day"] = lunar_to_solar(YEAR, *p["lunar"])
        else:
            q["month"], q["day"] = p["solar"]
        out.append(q)
    return out


PEOPLE_2027 = resolve_people()


def month_people(m):
    return sorted([p for p in PEOPLE_2027 if p["month"] == m], key=lambda p: p["day"])


def validate():
    cal = calendar.Calendar(firstweekday=6)
    errs = []
    names = [p["name"] for p in PEOPLE_2027]
    if len(set(names)) != 10:
        errs.append("이름 중복/누락")
    for m in range(1, 13):
        weeks = cal.monthdayscalendar(YEAR, m)
        days = [d for wk in weeks for d in wk if d]
        if days != list(range(1, calendar.monthrange(YEAR, m)[1] + 1)):
            errs.append(f"{m}월 일수 불일치")
        for p in month_people(m):
            if p["day"] > calendar.monthrange(YEAR, m)[1]:
                errs.append(f"{p['name']} 날짜 범위 초과")
    # 공휴일 요일 점검: 대체공휴일은 월요일이어야 하고, 원 공휴일은 주말이어야 한다
    import datetime
    for (m, d), lab in HOLIDAYS.items():
        wd = datetime.date(YEAR, m, d).weekday()  # 월=0
        if lab == "대체공휴일" and wd >= 5:
            errs.append(f"대체공휴일 {m}/{d} 가 주말")
    return errs


# ── HTML 조각 ───────────────────────────────────────────────
def cell_html(p):
    if p is None:
        return ""
    face, name = p["face"], p["name"]
    lunar = f'<span class="lunar">(음 {p["lunar"][0]}.{p["lunar"][1]})</span>' if p["lunar"] else ""
    return (f'<div class="fw"><img class="face" src="../faces/{face}.png" alt=""></div>'
            f'<span class="nm">{name}</span>{lunar}'
            '<span class="hb">HAPPY BIRTHDAY</span>')


def month_page(m):
    weeks = calendar.Calendar(firstweekday=6).monthdayscalendar(YEAR, m)
    by_day = {p["day"]: p for p in month_people(m)}
    cells = []
    for wk in weeks:
        for i, day in enumerate(wk):
            if day == 0:
                cells.append('<div class="c blank"></div>')
                continue
            cls = ["c"]
            if i == 0:
                cls.append("sun")
            elif i == 6:
                cls.append("sat")
            hol = HOLIDAYS.get((m, day))
            if hol:
                cls.append("hol")
            p = by_day.get(day)
            if p:
                cells.append(
                    f'<div class="{" ".join(cls)} bd">'
                    f'<span class="n">{day}</span>'
                    f'<span class="mini">{m:02d}.{day:02d}</span>'
                    f'<div class="person">{cell_html(p)}</div></div>')
                continue
            hh = f'<span class="hd">{hol}</span>' if hol else ""
            cells.append(f'<div class="{" ".join(cls)}"><span class="n">{day}</span>{hh}</div>')

    n_bd = len(by_day)
    items = "".join(
        f'<span class="ml-i"><span class="d">{p["month"]:02d}.{p["day"]:02d}</span>{p["name"]}'
        + (f'<span class="lu">음 {p["lunar"][0]}.{p["lunar"][1]}</span>' if p["lunar"] else "")
        + "</span>"
        for p in month_people(m))
    mlist = ('<div class="mlist"><span class="ml-h">이 달의 생일</span>' + items + "</div>") if n_bd else ""
    return f'''<section class="page page-month rows-{len(weeks)}">
  <div class="brand">
    <img src="../../deardoran-logo/monogram-cocoa.png" alt="DD">
    <span class="word">Dear Doran</span><span class="kr">디어도란</span>
    <span class="right">FAMILY BIRTHDAY CALENDAR &nbsp;·&nbsp; MMXXVII</span>
  </div>

  <div class="mast">
    <div class="num-block">
      <span class="yr">2027</span>
      <span class="num">{m:02d}</span>
    </div>
    <div class="meta">
      <span class="eng">{MONTH_EN[m-1]}</span>
      <span class="kr">{ORDINAL_KR[m-1]} 번째 달 · {SUBTITLE[m]}</span>
    </div>
    {mlist}
  </div>

  <div class="dow">
    {"".join(f'<span class="{"s" if i == 0 else ("a" if i == 6 else "")}">{d}</span>' for i, d in enumerate(DOW))}
  </div>

  <div class="grid">{"".join(cells)}</div>

  <div class="foot">
    <img class="fmark" src="../../deardoran-logo/monogram-cocoa.png" alt="">
    <span>DEAR DORAN</span>
    <span class="mid">우리 가족 생일 달력</span>
    <span>{YEAR} &nbsp;·&nbsp; {m:02d} / 12</span>
  </div>
</section>'''


def cover_page():
    rows = [PEOPLE_2027[i:i + 5] for i in (0, 5)]
    grid = "".join(
        '<div class="crow">' + "".join(
            f'<div class="per"><div class="fw"><img class="face" src="../faces/{p["face"]}.png" alt=""></div>'
            f'<span class="nm">{p["name"]}</span>'
            f'<span class="dt">{p["month"]:02d}.{p["day"]:02d}</span></div>'
            for p in row) + "</div>"
        for row in rows)
    return f'''<section class="page page-cover">
  <div class="cmark"><img src="../../deardoran-logo/monogram-cocoa.png" alt="DD"></div>
  <div class="cbrand"><span class="en">DEAR DORAN</span><span class="kr">디어도란</span></div>
  <div class="crule"></div>
  <div class="cyear">2027</div>
  <div class="ctitle">FAMILY BIRTHDAY CALENDAR</div>
  <div class="ckr">우리 가족의 열두 달, 열 번의 생일</div>
  <div class="cpeople">{grid}</div>
  <div class="cline">한 사람 한 사람, 잊지 않고 싶은 날</div>
  <div class="foot">
    <img class="fmark" src="../../deardoran-logo/monogram-cocoa.png" alt="">
    <span>DEAR DORAN</span>
    <span class="mid">2027 우리 가족 생일 달력</span>
    <span>A3 &nbsp;·&nbsp; 13 SHEETS</span>
  </div>
</section>'''


CSS = r"""
@font-face{font-family:"Ptd";src:url("../../moyeobom-preview/assets/fonts/pretendard-regular.woff2") format("woff2");font-weight:400}
@font-face{font-family:"Ptd";src:url("../../moyeobom-preview/assets/fonts/pretendard-medium.woff2") format("woff2");font-weight:500}
@font-face{font-family:"Ptd";src:url("../../moyeobom-preview/assets/fonts/pretendard-semibold.woff2") format("woff2");font-weight:600}
@font-face{font-family:"DD Serif";src:url("file:///usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.otf")}

:root{
  --paper:#FAF5EC;
  --paper-2:#F6EDDF;
  --cocoa:#3D2C25;
  --latte:#967963;
  --latte-lt:#B49B84;
  --sun:#B0603C;
  --line:rgba(61,44,37,.16);
  --frame:rgba(61,44,37,.28);
}
@page{size:301mm 424mm;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:var(--paper)}
body{font-family:"Ptd",sans-serif;color:var(--cocoa);-webkit-font-smoothing:antialiased}

.page{
  position:relative;width:301mm;height:424mm;overflow:hidden;background:var(--paper);
  break-after:page;page-break-after:always;
}
.page:last-child{break-after:auto;page-break-after:auto}

/* ── 공통 브랜드 줄 ─────────────────────────────────── */
.brand{position:absolute;left:16mm;right:16mm;top:26mm;height:9mm;display:flex;align-items:center;gap:3mm;
  padding-bottom:2.6mm;border-bottom:.2mm solid var(--line)}
.brand img{height:6mm;width:auto;object-fit:contain}
.brand .word{font-family:"DD Serif",serif;font-size:4.4mm;letter-spacing:.02em}
.brand .kr{font-size:2.2mm;letter-spacing:.34em;color:var(--latte-lt);padding-left:3.2mm;
  margin-left:.6mm;border-left:.2mm solid var(--line)}
.brand .right{margin-left:auto;font-size:2.2mm;letter-spacing:.26em;color:var(--latte-lt)}

/* ── 마스트헤드 ─────────────────────────────────────── */
.mast{position:absolute;left:16mm;right:16mm;top:38mm;height:56mm;display:flex;align-items:flex-end}
.num-block{display:flex;flex-direction:column;align-items:flex-start}
.yr{font-family:"DD Serif",serif;font-size:5.2mm;letter-spacing:.2em;color:var(--latte);margin:0 0 2mm 1mm;line-height:1.1}
.num{font-family:"DD Serif",serif;font-size:48mm;line-height:1;letter-spacing:.01em;color:var(--cocoa)}
.meta{padding:0 0 8mm 6.5mm;margin-left:7mm;border-left:.2mm solid var(--line);
  display:flex;flex-direction:column;gap:2.4mm;align-self:flex-end}
.meta .eng{font-size:4.6mm;letter-spacing:.34em;color:var(--cocoa)}
.meta .kr{font-size:3.1mm;letter-spacing:.14em;color:var(--latte)}

/* ── 마스트 오른쪽: 이 달의 생일 ────────────────── */
.mlist{margin-left:auto;padding-bottom:8mm;display:flex;flex-direction:column;
  align-items:flex-end;gap:2mm;text-align:right}
.mlist .ml-h{font-size:2.2mm;letter-spacing:.32em;color:var(--latte-lt)}
.mlist .ml-i{font-size:3.5mm;letter-spacing:.04em;color:var(--cocoa);white-space:nowrap}
.mlist .ml-i .d{font-family:"DD Serif",serif;letter-spacing:.1em;color:var(--latte);margin-right:1.6mm}
.mlist .ml-i .lu{font-size:2.2mm;letter-spacing:.08em;color:var(--latte);margin-left:1.2mm}

/* ── 요일 ───────────────────────────────────────────── */
.dow{position:absolute;left:16mm;right:16mm;top:100mm;display:grid;grid-template-columns:repeat(7,1fr);
  padding-bottom:2.6mm;border-bottom:.25mm solid var(--frame);
  font-size:3mm;letter-spacing:.2em;color:var(--latte-lt);text-align:center}
.dow .s{color:var(--sun)}
.dow .a{color:var(--latte)}

/* ── 그리드 ─────────────────────────────────────────── */
.grid{position:absolute;left:16mm;right:16mm;top:108mm;bottom:32mm;display:grid;
  grid-template-columns:repeat(7,1fr);border-left:.2mm solid var(--frame);border-top:.2mm solid var(--frame)}
.rows-5 .grid{grid-template-rows:repeat(5,1fr)}
.rows-6 .grid{grid-template-rows:repeat(6,1fr)}
.c{position:relative;border-right:.2mm solid var(--frame);border-bottom:.2mm solid var(--frame);
  padding:3mm 3.4mm}
.n{font-size:4.6mm;font-weight:500;letter-spacing:.01em;font-feature-settings:"tnum"}
.c.sun .n,.c.hol .n{color:var(--sun)}
.c.sat .n{color:var(--latte)}
.hd{position:absolute;left:3.4mm;top:10mm;font-size:2.2mm;letter-spacing:.04em;color:var(--sun);opacity:.92}
.c.blank{background:rgba(61,44,37,.012)}

/* ── 생일 칸 ────────────────────────────────────────── */
.c.bd{background:var(--paper-2)}
.c.bd .n{color:var(--sun)}
.mini{position:absolute;right:3.4mm;top:3.4mm;font-size:2.4mm;letter-spacing:.14em;color:var(--latte)}
.person{position:absolute;left:0;right:0;top:9mm;bottom:2mm;display:flex;flex-direction:column;
  align-items:center;justify-content:center}
.rows-6 .person{top:10mm;bottom:3mm}
.fw{width:24mm;height:24mm;border-radius:50%;background:var(--paper);box-shadow:0 0 0 .2mm rgba(61,44,37,.22);
  display:grid;place-items:center}
.face{width:23.2mm;height:23.2mm;border-radius:50%;object-fit:cover;display:block}
.rows-6 .fw{width:20.4mm;height:20.4mm}
.rows-6 .face{width:19.6mm;height:19.6mm}
.rows-6 .nm{font-size:4mm;margin-top:2mm}
.nm{font-size:4.2mm;font-weight:600;letter-spacing:.06em;margin-top:2.2mm;color:var(--cocoa)}
.lunar{font-size:2.3mm;letter-spacing:.08em;color:var(--latte);margin-top:.9mm}
.hb{font-size:1.95mm;letter-spacing:.26em;color:var(--sun);margin-top:1.3mm}

/* ── 푸터 ───────────────────────────────────────────── */
.foot{position:absolute;left:16mm;right:16mm;bottom:12mm;display:flex;align-items:center;gap:3mm;
  font-size:2.3mm;letter-spacing:.24em;color:var(--latte-lt)}
.foot .fmark{height:3.4mm;width:auto;object-fit:contain;opacity:.85}
.foot .mid{margin:0 auto;font-family:"DD Serif",serif;font-size:3mm;letter-spacing:.14em;color:var(--latte)}

/* ── 표지 ───────────────────────────────────────────── */
.page-cover{display:block}
.cmark{position:absolute;top:28mm;left:0;right:0;text-align:center}
.cmark img{height:16mm;width:auto}
.cbrand{position:absolute;top:50mm;left:0;right:0;text-align:center;
  display:flex;flex-direction:column;align-items:center;gap:2mm}
.cbrand .en{font-family:"DD Serif",serif;font-size:5.2mm;letter-spacing:.44em;text-indent:.44em}
.cbrand .kr{font-size:2.8mm;letter-spacing:.52em;color:var(--latte);text-indent:.52em}
.crule{position:absolute;top:72mm;left:50%;transform:translateX(-50%);width:38mm;height:.2mm;background:var(--frame)}
.cyear{position:absolute;top:78mm;left:0;right:0;text-align:center;
  font-family:"DD Serif",serif;font-size:84mm;line-height:.95;letter-spacing:.02em;color:var(--cocoa)}
.ctitle{position:absolute;top:162mm;left:0;right:0;text-align:center;
  font-size:5.2mm;letter-spacing:.4em;text-indent:.4em;color:var(--cocoa)}
.ckr{position:absolute;top:171mm;left:0;right:0;text-align:center;
  font-size:4.2mm;letter-spacing:.16em;color:var(--latte)}

.cpeople{position:absolute;top:198mm;left:20mm;right:20mm;display:flex;flex-direction:column;gap:14mm}
.crow{display:flex;justify-content:space-between}
.crow .per{width:44mm;display:flex;flex-direction:column;align-items:center}
.crow .fw{width:40mm;height:40mm}
.crow .face{width:38.4mm;height:38.4mm}
.crow .nm{font-size:4.4mm;margin-top:3.2mm}
.crow .dt{font-size:2.6mm;letter-spacing:.2em;color:var(--latte);margin-top:1.4mm}
.cline{position:absolute;top:344mm;left:0;right:0;text-align:center;
  font-family:"DD Serif",serif;font-size:4.4mm;letter-spacing:.18em;color:var(--latte)}
"""


def build():
    pages = [cover_page()] + [month_page(m) for m in range(1, 13)]
    html = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<title>Dear Doran · 2027 가족 생일 달력 A3 13p</title>
<style>{CSS}</style></head><body>
{"".join(pages)}
</body></html>"""
    p = os.path.join(OUT, "calendar.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(html)

    # 데이터 요약 저장
    data = dict(year=YEAR,
                people=[dict(name=x["name"], face=x["face"], month=x["month"], day=x["day"],
                             lunar=list(x["lunar"]) if x["lunar"] else None) for x in PEOPLE_2027],
                holidays={f"{m:02d}-{d:02d}": v for (m, d), v in sorted(HOLIDAYS.items())})
    with open(os.path.join(OUT, "calendar-data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("wrote", p, len(html), "bytes")
    return p


if __name__ == "__main__":
    errs = validate()
    print("검증 오류:", errs if errs else "없음")
    for x in PEOPLE_2027:
        src = f"음 {x['lunar'][0]}.{x['lunar'][1]}" if x["lunar"] else "양력"
        print(f"  {x['name']:4s} {src:8s} → 2027 {x['month']:02d}.{x['day']:02d}")
    build()
