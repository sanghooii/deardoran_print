# -*- coding: utf-8 -*-
"""가족 생일 달력 — 주문 1건을 레드프린팅 벽걸이 타공형 A3 13p 인쇄용 PDF로.

    python3 -m dd.calendar orders/DD-261215-0001          # 주문 폴더 (달력주문.json + 사진)
    python3 -m dd.calendar orders/DD-… --cover-year start  # 표지 연도 표기 바꿔 보기

결과 (out/DD-…/):
    DD-…_달력_인쇄용.pdf     301×424mm 13p 벡터 PDF (표지 + 12개월)
    DD-…_검수_13p.png        13p 한눈에 (사람 확인용, 경고 칸은 빨간 테두리)
    DD-…_검수_표지.png       표지 크게
    DD-…_검수.json           생일 환산·공휴일 출처·사진 해상도·경고

달력주문.json (편집기 달력 페이지가 만든다):
{
  "order": "DD-261215-0001",
  "start": "2027-03",                       # 시작월 (12개월)
  "group": "우리 가족",                       # 표지·푸터 이름 (없으면 '우리 가족')
  "subtitle": null,                         # 표지 큰 문구 (없으면 '{group}의 열두 달, N 번의 생일')
  "line": null,                             # 표지 아래 문구 (없으면 '한 사람 한 사람, 잊지 않고 싶은 날')
  "consent": true,                          # 사진 속 분들의 동의 확인 체크
  "people": [
    {"name": "한봄", "birth": {"cal": "lunar", "month": 3, "day": 8},
     "photos": [{"file": "01_한봄_1.jpg", "zoom": 1.0, "x": 0, "y": 0}]}
  ]
}
  - 생일은 필수. 사람은 최대 30명, 표지 사진은 모두 합쳐 최대 30장.
  - 월 칸에는 사람마다 첫 사진(대표 사진) 1장만 쓴다. 표지에는 모든 사진이 이름·날짜와 함께 나온다
    (사진 설명 칸은 두지 않는다 — 2026-12-15 결정. caption 은 회귀 시험용으로만 남김).
  - 편집기(editor/calendar.html)가 order/product/editor/submittedAt, 사진 origW·printW 등도 함께 적는다 (읽지 않음).
  - 사진 맞춤(zoom, x, y)은 편집기와 같은 식: 정사각 틀 S 에 대해 base=max(S/w,S/h), scale=base·zoom,
    사진 중심 = 틀 중심 + (x·S, y·S).
"""
import argparse
import calendar as pycal
import datetime
import html
import json
import os
import re
from dataclasses import dataclass, field

from PIL import Image, ImageOps
from korean_lunar_calendar import KoreanLunarCalendar

from . import holidays as H
from .paths import ROOT, ASSETS, FONTS, OUT

PAGE_W_MM, PAGE_H_MM = 301, 424
LOGO = os.path.join(ASSETS, 'monogram-cocoa.png')
CSS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'calendar.css')

MAX_PEOPLE = 30
MAX_COVER = 30
MAX_SAME_DAY = 4
FACE_PX = 640                 # 원형 얼굴 PNG 한 변 (표지 최대 39.4mm → 약 410dpi)
DPI_WARN, DPI_BAD = 200, 150  # 카드와 같은 기준 (표지 크기로 판정)

MONTH_EN = ['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE',
            'JULY', 'AUGUST', 'SEPTEMBER', 'OCTOBER', 'NOVEMBER', 'DECEMBER']
DOW = ['일', '월', '화', '수', '목', '금', '토']
COUNT_KR = ['', '한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열',
            '열한', '열두', '열세', '열네', '열다섯', '열여섯', '열일곱', '열여덟', '열아홉', '스무',
            '스물한', '스물두', '스물세', '스물네', '스물다섯', '스물여섯', '스물일곱', '스물여덟',
            '스물아홉', '서른']
DEFAULT_GROUP = '우리 가족'
DEFAULT_LINE = '한 사람 한 사람, 잊지 않고 싶은 날'
LIMIT = {'group': 10, 'subtitle': 26, 'line': 26}


class CalendarError(Exception):
    """주문을 그대로 출력할 수 없음 — 사람이 확인해야 한다."""


# ---------------------------------------------------------------- 데이터 모델
@dataclass
class Photo:
    face: str                  # 정사각 얼굴 이미지 경로 (원형은 CSS 가 자른다)
    caption: str = ''
    dpi: float = 0             # 표지 크기 기준 실효 해상도 (0 = 모름)


@dataclass
class Person:
    name: str
    cal: str                   # 'solar' | 'lunar'
    month: int
    day: int
    photos: list               # [Photo] — 0번이 대표 사진
    year: int = 0              # 태어난 해 (쓰지 않음, 기록용)


@dataclass
class Birthday:                # 달력 기간 안의 생일 1회
    person: Person
    date: datetime.date
    label_lunar: tuple = None  # (월, 일) — 칸에 찍는 음력 표기
    notes: list = field(default_factory=list)


