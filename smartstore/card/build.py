"""카드 상품 상세페이지 (스마트스토어 'HTML 작성'용) 만들기.

    python3 smartstore/card/build.py

- source/detail-*.png : 기존 상세 이미지 6장 (가로 1720px 원본). 제목·사진은 여기서 잘라 쓴다.
- editor/detail/card-v1-*.{png,jpg} : 잘라낸 이미지. 편집기 사이트와 함께 배포되어
  https://deardoran-editor.pages.dev/detail/ 아래에서 열린다.
- smartstore/card/card-detail.html : 스마트스토어 'HTML 작성' 칸에 붙여 넣을 내용.
- smartstore/card/_preview.html : 같은 내용을 내 컴퓨터 이미지로 보는 미리보기 (커밋하지 않음).

스마트스토어 시험 결과(smartstore/html-test_결과.md): <style>·class 는 지워지므로 모든 모양은 style="" 로 직접 쓴다.
이미지를 바꾸면 VERSION 을 올린다 (휴대폰·네이버에 남은 옛 이미지를 피하려고 파일 이름이 바뀌게).
"""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SRC = Path(__file__).resolve().parent / 'source'
OUT_IMG = ROOT / 'editor' / 'detail'
OUT_HTML = Path(__file__).resolve().parent / 'card-detail.html'
OUT_PREVIEW = Path(__file__).resolve().parent / '_preview.html'
BASE_URL = 'https://deardoran-editor.pages.dev/detail/'
VERSION = 'v1'
# 섹션 제목 이미지 크기: PC 에서 원본 대비 배율, 휴대폰은 그만큼 같은 비율로 줄어든다 (원본 이미지는 휴대폰에서 0.23배).
TITLE_SCALE = 1.0
TITLE_MOBILE_BOOST = 1.6  # 휴대폰에서 원본 이미지보다 이만큼 크게 (본문 글자와 균형)

C = dict(bg='#FAF5EC', box='#F2E9DA', ink='#3D2C25', body='#685044', label='#94785F',
         accent='#8A5C3C', num='#B4987F', rule='#DCCCB6')
FONT = "'Pretendard','Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR',sans-serif"

# (이름, 원본, (x0, y0, x1, y1), 형식, 화면 최대 폭 px 또는 None=꽉 차게)
CROPS = [
    ('hero-head',   'detail-1',     (300, 140, 1420, 1250), 'png', 560),
    ('hero-photo',  'detail-1',     (0, 1312, 1720, 3596), 'jpg', None),
    ('t-config',    'detail-2',     (104, 297, 721, 517), 'png', None),
    ('config-photo', 'detail-2',    (0, 1060, 1720, 2390), 'jpg', None),
    ('editor',      'detail-2',     (0, 3896, 1720, 5574), 'jpg', None),
    ('t-types',     'detail-types', (104, 287, 906, 507), 'png', None),
    ('type-1',      'detail-types', (900, 1170, 1620, 1662), 'png', 360),
    ('type-2',      'detail-types', (900, 1772, 1620, 2264), 'png', 360),
    ('type-3',      'detail-types', (900, 2580, 1620, 3096), 'png', 360),
    ('t-options',   'detail-3',     (104, 297, 814, 517), 'png', None),
    ('tin-photo',   'detail-3',     (0, 2382, 1720, 3840), 'jpg', None),
    ('calendar',    'detail-3',     (104, 4176, 1616, 4826), 'jpg', None),
    ('t-order',     'detail-4',     (104, 295, 784, 515), 'png', None),
    ('t-info',      'detail-5',     (104, 295, 648, 515), 'png', None),
    ('logo-foot',   'detail-5',     (118, 5083, 428, 5159), 'png', 155),
]


def make_images():
    OUT_IMG.mkdir(parents=True, exist_ok=True)
    info = {}
    for name, src, box, fmt, maxw in CROPS:
        im = Image.open(SRC / f'{src}.png').convert('RGB').crop(box)
        fn = f'card-{VERSION}-{name}.{fmt}'
        if fmt == 'jpg':
            im.save(OUT_IMG / fn, quality=88, optimize=True, progressive=True)
        else:
            im.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(
                OUT_IMG / fn, optimize=True)
        w = im.width // 2  # 원본은 2배 크기
        info[name] = (fn, maxw if maxw else w, im.width, im.height)
    return info


