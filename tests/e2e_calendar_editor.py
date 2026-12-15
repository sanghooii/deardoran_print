# -*- coding: utf-8 -*-
"""달력 편집기(editor/calendar.html) 끝까지 눌러 보기 → 저장된 주문으로 인쇄 PDF 만들기.

Apps Script 대신 가짜 저장소를 끼워(Playwright route) 실제 드라이브에는 아무것도 보내지 않는다.
확인하는 것
  1) 시작월·문구·사람·사진·드래그/확대·음력 입력 → 확인 화면의 음력→양력 날짜가 생성기와 같은지
  2) 제출 요청: 주문정보.txt + 달력주문.json + 사진 1장씩
  3) 저장된 폴더로 dd.calendar 를 돌려 점검 문제 0
  4) 편집기 원형 틀에 보이던 크롭 == 생성기가 만든 얼굴 (상관계수)

    python3 tests/e2e_calendar_editor.py      # 화면은 out/_e2e_calendar/ 에 저장
"""
import base64
import json
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from dd import calendar as C  # noqa: E402

OUT = os.path.join(ROOT, 'out', '_e2e_calendar')
PAGE = 'file://' + os.path.join(ROOT, 'editor', 'calendar.html')
SUBMIT = 'https://script.google.com/macros/s/'