@dataclass
class Spec:
    order: str
    start: tuple               # (년, 월)
    people: list
    group: str = DEFAULT_GROUP
    subtitle: str = None
    line: str = None
    cover_year: str = 'auto'   # 'auto' | 'start' | 'range'
    allow_no_birthday: bool = False   # 회귀 시험(피클 확정본의 생일 없는 1명) 전용
    cover_items: list = None   # [(Person, Photo)] 표지 순서를 따로 정할 때. 없으면 사람 순서대로 모든 사진


def span_months(start):
    y, m = start
    out = []
    for _ in range(12):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


# ---------------------------------------------------------------- 생일 환산
def lunar_to_solar(ly, lm, ld):
    """평달 기준. 그 해 그 달에 30일이 없으면 29일. → (date, 실제 쓴 음력일, 메모)"""
    c = KoreanLunarCalendar()
    note = None
    if not c.setLunarDate(ly, lm, ld, False):
        if ld == 30:
            c = KoreanLunarCalendar()
            if not c.setLunarDate(ly, lm, 29, False):
                raise CalendarError(f'음력 {ly}.{lm}.29 변환 실패')
            note = f'음력 {ly}년 {lm}월에 30일이 없어 29일로 표시'
            ld = 29
        else:
            raise CalendarError(f'음력 {ly}.{lm}.{ld} 변환 실패')
    d = datetime.date(c.solarYear, c.solarMonth, c.solarDay)
    chk = KoreanLunarCalendar()          # 왕복 검증
    chk.setSolarDate(d.year, d.month, d.day)
    if (chk.lunarYear, chk.lunarMonth, chk.lunarDay, chk.isIntercalation) != (ly, lm, ld, False):
        raise CalendarError(f'음력 {ly}.{lm}.{ld} 왕복 검증 실패')
    return d, ld, note


def birthdays_in_span(p, months):
    first = datetime.date(*months[0], 1)
    ly, lm = months[-1]
    last = datetime.date(ly, lm, pycal.monthrange(ly, lm)[1])
    out = []
    if p.cal is None:
        return out
    if p.cal == 'solar':
        for y, m in months:
            if m != p.month:
                continue
            notes = []
            day = p.day
            if m == 2 and day == 29 and not pycal.isleap(y):
                day = 28
                notes.append(f'{y}년은 2월 29일이 없어 28일로 표시')
            out.append(Birthday(p, datetime.date(y, m, day), None, notes))
    else:
        for yy in range(first.year - 1, last.year + 1):
            d, used, note = lunar_to_solar(yy, p.month, p.day)
            if first <= d <= last:
                out.append(Birthday(p, d, (p.month, used), [note] if note else []))
    if len(out) == 2:
        for b in out:
            b.notes.append('이 기간에 음력 생일이 두 번 들어 있어 두 번 모두 표시')
    return out


# ---------------------------------------------------------------- 사진 맞춤
def crop_square(src, zoom=1.0, x=0.0, y=0.0, size=FACE_PX):
    """편집기 layoutPhoto 와 같은 식으로 정사각 틀에 맞춘 이미지 + 표지 기준 실효 dpi."""
    im = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
    w, h = im.size
    S = float(size)
    scale = max(S / w, S / h) * max(zoom, 1.0)
    side = S / scale                                  # 틀 한 변에 들어가는 원본 px
    cx = w / 2 - x * S / scale
    cy = h / 2 - y * S / scale
    x0, y0 = round(cx - side / 2), round(cy - side / 2)
    n = max(1, round(side))
    crop = Image.new('RGB', (n, n), (250, 245, 236))   # 틀 밖은 종이색 (편집기에서 확대해 생길 일은 없음)
    crop.paste(im, (-x0, -y0))
    out = crop.resize((size, size), Image.Resampling.LANCZOS)
    dpi = side / (39.4 / 25.4)                        # 표지 얼굴 최대 지름 39.4mm 기준
    return out, dpi


# ---------------------------------------------------------------- 주문 읽기
def _clean(s, key):
    s = re.sub(r'\s+', ' ', (s or '').strip())
    if len(s) > LIMIT[key]:
        raise CalendarError(f'{key} 문구가 {LIMIT[key]}자를 넘음: {s!r}')
    return s or None