# ---------- HTML 조각 ----------
def img(info, name, alt, base, full=False, center=False, mt=0, mb=0):
    fn, maxw, _, _ = info[name]
    mw = '' if full else f'max-width:{maxw}px;'
    m = f'margin:{mt}px auto {mb}px;' if center else f'margin:{mt}px 0 {mb}px;'
    return (f'<img src="{base}{fn}" alt="{alt}" '
            f'style="display:block;width:100%;{mw}height:auto;{m}border:0;">')


def p(text, size=16, color=None, weight=400, mt=0, mb=0, align=None, ls=None, lh=1.75):
    st = f'margin:{mt}px 0 {mb}px;font-size:{size}px;line-height:{lh};color:{color or C["body"]};font-weight:{weight};'
    if align:
        st += f'text-align:{align};'
    if ls:
        st += f'letter-spacing:{ls};'
    return f'<p style="{st}">{text}</p>'


def b(text):
    return f'<b style="color:{C["ink"]};font-weight:700;">{text}</b>'


def pad(inner, top=0, bottom=0, bg=None):
    st = f'padding:{top}px 6% {bottom}px;'
    if bg:
        st += f'background:{bg};'
    return f'<div style="{st}">{inner}</div>'


def label(no, name):
    return p(f'{no}&nbsp;&nbsp;——&nbsp;&nbsp;{name}', size=13, color=C['label'], ls='2px', mb=18)


def section_head(info, base, no, name, title_img, alt):
    fn, natural, srcw, _ = info[title_img]
    maxw = round(natural * TITLE_SCALE)
    pct = min(100, round(srcw / 1720 / 0.88 * 100 * TITLE_MOBILE_BOOST * TITLE_SCALE, 1))
    return label(no, name) + (f'<img src="{base}{fn}" alt="{alt}" style="display:block;width:{pct}%;'
                              f'max-width:{maxw}px;height:auto;margin:0 0 22px;border:0;">')


def row(cells, wrap=True, extra=''):
    return f'<div style="display:flex;{"flex-wrap:wrap;" if wrap else ""}{extra}">{"".join(cells)}</div>'


def cell(inner, basis='220px', grow=1, shrink=1, extra=''):
    return f'<div style="flex:{grow} {shrink} {basis};min-width:0;box-sizing:border-box;{extra}">{inner}</div>'


def numbered(items):
    """01 제목 / 본문 — 왼쪽 번호 열."""
    out = []
    for i, (title, body) in enumerate(items, 1):
        out.append(row([
            cell(p(f'{i:02d}', size=14, color=C['num'], mt=3), basis='48px', grow=0, shrink=0),
            cell(p(title, size=18, color=C['ink'], weight=700, mb=8) + p(body), basis='0px'),
        ], wrap=False, extra=f'border-top:1px solid {C["rule"]};padding:26px 0;'))
    return ''.join(out)