def test_photo(path, seed, w, h):
    """위치가 틀리면 바로 드러나는 비대칭 무늬 (사분면 색 + 한쪽에 치우친 원)."""
    rs = np.random.RandomState(seed)
    im = Image.new('RGB', (w, h))
    d = ImageDraw.Draw(im)
    cols = [tuple(int(c) for c in rs.randint(40, 230, 3)) for _ in range(4)]
    d.rectangle([0, 0, w // 2, h // 2], fill=cols[0])
    d.rectangle([w // 2, 0, w, h // 2], fill=cols[1])
    d.rectangle([0, h // 2, w // 2, h], fill=cols[2])
    d.rectangle([w // 2, h // 2, w, h], fill=cols[3])
    cx, cy, r = w * 0.62, h * 0.38, min(w, h) * 0.18
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(245, 215, 185), outline=(40, 30, 20), width=max(4, w // 150))
    d.line([0, h * 0.8, w, h * 0.2], fill=(20, 20, 20), width=max(6, w // 100))
    im.save(path, quality=92)


def main():
    from playwright.sync_api import sync_playwright
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    src, drive = os.path.join(OUT, 'src'), os.path.join(OUT, 'drive')
    os.makedirs(src)
    os.makedirs(drive)
    photos = {
        'a1': (1, 1600, 1200), 'a2': (2, 1200, 1600), 'b1': (3, 2000, 2000),
        'c1': (4, 3000, 2000), 'c2': (5, 900, 1200), 'c3': (6, 1500, 1500),
    }
    for k, (seed, w, h) in photos.items():
        test_photo(os.path.join(src, f'{k}.jpg'), seed, w, h)

    posts = []
    folder = {}

    def fake_apps_script(route):
        data = json.loads(route.request.post_data)
        posts.append({k: (v if k != 'base64' else f'<{len(v)}>') for k, v in data.items()})
        if data['mode'] == 'init':
            f = os.path.join(drive, data['orderNo'])
            os.makedirs(f)
            open(os.path.join(f, '주문정보.txt'), 'w', encoding='utf-8').write(data['infoText'])
            saved = 'calendarJson' in data
            if saved:
                open(os.path.join(f, '달력주문.json'), 'w', encoding='utf-8').write(data['calendarJson'])
            folder['path'] = f
            body = {'ok': True, 'folderId': 'FAKE', 'orderNo': data['orderNo'], 'calendarSaved': saved}
        else:
            with open(os.path.join(folder['path'], data['fileName']), 'wb') as fp:
                fp.write(base64.b64decode(data['base64']))
            body = {'ok': True, 'fileId': 'x'}
        route.fulfill(status=200, content_type='application/json', body=json.dumps(body))

    shots = {}
    with sync_playwright() as p:
        exe = '/opt/pw-browsers/chromium'
        b = p.chromium.launch(**({'executable_path': exe} if os.path.exists(exe) else {}))
        pg = b.new_page(viewport={'width': 1200, 'height': 1000})
        pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') and SUBMIT not in r.request.url
                 else (fake_apps_script(r) if SUBMIT in r.request.url else r.continue_()))
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(PAGE)
        pg.wait_for_selector('#to-people')

        # 1단계: 시작월 없이 다음 → 막혀야 함
        pg.click('#to-people')
        assert pg.locator('.err.show').count() == 1
        pg.click('[data-start="2027-03"]')
        pg.fill('#in-group', '햇살반')
        pg.fill('#in-line', '함께 자라는 우리, 고마운 하루하루')
        pg.screenshot(path=os.path.join(OUT, '1_달력정보.png'), full_page=True)
        pg.click('#to-people')

        def person(name, birth, lunar, files, drag=None, zoom=None):
            pg.fill('#in-name', name)
            pg.fill('#in-birth', birth)
            if lunar:      # 입력칸에 커서가 있는 채로 바로 음력 버튼 (실제 손님 순서)
                pg.click('[data-cal="음"]')
                assert pg.get_attribute('[data-cal="음"]', 'aria-pressed') == 'true', '음력 클릭이 사라짐'
            pg.set_input_files('#file-input', [os.path.join(src, f + '.jpg') for f in files])
            pg.wait_for_function(f'document.querySelectorAll(".thumb .cc.small").length === {len(files)}', timeout=20000)
            pg.click('[data-photo="0"]')
            if zoom:
                pg.locator('#zoom').fill(str(zoom))
            if drag:
                box = pg.locator('.cc.big').bounding_box()
                x0, y0 = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
                pg.mouse.move(x0, y0)
                pg.mouse.down()
                pg.mouse.move(x0 + drag[0], y0 + drag[1], steps=6)
                pg.mouse.up()
            pg.wait_for_timeout(200)
            shots[name] = pg.locator('.cc.big').screenshot()

        person('한봄', '19580412', True, ['a1', 'a2'], drag=(-60, 30), zoom=160)
        pg.click('#next-person')
        person('윤여름', '19610820', False, ['b1'], zoom=120)
        pg.click('#next-person')
        person('한가을', '20240630', True, ['c1', 'c2', 'c3'], drag=(40, -25))   # 음 6.30 → 2027 음 6월은 29일까지
        pg.click('[data-main="2"]')            # 3번째 사진을 대표로
        shots['한가을-대표'] = pg.locator('.cc.big').screenshot()
        msg = pg.inner_text('#birth-msg')
        assert '29일' in msg and pg.is_visible('#birth-msg'), msg
        pg.screenshot(path=os.path.join(OUT, '2_사람사진.png'), full_page=True)

        pg.click('#to-confirm')
        pg.wait_for_selector('#do-submit')
        assert pg.locator('#do-submit').is_disabled()
        pg.wait_for_timeout(300)
        pg.screenshot(path=os.path.join(OUT, '3_확인.png'), full_page=True)
        list_text = pg.inner_text('.month-list')
        pg.check('#consent')
        pg.check('#confirm')
        pg.click('#do-submit')
        pg.wait_for_selector('.order-no', timeout=60000)
        order_no = pg.inner_text('.order-no').strip()
        pg.screenshot(path=os.path.join(OUT, '4_완료.png'), full_page=True)
        b.close()

    assert not errors, errors
    print('주문번호', order_no, '· 요청', [q['mode'] for q in posts])
    assert [q['mode'] for q in posts] == ['init'] + ['photo'] * 6, posts
    j = json.load(open(os.path.join(folder['path'], '달력주문.json'), encoding='utf-8'))
    assert j['start'] == '2027-03' and j['group'] == '햇살반' and j['consent'] is True
    assert [ph['file'] for ph in j['people'][2]['photos']][0].endswith('_1.jpg')

    # 생성기로 인쇄 PDF
    spec = C.load_order(folder['path'], os.path.join(OUT, 'gen', 'faces'))
    rep, pdf = C.build(spec, os.path.join(OUT, 'gen'))
    print('생성기 점검 문제:', rep['issues'] or '없음')
    assert not rep['issues'], rep['issues']
    for bday in rep['birthdays']:
        d = bday['date']
        shown = f"{d[5:7]}.{d[8:10]}"
        assert shown in list_text, (bday, list_text)
        print(f"  {bday['name']} {bday['birth']} → {d} (편집기 확인 화면에도 {shown})")
    assert any('29일' in w for w in rep['warnings']), rep['warnings']

    # 편집기 원형 틀 ↔ 생성기 얼굴 크롭 비교 (원 안쪽만)
    def circ(img, n=200):
        a = np.asarray(img.convert('L').resize((n, n), Image.Resampling.LANCZOS), float)
        yy, xx = np.mgrid[:n, :n]
        m = (xx - n / 2 + .5) ** 2 + (yy - n / 2 + .5) ** 2 < (n * 0.45) ** 2
        return a[m]
    import io
    pairs = [('한봄', '01_1'), ('윤여름', '02_1'), ('한가을-대표', '03_1')]
    for key, face in pairs:
        ed = Image.open(io.BytesIO(shots[key]))
        gen = Image.open(os.path.join(OUT, 'gen', 'faces', face + '.png'))
        r = np.corrcoef(circ(ed), circ(gen))[0, 1]
        print(f'  크롭 일치 {key}: 상관계수 {r:.3f}')
        assert r > 0.95, (key, r)
    print('편집기 → 인쇄 PDF 끝까지 통과:', pdf)


if __name__ == '__main__':
    main()