def load_order(folder, work):
    path = os.path.join(folder, '달력주문.json')
    if not os.path.exists(path):
        raise CalendarError(f'달력주문.json 없음: {folder}')
    with open(path, encoding='utf-8') as f:
        j = json.load(f)
    if j.get('consent') is not True:
        raise CalendarError('사진 동의 확인(consent)이 체크되지 않음')
    try:
        sy, sm = map(int, j['start'].split('-'))
        datetime.date(sy, sm, 1)
    except Exception:
        raise CalendarError(f"시작월 형식 오류: {j.get('start')!r} (예: 2027-03)")
    people_j = j.get('people') or []
    if not 1 <= len(people_j) <= MAX_PEOPLE:
        raise CalendarError(f'사람 수 {len(people_j)} — 1~{MAX_PEOPLE}명만 가능')
    os.makedirs(work, exist_ok=True)
    people, n_photo = [], 0
    for i, pj in enumerate(people_j, 1):
        name = re.sub(r'\s+', ' ', (pj.get('name') or '').strip())
        if not name:
            raise CalendarError(f'{i}번 사람 이름 없음')
        b = pj.get('birth') or {}
        cal = b.get('cal')
        if cal not in ('solar', 'lunar'):
            raise CalendarError(f'{name}: 생일 양력/음력 구분 없음')
        try:
            bm, bd = int(b['month']), int(b['day'])
        except Exception:
            raise CalendarError(f'{name}: 생일 월·일 없음')
        mx = 30 if cal == 'lunar' else pycal.monthrange(2028, bm)[1] if 1 <= bm <= 12 else 0
        if not (1 <= bm <= 12 and 1 <= bd <= mx):
            raise CalendarError(f'{name}: 생일 날짜 범위 오류 ({cal} {bm}.{bd})')
        photos = []
        for k, ph in enumerate(pj.get('photos') or [], 1):
            src = os.path.join(folder, os.path.basename(ph.get('file', '')))
            if not os.path.isfile(src):
                raise CalendarError(f"{name}: 사진 파일 없음 {ph.get('file')!r}")
            im, dpi = crop_square(src, float(ph.get('zoom', 1)), float(ph.get('x', 0)),
                                  float(ph.get('y', 0)))
            fp = os.path.join(work, f'{i:02d}_{k}.png')
            im.save(fp)
            photos.append(Photo(fp, '', dpi))
        if not photos:
            raise CalendarError(f'{name}: 사진 없음')
        n_photo += len(photos)
        people.append(Person(name, cal, bm, bd, photos, int(b.get('year') or 0)))
    if n_photo > MAX_COVER:
        raise CalendarError(f'사진이 모두 {n_photo}장 — 표지는 최대 {MAX_COVER}장')
    return Spec(order=j.get('order') or os.path.basename(os.path.normpath(folder)),
                start=(sy, sm), people=people,
                group=_clean(j.get('group'), 'group') or DEFAULT_GROUP,
                subtitle=_clean(j.get('subtitle'), 'subtitle'),
                line=_clean(j.get('line'), 'line'))


# ---------------------------------------------------------------- HTML
def esc(s):
    return html.escape(s, quote=True)


def url(p):
    return 'file://' + os.path.abspath(p)


def lunar_tag(b, cls='lunar', paren=True):
    if not b.label_lunar:
        return ''
    t = f'음 {b.label_lunar[0]}.{b.label_lunar[1]}'
    return f'<span class="{cls}">{"(" + t + ")" if paren else t}</span>'


def face_html(b):
    return f'<div class="fw"><img class="face" src="{url(b.person.photos[0].face)}" alt=""></div>'


def cell_people(bs):
    if len(bs) == 1:
        b = bs[0]
        return (f'<div class="person">{face_html(b)}<span class="nm">{esc(b.person.name)}</span>'
                f'{lunar_tag(b)}<span class="hb">HAPPY BIRTHDAY</span></div>')
    pps = ''.join(f'<div class="pp">{face_html(b)}<span class="nm">{esc(b.person.name)}</span>'
                  f'{lunar_tag(b, paren=False)}</div>' for b in bs)
    return (f'<div class="person multi n{len(bs)}"><div class="pps">{pps}</div>'
            f'<span class="hb">HAPPY BIRTHDAY</span></div>')