def build_html(info, base):
    H = []
    # ① 첫 화면
    H.append(pad(img(info, 'hero-head', '디어도란 가족 메모리 카드 — 가족의 얼굴과 이야기를 카드로 남기는 시간', base, center=True), top=0, bottom=34))
    H.append(img(info, 'hero-photo', '틴케이스와 디어도란 카드', base, full=True))
    uses = [('부모님 · 어르신께', '자주 보지 못하는 손주<br>얼굴을 꺼내 보는 선물.'),
            ('생신', '케이크 앞에서 한 장씩,<br>이름과 얼굴을 돌려 봅니다.'),
            ('명절 · 집들이', '각자 스마트폰만 보던<br>모두 함께하는 시간으로.')]
    H.append(pad(row([cell(p(f'{i:02d}', size=13, color=C['num']) + p(t, size=19, color=C['ink'], weight=700, mt=6, mb=8) + p(d),
                           basis='200px', extra=f'padding:22px 16px 22px 0;border-top:1px solid {C["rule"]};')
                      for i, (t, d) in enumerate(uses, 1)]), top=50, bottom=40))

    # ② 01 구성
    s = section_head(info, base, '01', '구성', 't-config', '카드 스무 장과 셀프 사진 편집기')
    s += p('한 세트는 스무 장입니다.<br>사진과 이름만 넣으면 카드가 그 자리에서 만들어집니다.', size=17, mb=28)
    specs = ['54 × 86 mm', '스노우지 300g', '양면 무광 코팅', '20장 1세트']
    s += row([cell(p(x, size=15, color=C['ink'], weight=700), basis='140px',
                   extra=f'padding:14px 0;border-bottom:1px solid {C["rule"]};') for x in specs],
             extra=f'border-top:2px solid {C["ink"]};')
    H.append(pad(s, top=90, bottom=40))
    H.append(img(info, 'config-photo', '카드 앞면과 뒷면', base, full=True))
    H.append(pad(p('앞면 얼굴 · 뒷면은 디어도란 로고 — 양면 인쇄', size=14, color=C['label'], align='right'), top=10, bottom=30))
    H.append(pad(numbered([
        ('손에 쥐었을 때의 두께', '스노우지 300g에 양면 무광 코팅을 입혔습니다. 빛이 반사되지 않아 사진의 색이 차분하게 남고, 카드가 쉽게 휘지 않습니다.'),
        ('앞면은 얼굴, 뒷면은 로고', '카드 앞면에는 얼굴 사진이나 이름 · 정보를, 뒷면에는 디어도란 로고를 인쇄합니다. 양면 인쇄라 뒤집어 놓아도 카드가 비어 보이지 않습니다.'),
        ('셀프 사진 편집기', '전용 링크에서 가족 사진과 이름만 넣으면, 얼굴 카드와 정보 카드가 그 자리에서 만들어집니다. 원 안에서 얼굴 위치와 크기를 맞추고, 완성된 카드를 화면에서 확인한 뒤 그대로 접수하시면 됩니다.'),
    ]), top=0, bottom=40))
    H.append(img(info, 'editor', '셀프 사진 편집기 화면', base, full=True))
    s = p('사진을 올리면 옆에서 카드가 바로 만들어집니다. 마음에 들지 않으면 다시 올리면 됩니다.', size=15, color=C['label'])
    s += p('실제 셀프 사진 편집기 화면 · 샘플 가족으로 체험한 모습', size=14, color=C['label'], align='right', mt=4, mb=30)
    steps = [('사진 올리기', '전용 링크에서 휴대폰에 있는 사진을 그대로 올립니다. 단체사진에서도 얼굴이 잘 보이게 맞출 수 있습니다.'),
             ('얼굴 위치와 크기', '원 안에서 확대와 위아래를 맞춰, 얼굴이 한가운데 오게 합니다.'),
             ('이름과 가족 정보', '이름이나 호칭, 생일 · 관계 · 직업 · 특징 가운데 카드에 넣고 싶은 것만 적습니다. 비워 둔 항목은 인쇄되지 않습니다.'),
             ('확인하고 접수', '완성된 카드를 화면에서 보고, 마음에 들면 그대로 접수합니다.')]
    s += row([cell(p(f'{i:02d}', size=13, color=C['num']) + p(t, size=18, color=C['ink'], weight=700, mt=4, mb=6) + p(d),
                   basis='260px', extra=f'padding:22px 20px 24px 0;border-top:1px solid {C["rule"]};')
              for i, (t, d) in enumerate(steps, 1)], extra=f'border-bottom:1px solid {C["rule"]};')
    H.append(pad(s, top=14, bottom=20))

    # ③ 02 유형
    s = section_head(info, base, '02', '유형', 't-types', '같은 가족, 세 가지 방식으로 놀기')
    s += p('카드 20장은 그대로입니다. 어떤 카드를 넣고 빼느냐에 따라 놀이만 달라집니다.<br>'
           '같은 사진 찾기 2종, 얼굴·정보 매칭 1종 — 세 가지 모두 카드 20장 한 세트입니다.', size=17, mb=40)

    def group(letter, title, note):
        return row([cell(p(f'<span style="color:{C["num"]};font-size:13px;">{letter}</span>&nbsp;&nbsp;{title}', size=20, color=C['ink'], weight=700), basis='200px'),
                    cell(p(note, size=14, color=C['label']), basis='200px', extra='text-align:right;')],
                   extra=f'align-items:flex-end;padding-bottom:12px;border-bottom:1px solid {C["ink"]};')

    def type_block(no, title, sub, body, rec, image, alt, last=False):
        text = (p(no, size=13, color=C['num']) + p(title, size=20, color=C['ink'], weight=700, mt=2) +
                p(sub, size=15, color=C['label'], mb=10) + p(body) + p(rec, size=15, color=C['accent'], mt=10))
        return row([cell(text, basis='280px', extra='padding:28px 20px 10px 0;'),
                    cell(img(info, image, alt, base, center=True), basis='300px', extra='padding:24px 0;')],
                   extra='' if last else f'border-bottom:1px solid {C["rule"]};')

    s += group('A', '같은 사진 찾기', '얼굴 10명 × 2장씩 = 총 20장')
    s += type_block('01', '같은 사진 찾기 (이름)', '얼굴 + 이름&nbsp;&nbsp;20장',
                    '같은 얼굴과 같은 이름표를 얹은 카드가 두 장씩. 뒤집어 놓고 같은 카드를 찾으며 가족의 이름을 익힙니다.',
                    '어르신 인지 놀이 · 아이 이름 익히기 추천', 'type-1', '얼굴과 이름 카드 두 장')
    s += type_block('02', '같은 사진 찾기 (호칭)', '얼굴 + 호칭&nbsp;&nbsp;20장',
                    '이름 대신 호칭을 넣습니다. 글자를 읽기 전에도 엄마·아빠·할머니를 그림처럼 알아봅니다.',
                    '엄마 · 아빠 · 할머니 — 영유아 · 아기 추천', 'type-2', '얼굴과 호칭 카드 두 장', last=True)
    s += '<div style="height:44px;"></div>'
    s += group('B', '얼굴·정보 매칭', '얼굴 10장 + 정보 10장 = 총 20장')
    s += type_block('03', '얼굴·정보 매칭', '무명 얼굴 10 + 이름·정보 10',
                    '이름 없는 얼굴 카드를 펼쳐 두고, 이름과 특징이 적힌 정보 카드를 짝지어 놓습니다. 가장 기본이 되는 방식입니다.',
                    '얼굴을 보고 이름과 특징 맞히기', 'type-3', '이름 없는 얼굴 카드와 정보 카드', last=True)
    s += f'<div style="border-top:1px solid {C["rule"]};padding-top:26px;margin-top:10px;">'
    s += p(f'처음이시라면 {b("01 같은 사진 찾기 (이름)")}부터, 온 가족이 모인 자리라면 {b("03 얼굴·정보 매칭")}을 권합니다.', size=17)
    s += '</div>'
    H.append(pad(s, top=100, bottom=50))
    box = p('세 가지 유형 모두', size=14, color=C['label'], ls='2px', mb=10)
    for k, v in [('선물 포장', f'틴케이스(선물 포장) 옵션 {b("추가 가능")}'), ('세트 구성', f'2027 생일 달력 세트 옵션 {b("추가 가능")}')]:
        box += row([cell(p(k, size=15, color=C['label']), basis='96px', grow=0, shrink=0), cell(p(v, size=17, color=C['ink']), basis='0px')],
                   wrap=False, extra=f'padding:16px 0;border-top:1px solid {C["rule"]};')
    H.append(pad(box, top=36, bottom=36, bg=C['box']))

    # ④ 03 옵션
    s = section_head(info, base, '03', '옵션', 't-options', '다섯 가지 옵션, 모든 옵션 무료배송')
    s += p('카드만, 선물 포장까지, 달력까지.<br>필요한 것만 골라도 되고, 세트로 받으시면 한 번에 챙겨 드립니다.', size=17, mb=28)
    for k, v in [('옵션 1 · 유형', '같은 사진 찾기(이름) · 같은 사진 찾기(호칭) · 얼굴·정보 매칭 중 선택'),
                 ('옵션 2 · 구성', '아래 다섯 가지 가운데 선택')]:
        s += row([cell(p(k, size=14, color=C['label']), basis='110px', grow=0, shrink=0), cell(p(v, size=15), basis='0px')],
                 wrap=False, extra=f'padding:14px 0;border-top:1px solid {C["rule"]};')
    opts = [('기본형', '카드 20장 + PVC 미니백 · 세 가지 유형 중 선택'),
            ('틴케이스 선물형', '카드 20장 + 디어도란 틴케이스 · 그대로 건네도 되는 선물 구성'),
            ('2027 가족 생일 달력', 'A3 297 × 420 mm · 13장(표지 포함) 타공형 + 마끈 · 생일이 있는 날에 얼굴과 이름 인쇄 · 시작월 선택(2027년 1~4월)'),
            ('기본형 세트', '기본형 + 2027 가족 생일 달력'),
            ('선물형 세트', '틴케이스 선물형 + 2027 가족 생일 달력')]
    s += f'<div style="border-top:2px solid {C["ink"]};margin-top:22px;">'
    for i, (k, v) in enumerate(opts, 1):
        inner = row([cell(p(k, size=18, color=C['ink'], weight=700), basis='190px', grow=0),
                     cell(p(v, size=15), basis='220px')])
        s += row([cell(p(f'{i:02d}', size=13, color=C['num'], mt=4), basis='40px', grow=0, shrink=0), cell(inner, basis='0px')],
                 wrap=False, extra=f'padding:18px 0;border-bottom:1px solid {C["rule"]};')
    s += '</div>'
    s += p('가격과 할인은 스마트스토어 옵션에서 확인하실 수 있습니다. 전 옵션 무료배송입니다.', size=14, color=C['label'], mt=14)
    H.append(pad(s, top=100, bottom=50))
    H.append(img(info, 'tin-photo', '틴케이스 선물형', base, full=True))
    H.append(pad(p('틴케이스 선물형 · 카드 20장 + 틴케이스', size=14, color=C['label'], align='right'), top=10, bottom=40))
    s = row([cell(p('2027 가족 생일 달력', size=20, color=C['ink'], weight=700), basis='200px'),
             cell(p('A3 297 × 420 mm · 13장(표지 포함) · 타공형 + 마끈', size=14, color=C['label']), basis='240px', extra='text-align:right;')],
            extra=f'align-items:flex-end;padding-bottom:12px;border-bottom:1px solid {C["rule"]};margin-bottom:20px;')
    s += img(info, 'calendar', '생일 달력 표지, 생일이 있는 달, 생일이 없는 달', base, full=True)
    s += row([cell(p(t, size=13, color=C['label'], lh=1.4), basis='0px', extra='padding-right:6px;')
              for t in ['표지', '12월 · 생일이 있는 달', '1월 · 생일이 없는 달']], wrap=False, extra='margin-top:8px;')
    s += p('생일이 있는 날에는 얼굴 사진과 이름이 함께 인쇄됩니다.<br>'
           '2027년 1월·2월·3월·4월 중 시작월을 고르시면, 그달부터 12개월, 표지를 포함해 13장입니다.<br>'
           '가족은 최대 30명까지, 음력 생일은 그해 양력 날짜로 바꿔 넣어 드립니다.', size=15, mt=18)
    H.append(pad(s, top=0, bottom=40))

    # ⑤ 04 주문과 제작
    s = section_head(info, base, '04', '주문과 제작', 't-order', '주문에서 도착까지 네 단계')
    s += p('편집기에서 만드신 카드를 그대로 인쇄해 보내드립니다.<br>주문번호와 결제만 확인되면 바로 제작에 들어갑니다.', size=17, mb=28)
    order = [
        ('편집기에서 만들기',
         '전용 셀프 사진 편집기 링크에서 가족 사진과 정보를 올리고, 완성된 카드 20장을 미리보기로 직접 확인합니다. '
         f'달력이 포함된 옵션은 {b("달력 편집기")}에서 생일과 사진을 넣어 주세요. 결제 전에 만들어 두셔도, 결제 후에 만드셔도 됩니다.'),
        ('제출 &amp; 주문번호 발급',
         '미리보기를 확인하신 뒤 제작에 동의하고 제출하시면 주문번호(DD-…)가 발급됩니다. 이 번호로 주문과 제출하신 카드를 연결해 확인합니다.'),
        ('주문 시 배송 메시지 입력',
         f'스마트스토어(또는 아이디어스)에서 결제하실 때, {b("배송 메시지에 발급받은 주문번호를")} 적어 주세요. '
         f'{b("세트는 카드·달력 주문번호 두 개를 함께")} 적어 주세요. 주문번호가 확인되어야 제작을 시작할 수 있습니다.'),
        ('확인 후 바로 인쇄·발송',
         f'주문번호와 결제가 확인되면 {b("별도 시안 확인 없이")} 제출하신 미리보기 그대로 제작에 들어갑니다. '
         f'내용을 바꾸셔야 한다면 제출 후 {b("24시간 안에")} 주문번호와 함께 문의해 주세요. 확인된 순서대로 인쇄해 영업일 기준 7일 안에 발송합니다.'),
    ]
    s += f'<div style="border-top:2px solid {C["ink"]};">'
    for i, (t, d) in enumerate(order, 1):
        s += row([cell(p(f'{i:02d}', size=24, color=C['num'], lh=1.2), basis='64px', grow=0, shrink=0),
                  cell(p(t, size=18, color=C['ink'], weight=700, mb=8) + p(d), basis='0px')],
                 wrap=False, extra=f'padding:26px 0;border-bottom:1px solid {C["rule"]};' if i < 4 else 'padding:26px 0;')
    s += '</div>'
    H.append(pad(s, top=100, bottom=50))
    box = p('PRIVACY', size=13, color=C['label'], ls='3px', mb=14)
    box += p('편집기로 제출하신 가족 사진과 개인정보는 배송 완료 후 30일 안에 영구 삭제됩니다.', size=20, color=C['ink'], weight=600, lh=1.6, mb=14)
    box += p('제작 목적 외에는 사용하지 않으며, 삭제된 자료는 다시 복구되지 않습니다.', size=14, color=C['label'])
    H.append(pad(box, top=40, bottom=44, bg=C['box']))

    # ⑥ 05 안내
    s = section_head(info, base, '05', '안내', 't-info', '규격과 배송, 자주 묻는 질문')
    spec = [('카드', '54 × 86 mm · 스노우지 300g 양면 무광 코팅'),
            ('유형', '같은 사진 찾기(이름) · 같은 사진 찾기(호칭) · 얼굴·정보 매칭 중 선택'),
            ('구성', '20장 1세트' + p('같은 사진 찾기 — 얼굴 카드 10종 × 2장<br>얼굴·정보 매칭 — 얼굴 10장 + 정보 10장', size=14, color=C['label'], mt=4)),
            ('달력', 'A3 297 × 420 mm · 13장(표지 포함) 타공형 + 마끈 · 시작월 4가지 · 최대 30명'),
            ('포장', 'PVC 미니백 또는 틴케이스'),
            ('배송', '전 옵션 무료배송 · 주문번호 확인 후 영업일 기준 7일 안에 발송')]
    s += f'<div style="border-top:2px solid {C["ink"]};">'
    for k, v in spec:
        s += row([cell(p(k, size=14, color=C['label']), basis='72px', grow=0, shrink=0),
                  cell(f'<div style="font-size:16px;line-height:1.75;color:{C["ink"]};">{v}</div>', basis='0px')],
                 wrap=False, extra=f'padding:16px 0;border-bottom:1px solid {C["rule"]};')
    s += '</div>'
    s += p('FAQ', size=13, color=C['label'], ls='3px', mt=56, mb=10)
    faq = [
        ('사진은 어떤 것을 보내야 하나요?',
         '얼굴이 정면으로 잘 보이는 사진이 가장 예쁘게 나옵니다. 전용 링크에서 사진을 올리면 카드가 그 자리에서 만들어지고, 원 안에서 얼굴 위치와 크기를 직접 맞춰 보실 수 있습니다.'),
        ('정보를 다 채워야 하나요?',
         '같은 사진 찾기는 이름(또는 호칭)만 있으면 됩니다. 얼굴·정보 매칭은 이름과 생일만으로도 만들 수 있고, 관계 · 직업 · 특징은 비워 두셔도 됩니다.'),
        ('10명이 안 되면 어떻게 해야 하나요?',
         '디어도란 가족 카드는 총 20장(10쌍)이 기본 구성입니다. 10명이 안 되더라도 남는 칸은 가족 질문카드로 알차게 채워 20장을 맞춰 드립니다. 같은 가족의 다른 사진이나 반려동물 사진을 추가해 10쌍을 채우셔도 좋습니다.'),
        ('유형에 따라 난이도가 어떻게 다른가요?',
         '같은 사진 찾기(이름 · 호칭)는 같은 그림을 찾는 가장 가벼운 놀이이고, 얼굴·정보 매칭은 이름 없는 얼굴 카드와 정보 카드를 짝지어 맞히는 놀이입니다. 아이와는 같은 사진 찾기부터, 온 가족이 모인 자리에서는 얼굴·정보 매칭까지 고르시면 됩니다.'),
        ('음력 생일도 되나요?',
         "네. 편집기에서 '음력'을 고르시면 해당 연도의 양력 날짜로 바꿔 넣고, 바뀐 날짜를 제출 전에 보여 드립니다. 윤달 생일은 평달 기준으로 넣습니다."),
        ('내용을 바꿀 수 있나요?',
         '제출 후 24시간 안에 주문번호와 함께 문의해 주세요. 주문번호와 결제가 확인되면 별도 시안 확인 없이 제작에 들어가므로 그 이후에는 변경이 어렵습니다.'),
        ('주문 후 취소할 수 있나요?',
         '맞춤 제작 상품이라 제작이 시작된 뒤에는 단순 변심에 의한 취소 · 반품이 어렵습니다. 인쇄 불량이나 배송 중 파손은 문의 주시면 확인해 드립니다.'),
    ]
    for q, a in faq:
        s += f'<div style="border-top:1px solid {C["rule"]};padding:22px 0;">'
        s += row([cell(p('Q', size=13, color=C['num'], mt=3), basis='26px', grow=0, shrink=0), cell(p(q, size=18, color=C['ink'], weight=600), basis='0px')], wrap=False)
        s += row([cell(p('A', size=13, color=C['num'], mt=3), basis='26px', grow=0, shrink=0), cell(p(a), basis='0px')], wrap=False, extra='margin-top:6px;')
        s += '</div>'
    s += f'<div style="border-top:1px solid {C["rule"]};padding-top:34px;">'
    s += p('주의사항', size=13, color=C['label'], ls='2px', mb=8)
    s += p('· 모니터와 화면 설정에 따라 실제 색상과 다르게 보일 수 있습니다.<br>'
           '· 맞춤 제작 상품 특성상 제작 시작 후 단순 변심에 의한 취소 · 반품이 어렵습니다.', size=14, color=C['label'])
    s += '</div>'
    s += row([cell(img(info, 'logo-foot', 'DEAR DORAN 디어도란', base), basis='160px'),
              cell(p('문의 · 스마트스토어 톡톡', size=14, color=C['label']), basis='160px', extra='text-align:right;')],
             extra=f'align-items:center;border-top:1px solid {C["rule"]};margin-top:40px;padding-top:28px;')
    H.append(pad(s, top=100, bottom=60))

    body = ''.join(H)
    return (f'<div style="max-width:848px;margin:0 auto;background:{C["bg"]};color:{C["body"]};'
            f'font-family:{FONT};font-size:16px;line-height:1.75;word-break:keep-all;text-align:left;">'
            f'{body}</div>')


def main():
    info = make_images()
    html = build_html(info, BASE_URL)
    OUT_HTML.write_text(html + '\n', encoding='utf-8')
    prev = build_html(info, (OUT_IMG.as_uri() + '/'))
    OUT_PREVIEW.write_text('<!DOCTYPE html><html><head><meta charset="utf-8">'
                           '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
                           f'<body style="margin:0;background:#fff;">{prev}</body></html>', encoding='utf-8')
    total = sum((OUT_IMG / v[0]).stat().st_size for v in info.values())
    print(f'이미지 {len(info)}개 {total/1e6:.1f}MB → {OUT_IMG}')
    print(f'HTML {len(html):,}자 → {OUT_HTML}')
    for v in info.values():
        print(f'  {v[0]:32s} {v[2]}×{v[3]}  {(OUT_IMG / v[0]).stat().st_size/1e3:.0f}KB')


if __name__ == '__main__':
    main()