def month_page(spec, y, m, bdays, idx):
    weeks = pycal.Calendar(firstweekday=6).monthdayscalendar(y, m)
    hol = H.for_month(y, m)
    mine = sorted([b for b in bdays if (b.date.year, b.date.month) == (y, m)],
                  key=lambda b: (b.date.day, b.person.name))
    by_day = {}
    for b in mine:
        by_day.setdefault(b.date.day, []).append(b)
    cells = []
    for wk in weeks:
        for i, day in enumerate(wk):
            if day == 0:
                cells.append('<div class="c blank"></div>')
                continue
            cls = ['c']
            if i == 0:
                cls.append('sun')
            elif i == 6:
                cls.append('sat')
            h = hol.get(day)
            if h:
                cls.append('hol')
            bs = by_day.get(day)
            if bs:
                cells.append(f'<div class="{" ".join(cls)} bd">'
                             f'<span class="n">{day}</span>'
                             f'<span class="mini">{m:02d}.{day:02d}</span>'
                             f'{cell_people(bs)}</div>')
                continue
            hh = f'<span class="hd">{h}</span>' if h else ''
            cells.append(f'<div class="{" ".join(cls)}"><span class="n">{day}</span>{hh}</div>')

    mlist = ''
    if mine:
        n = len(mine)
        cols = 1 if n <= 6 else 2 if n <= 12 else 3 if n <= 18 else 4
        items = ''.join(
            f'<span class="ml-i"><span class="d">{b.date.month:02d}.{b.date.day:02d}</span>'
            f'{esc(b.person.name)}{lunar_tag(b, "lu", paren=False)}</span>' for b in mine)
        if cols == 1:
            mlist = f'<div class="mlist"><span class="ml-h">이 달의 생일</span>{items}</div>'
        else:
            rows = -(-n // cols)
            mlist = (f'<div class="mlist cols-{cols}"><span class="ml-h">이 달의 생일</span>'
                     f'<div class="ml-g" style="grid-template-rows:repeat({rows},auto)">{items}</div></div>')
    dow = ''.join(f'<span class="{"s" if i == 0 else ("a" if i == 6 else "")}">{d}</span>'
                  for i, d in enumerate(DOW))
    return f'''<section class="page page-month rows-{len(weeks)}" data-ym="{y}-{m:02d}">
  <div class="brand">
    <img src="{url(LOGO)}" alt="DD">
    <span class="word">Dear Doran</span><span class="kr">디어도란</span>
    <span class="right">FAMILY BIRTHDAY CALENDAR</span>
  </div>

  <div class="mast">
    <div class="num-block">
      <span class="yr">{y}</span>
      <span class="num">{m:02d}</span>
    </div>
    <div class="meta">
      <span class="eng">{MONTH_EN[m - 1]}</span>
    </div>
    {mlist}
  </div>

  <div class="dow">
    {dow}
  </div>

  <div class="grid">{"".join(cells)}</div>

  <div class="foot">
    <img class="fmark" src="{url(LOGO)}" alt="">
    <span>DEAR DORAN</span>
    <span class="mid">{esc(spec.group)} 생일 달력</span>
    <span>{y} &nbsp;·&nbsp; {m:02d} / 12</span>
  </div>
</section>'''


# 표지 사진 영역: 폭 265mm(좌우 18mm), 196mm 부터 아래 문구(352mm) 위까지
COVER_W, COVER_TOP, COVER_BOTTOM = 265.0, 196.0, 346.0
FW_MAX, PER_MAX = 41.0, 47.0


def cover_layout(n):
    """사진 수 → (열, 행, 얼굴틀 지름, 칸 폭, 열 간격, 행 간격, 이름 글자, 날짜 글자). 얼굴이 가장 크게."""
    best = None
    for cols in range(1, min(n, 10) + 1):
        rows = -(-n // cols)
        rgap = 13.0 if rows <= 2 else 7.0 if rows == 3 else 5.0
        per = min(PER_MAX, (COVER_W - (cols - 1) * 4.0) / cols)
        fw = min(FW_MAX, per - 6.0)
        for _ in range(3):                     # 글자 크기가 얼굴 크기를 따라가므로 두세 번 맞춘다
            k = fw / FW_MAX
            label = (4.3 * 1.2 + 3.0 + 2.5 * 1.2 + 1.3) * max(k, .7)
            fw_v = (COVER_BOTTOM - COVER_TOP - (rows - 1) * rgap) / rows - label
            fw = min(FW_MAX, per - 6.0, fw_v)
        key = (round(fw, 2), -rows)
        if best is None or key > best[0]:
            best = (key, cols, rows, fw, per, rgap)
    _, cols, rows, fw, per, rgap = best
    cgap = min(12.0, (COVER_W - cols * per) / (cols - 1)) if cols > 1 else 0   # 적으면 가운데로 모은다
    k = max(fw / FW_MAX, .7)
    return dict(cols=cols, rows=rows, fw=round(fw, 2), per=round(per, 2), cgap=round(cgap, 2),
                rgap=rgap, nm=round(4.3 * k, 2), dt=round(2.5 * k, 2), dtcap=round(2.3 * k, 2))


def cover_css(L):
    face = L['fw'] - 1.6 * L['fw'] / FW_MAX
    k = L['fw'] / FW_MAX
    return f"""
/* ── 표지 사진판 (dd/calendar.py cover_layout: {L['cols']}열 × {L['rows']}행) ── */
.cpeople{{top:{COVER_TOP:g}mm;left:18mm;right:18mm;gap:{L['rgap']:g}mm}}
.crow{{justify-content:center;gap:{L['cgap']:g}mm}}
.crow .per{{width:{L['per']:g}mm}}
.crow .fw{{width:{L['fw']:g}mm;height:{L['fw']:g}mm}}
.crow .face{{width:{face:.2f}mm;height:{face:.2f}mm}}
.crow .nm{{font-size:{L['nm']:g}mm;margin-top:{3 * k:.2f}mm}}
.crow .dt{{font-size:{L['dt']:g}mm;letter-spacing:.16em;color:var(--latte);margin-top:{1.3 * k:.2f}mm;
  white-space:nowrap}}
.crow .dt.cap{{font-size:{L['dtcap']:g}mm;letter-spacing:.06em;color:var(--latte-lt)}}
.crow .dt.none{{visibility:hidden}}
.cline{{top:352mm}}
.foot .mid{{letter-spacing:.14em}}
"""


# 기존 양식에 없는 경우(여러 명 같은 날, 많은 생일 목록, 두 해 걸친 표지)를 위한 덧붙임
EXT_CSS = r"""
/* ── dd 확장: 같은 날 여러 명 ─────────────────────── */
.person.multi{justify-content:center}
.pps{display:flex;flex-wrap:wrap;justify-content:center;gap:1.2mm 1.6mm}
.pp{display:flex;flex-direction:column;align-items:center;min-width:0}
.multi .nm{letter-spacing:.02em;white-space:nowrap}
.multi .lunar{white-space:nowrap}
.n2 .pps{width:36.4mm}
.n2 .pp{width:17.2mm}
.n2 .fw{width:16.6mm;height:16.6mm}
.n2 .face{width:16mm;height:16mm}
.n2 .nm{font-size:3.2mm;margin-top:1.4mm}
.n2 .lunar{font-size:1.9mm;margin-top:.5mm}
.n3 .pps,.n4 .pps{width:33mm}
.n3 .pp,.n4 .pp{width:15.6mm}
.n3 .fw,.n4 .fw{width:13.2mm;height:13.2mm}
.n3 .face,.n4 .face{width:12.6mm;height:12.6mm}
.n3 .nm,.n4 .nm{font-size:2.6mm;margin-top:.7mm;letter-spacing:0}
.n3 .lunar,.n4 .lunar{font-size:1.6mm;margin-top:.2mm;letter-spacing:0}
.multi .hb{margin-top:1.4mm}
.rows-6 .person.multi{top:9.4mm;bottom:2mm}
.rows-6 .n2 .fw{width:14.6mm;height:14.6mm}
.rows-6 .n2 .face{width:14mm;height:14mm}
.rows-6 .n3 .pps,.rows-6 .n4 .pps{row-gap:.6mm}
.rows-6 .n3 .fw,.rows-6 .n4 .fw{width:9.6mm;height:9.6mm}
.rows-6 .n3 .face,.rows-6 .n4 .face{width:9.1mm;height:9.1mm}
.rows-6 .n3 .nm,.rows-6 .n4 .nm{font-size:2.3mm;margin-top:.4mm}
.rows-6 .multi .hb{margin-top:.8mm}

/* ── dd 확장: 이 달의 생일이 많을 때 ─────────────── */
.mlist .ml-g{display:grid;grid-auto-flow:column;column-gap:6mm;row-gap:2mm;justify-items:end}
.mlist.cols-3 .ml-i,.mlist.cols-4 .ml-i{font-size:3.1mm}
.mlist.cols-3 .ml-g,.mlist.cols-4 .ml-g{row-gap:1.5mm;column-gap:4.5mm}

/* ── dd 확장: 두 해에 걸친 표지 연도 ─────────────── */
.cyear.range{font-size:50mm;top:96mm;letter-spacing:0}
.cyear.range .dash{display:inline-block;margin:0 .06em;color:var(--latte-lt)}
"""


def cover_page(spec, bdays, months, mode):
    first_bd = {}
    for b in sorted(bdays, key=lambda b: b.date):
        first_bd.setdefault(id(b.person), b)
    items = []
    pairs = spec.cover_items or [(p, ph) for p in spec.people for ph in p.photos]
    for p, ph in pairs:
        b = first_bd.get(id(p))
        dt = f'{b.date.month:02d}.{b.date.day:02d}' if b else ''
        if not dt:
            items.append((ph, p.name, '', 'none'))
        elif ph.caption:
            items.append((ph, p.name, f'{dt} · {ph.caption}', 'cap'))
        else:
            items.append((ph, p.name, dt, ''))
    L = cover_layout(len(items))
    grid = ''
    for r in range(L['rows']):
        row = items[r * L['cols']:(r + 1) * L['cols']]
        cells = ''.join(
            f'<div class="per"><div class="fw"><img class="face" src="{url(ph.face)}" alt=""></div>'
            f'<span class="nm">{esc(nm)}</span><span class="dt {tone}">{esc(dt) or "&nbsp;"}</span></div>'
            for ph, nm, dt, tone in row)
        grid += f'<div class="crow">{cells}</div>'
    y0, y1 = months[0][0], months[-1][0]
    if mode == 'auto':
        mode = 'start' if y0 == y1 else 'range'
    if mode == 'range' and y0 != y1:
        cyear = f'<div class="cyear range">{y0}<span class="dash">–</span>{y1}</div>'
        ytext = f'{y0}–{y1}'
    else:
        cyear = f'<div class="cyear">{y0}</div>'
        ytext = f'{y0}'
    n = len(bdays)
    subtitle = spec.subtitle or f'{spec.group}의 열두 달, {COUNT_KR[n] if n < len(COUNT_KR) else n} 번의 생일'
    line = spec.line or DEFAULT_LINE
    page = f'''<section class="page page-cover">
  <div class="cmark"><img src="{url(LOGO)}" alt="DD"></div>
  <div class="cbrand"><span class="en">DEAR DORAN</span><span class="kr">디어도란</span></div>
  <div class="crule"></div>
  {cyear}
  <div class="ctitle">FAMILY BIRTHDAY CALENDAR</div>
  <div class="ckr">{esc(subtitle)}</div>
  <div class="cpeople">{grid}</div>
  <div class="cline">{esc(line)}</div>
  <div class="foot">
    <img class="fmark" src="{url(LOGO)}" alt="">
    <span>DEAR DORAN</span>
    <span class="mid">{ytext} {esc(spec.group)} 생일 달력</span>
    <span>A3 &nbsp;·&nbsp; 13 SHEETS</span>
  </div>
</section>'''
    return page, L, len(items)


def resolve(spec):
    months = span_months(spec.start)
    bdays, warns = [], []
    for p in spec.people:
        bs = birthdays_in_span(p, months)
        if not bs and not spec.allow_no_birthday:
            warns.append(f'{p.name}: 이 12개월 안에 생일이 없음 (음력 생일이 기간 밖으로 밀림) — 확인 필요')
        bdays.extend(bs)
    by_date = {}
    for b in bdays:
        by_date.setdefault(b.date, []).append(b.person.name)
    for d, names in by_date.items():
        if len(names) > MAX_SAME_DAY:
            raise CalendarError(f'{d} 생일 {len(names)}명 ({", ".join(names)}) — 한 칸 최대 {MAX_SAME_DAY}명')
    return months, bdays, warns


def build_html(spec):
    months, bdays, warns = resolve(spec)
    for y, _ in months:
        H.for_month(y, 1)                         # 공휴일 자료 없는 해면 여기서 멈춘다
    cover, L, n_cover = cover_page(spec, bdays, months, spec.cover_year)
    if n_cover > MAX_COVER:
        raise CalendarError(f'표지 사진 {n_cover}장 — 최대 {MAX_COVER}장')
    pages = [cover] + [month_page(spec, y, m, bdays, i) for i, (y, m) in enumerate(months)]
    with open(CSS_FILE, encoding='utf-8') as f:
        css = f.read().replace('{FONTS}', url(FONTS))
    doc = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<title>Dear Doran · {esc(spec.order)} 생일 달력 A3 13p</title>
<style>{css}{cover_css(L)}{EXT_CSS}</style></head><body>
{''.join(pages)}
</body></html>"""
    return doc, months, bdays, warns, L


# ---------------------------------------------------------------- 렌더 + 점검
FIT_JS = r"""() => {
  // 이름이 칸보다 넓으면 글자를 줄인다 (최소 60%). 줄인 것은 기록해 검수에 남긴다.
  const shr = [];
  document.querySelectorAll('.c.bd .nm, .crow .nm, .crow .dt').forEach(el => {
    const box = el.closest('.pp') || el.closest('.per') || el.closest('.c');
    const maxW = box.getBoundingClientRect().width - (el.closest('.pp') || el.closest('.per') ? 0 : 6*96/25.4);
    const base = parseFloat(getComputedStyle(el).fontSize);
    let fs = base;
    while (el.getBoundingClientRect().width > maxW && fs > base*0.6) {
      fs *= 0.96; el.style.fontSize = fs + 'px';
    }
    if (fs < base) shr.push(`${el.closest('.page').dataset.ym || '표지'} ${el.textContent} ${Math.round(fs/base*100)}%`);
  });
  return shr;
}"""

CHECK_JS = r"""() => {
  const MM = 96/25.4;
  const out = {pages: document.querySelectorAll('.page').length, issues: [], metrics: []};
  const inside = (a, b) => a.left >= b.left - 0.5 && a.right <= b.right + 0.5 && a.top >= b.top - 0.5 && a.bottom <= b.bottom + 0.5;
  document.querySelectorAll('.page').forEach((pg, i) => {
    const tag = pg.dataset.ym || '표지';
    const pr = pg.getBoundingClientRect();
    const holeTop = pr.top + 24*MM;
    let minTop = 1e9;
    pg.querySelectorAll('img,span,div').forEach(el => {
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) return;
      if (r.top - pr.top < minTop) minTop = r.top - pr.top;
      if (r.top < holeTop) out.issues.push(`${tag} 상단 24mm 침범: ${el.className||el.tagName}`);
      if (!inside(r, pr)) out.issues.push(`${tag} 페이지 밖으로 나감: ${el.className||el.tagName}`);
    });
    pg.querySelectorAll('img').forEach(im => {
      if (!im.complete || im.naturalWidth === 0) out.issues.push(`${tag} 이미지 로드 실패: ${im.getAttribute('src')}`);
    });
    [['.num','.dow'], ['.mast','.dow'], ['.dow','.grid'], ['.grid','.foot'], ['.brand','.mast'],
     ['.cyear','.ctitle'], ['.ctitle','.ckr'], ['.ckr','.cpeople'], ['.cpeople','.cline'], ['.cline','.foot']].forEach(([a,b]) => {
      const A = pg.querySelector(a), B = pg.querySelector(b);
      if (!A || !B) return;
      if (A.getBoundingClientRect().bottom > B.getBoundingClientRect().top + 0.5) out.issues.push(`${tag} ${a} 가 ${b} 와 겹침`);
    });
    // 마스트: 생일 목록이 월 이름과 겹치거나 위로 넘침
    const ml = pg.querySelector('.mlist'), meta = pg.querySelector('.meta'), mast = pg.querySelector('.mast');
    if (ml) {
      const r = ml.getBoundingClientRect();
      if (r.left < meta.getBoundingClientRect().right + 4*MM) out.issues.push(`${tag} 생일 목록이 월 이름과 너무 가까움`);
      if (r.top < mast.getBoundingClientRect().top - 0.5) out.issues.push(`${tag} 생일 목록이 위로 넘침`);
    }
    // 표지 문구 폭
    pg.querySelectorAll('.ckr,.cline,.cyear').forEach(el => {
      const range = document.createRange(); range.selectNodeContents(el);
      const r = range.getBoundingClientRect();
      if (r.left < pr.left + 16*MM || r.right > pr.right - 16*MM) out.issues.push(`${tag} 표지 문구가 너무 김: ${el.textContent}`);
    });
    pg.querySelectorAll('.crow .per').forEach(per => {
      const prr = per.getBoundingClientRect();
      per.querySelectorAll('.nm,.dt').forEach(el => {
        if (el.getBoundingClientRect().width > prr.width + 0.5) out.issues.push(`${tag} 표지 라벨 넘침: ${el.textContent}`);
      });
    });
    // 생일 칸: 내용이 칸 안에, 날짜 숫자와 겹치지 않게
    pg.querySelectorAll('.c.bd').forEach(c => {
      const cr = c.getBoundingClientRect();
      const nr = c.querySelector('.n').getBoundingClientRect();
      const mr = c.querySelector('.mini').getBoundingClientRect();
      const day = c.querySelector('.n').textContent;
      c.querySelectorAll('.person *').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width === 0) return;
        if (!inside(r, cr)) out.issues.push(`${tag}-${day} 생일 칸 밖으로 넘침: ${el.className} ${el.textContent}`);
      });
      c.querySelectorAll('.fw').forEach(fw => {
        const r = fw.getBoundingClientRect();
        if (r.top < nr.bottom + 0.5*MM && r.left < nr.right) out.issues.push(`${tag}-${day} 얼굴이 날짜 숫자와 겹침`);
        if (r.top < mr.bottom + 0.3*MM && r.right > mr.left) out.issues.push(`${tag}-${day} 얼굴이 MM.DD 와 겹침`);
      });
    });
    out.metrics.push({page: tag, minTopMM: +(minTop/MM).toFixed(1), bd: pg.querySelectorAll('.c.bd').length});
  });
  return out;
}"""


def render(html_path, pdf_path, png_dir, scale=1):
    from playwright.sync_api import sync_playwright
    exe = '/opt/pw-browsers/chromium'
    w = round(PAGE_W_MM / 25.4 * 96)
    h = round(PAGE_H_MM / 25.4 * 96)
    pngs = []
    with sync_playwright() as p:
        kw = {'executable_path': exe} if os.path.exists(exe) else {}
        b = p.chromium.launch(**kw)
        pg = b.new_page(viewport={'width': w, 'height': h}, device_scale_factor=scale)
        pg.goto('file://' + os.path.abspath(html_path))
        pg.evaluate('document.fonts.ready')
        pg.wait_for_timeout(400)
        shrunk = pg.evaluate(FIT_JS)
        info = pg.evaluate(CHECK_JS)
        fonts = pg.evaluate("() => [...document.fonts].map(f => f.family + ':' + f.status)")
        bad = [f for f in fonts if not f.endswith('loaded') and not f.endswith('unloaded')]
        if bad:
            info['issues'].append(f'폰트 로드 실패: {bad}')
        pg.pdf(path=pdf_path, width=f'{PAGE_W_MM}mm', height=f'{PAGE_H_MM}mm', print_background=True,
               margin={'top': '0', 'bottom': '0', 'left': '0', 'right': '0'},
               prefer_css_page_size=True, scale=1)
        if png_dir:
            os.makedirs(png_dir, exist_ok=True)
            for i in range(info['pages']):
                f = os.path.join(png_dir, f'p{i:02d}.png')
                pg.locator('.page').nth(i).screenshot(path=f, animations='disabled')
                pngs.append(f)
        b.close()
    info['shrunk'] = shrunk
    return info, pngs


def check_pdf(pdf_path):
    import pymupdf
    doc = pymupdf.open(pdf_path)
    errs = []
    if doc.page_count != 13:
        errs.append(f'PDF {doc.page_count}쪽 (13쪽이어야 함)')
    for i, page in enumerate(doc):
        w, h = page.rect.width / 72 * 25.4, page.rect.height / 72 * 25.4
        if abs(w - PAGE_W_MM) > 0.5 or abs(h - PAGE_H_MM) > 0.5:
            errs.append(f'p{i} 크기 {w:.1f}×{h:.1f}mm')
    t3 = {f[3] for p in doc for f in p.get_fonts() if f[2] == 'Type3'}
    if t3:
        errs.append(f'Type3 폰트 포함: {sorted(t3)}')
    return errs


def contact_sheet(pngs, path, bad_tags=(), cols=5, tw=360):
    ims = [Image.open(p).convert('RGB') for p in pngs]
    th = round(tw * PAGE_H_MM / PAGE_W_MM)
    rows = -(-len(ims) // cols)
    pad = 14
    sheet = Image.new('RGB', (cols * (tw + pad) + pad, rows * (th + pad) + pad), (230, 226, 220))
    from PIL import ImageDraw
    d = ImageDraw.Draw(sheet)
    for i, im in enumerate(ims):
        x, y = pad + (i % cols) * (tw + pad), pad + (i // cols) * (th + pad)
        sheet.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (x, y))
        if i in bad_tags:
            d.rectangle([x - 5, y - 5, x + tw + 4, y + th + 4], outline=(220, 30, 30), width=5)
    sheet.save(path, optimize=True)


def build(spec, out_dir, render_pngs=True):
    os.makedirs(out_dir, exist_ok=True)
    doc, months, bdays, warns, L = build_html(spec)
    no = spec.order
    html_path = os.path.join(out_dir, f'{no}_달력.html')
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(doc)
    pdf_path = os.path.join(out_dir, f'{no}_달력_인쇄용.pdf')
    info, pngs = render(html_path, pdf_path, os.path.join(out_dir, 'pages') if render_pngs else None)
    issues = list(info['issues']) + check_pdf(pdf_path)

    warns = list(warns) + H.warnings([y for y, _ in months])
    for b in bdays:
        for n in b.notes:
            warns.append(f'{b.person.name} {b.date:%Y.%m.%d}: {n}')
    for p in spec.people:
        for k, ph in enumerate(p.photos, 1):
            if ph.dpi and ph.dpi < DPI_BAD:
                warns.append(f'{p.name} 사진{k}: 표지 기준 {ph.dpi:.0f}dpi — 흐릿함, 교체 요청 권장')
            elif ph.dpi and ph.dpi < DPI_WARN:
                warns.append(f'{p.name} 사진{k}: 표지 기준 {ph.dpi:.0f}dpi — 약간 흐릴 수 있음')
    warns += [f'이름 글자 줄임: {s}' for s in info['shrunk']]

    bad_pages = set()
    for s in issues + warns:
        for i, (y, m) in enumerate(months, 1):
            if f'{y}-{m:02d}' in s or f'{y}.{m:02d}.' in s:
                bad_pages.add(i)
        if '표지' in s:
            bad_pages.add(0)
    if pngs:
        contact_sheet(pngs, os.path.join(out_dir, f'{no}_검수_13p.png'), bad_pages)
        Image.open(pngs[0]).save(os.path.join(out_dir, f'{no}_검수_표지.png'), optimize=True)

    report = dict(
        order=no, start=f'{spec.start[0]}-{spec.start[1]:02d}',
        months=[f'{y}-{m:02d}' for y, m in months],
        group=spec.group, cover_year=spec.cover_year, cover_layout=L,
        birthdays=[dict(name=b.person.name, date=b.date.isoformat(),
                        birth=f"{'음' if b.person.cal == 'lunar' else '양'} {b.person.month}.{b.person.day}",
                        notes=b.notes) for b in sorted(bdays, key=lambda b: b.date)],
        holidays_source=H.SOURCE, pages=info['metrics'], issues=issues, warnings=warns,
        pdf=os.path.basename(pdf_path))
    with open(os.path.join(out_dir, f'{no}_검수.json'), 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    return report, pdf_path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folder')
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--cover-year', choices=['auto', 'start', 'range'], default='auto')
    a = ap.parse_args()
    no = os.path.basename(os.path.normpath(a.folder))
    out_dir = os.path.join(a.out, no)
    try:
        spec = load_order(a.folder, os.path.join(out_dir, 'faces'))
        spec.cover_year = a.cover_year
        rep, pdf = build(spec, out_dir)
    except CalendarError as e:
        raise SystemExit(f'[멈춤] {no}: {e}')
    print(f"{no}: {rep['months'][0]} ~ {rep['months'][-1]}, 생일 {len(rep['birthdays'])}회, "
          f"표지 {rep['cover_layout']['cols']}열×{rep['cover_layout']['rows']}행 (지름 {rep['cover_layout']['fw']}mm)")
    for b in rep['birthdays']:
        print(f"  {b['date']}  {b['name']}  ({b['birth']}){'  ※ ' + '; '.join(b['notes']) if b['notes'] else ''}")
    print('점검 문제:', rep['issues'] or '없음')
    print('경고:', *(['\n  - ' + w for w in rep['warnings']] or ['없음']))
    print('PDF:', pdf)
    if rep['issues']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
