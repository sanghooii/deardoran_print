# -*- coding: utf-8 -*-
"""디어도란 2027 가족 생일 달력 — '생일 없는 기본형' 12장 + 12월 가명 예시 페이지 렌더.

2026-12-14 수정: 영어 월 이름 밑 소제목 제거, 헤더 오른쪽 MMXXVII 제거(13장 전부).

원본(build_calendar.py / calendar.html / calendar-data.json / pages/)은 건드리지 않고,
같은 CSS·같은 규격(301×424mm, 3x)으로 아래를 만든다.
  · calendar-blank.html          : 1~12월, 생일 데이터 전부 비움(공휴일 유지)
  · pages_blank/page-01..12.png  : 위 HTML의 월별 PNG
  · calendar-dec-alias.html      : 12월 생일 가명 예시(박하준/박준호/김지은)
  · pages_blank/page-dec-alias.png
"""
import os
import re
import sys

from playwright.sync_api import sync_playwright

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import build_calendar as bc  # noqa: E402  (import 만으로는 파일을 쓰지 않는다)

EXE = "/workspace/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell"
W_PX = round(301 / 25.4 * 96)
H_PX = round(424 / 25.4 * 96)

ALIAS = {"이로운": "박하준", "박상훈": "박준호", "이은별": "김지은"}
# 2026-12-14 사용자 요청: 12/5(가명 박하준) 얼굴은 표지 실사의 베이지 옷 아기로.
# 이 파일을 다시 실행해도 얼굴이 파란옷 사진으로 되돌아가지 않도록 여기서 고정한다.
FACE_OVERRIDE = {"이로운": "로운_beige"}

# 사용자 수정 요청(2026-12-14):
#  ① 영어 월 이름(JANUARY~DECEMBER) 밑의 한글 소제목 줄을 13장 전부에서 완전히 제거
#  ② 헤더 오른쪽 'FAMILY BIRTHDAY CALENDAR · MMXXVII' → 'FAMILY BIRTHDAY CALENDAR'만 남김
# build_calendar.py 는 그대로 두고, 생성된 마크업 문자열만 정밀 치환한다.
RE_SUBTITLE = re.compile(r'\n\s*<span class="kr">[^<]*번째 달[^<]*</span>')
RE_YEAR_RN = re.compile(r'FAMILY BIRTHDAY CALENDAR(?:\s|&nbsp;|·)*MMXXVII')


def month_page_clean(m):
    html = bc.month_page(m)
    html, n_sub = RE_SUBTITLE.subn("", html)
    html, n_yr = RE_YEAR_RN.subn("FAMILY BIRTHDAY CALENDAR", html)
    if n_sub != 1 or n_yr != 1:
        raise RuntimeError(f"{m}월 치환 이상: 소제목={n_sub}, MMXXVII={n_yr}")
    return html


def page_shell(pages):
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<title>Dear Doran · 2027 가족 생일 달력 (blank render)</title>
<style>{bc.CSS}</style></head><body>
{''.join(pages)}
</body></html>"""


def write_html(name, pages):
    p = os.path.join(BASE, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(page_shell(pages))
    return p


def render(html_path, shots):
    """shots: [(css_index, out_name), ...] — css_index 는 .page 중 몇 번째인지"""
    url = "file://" + html_path
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=EXE)
        pg = b.new_page(viewport={"width": W_PX, "height": H_PX}, device_scale_factor=3)
        pg.goto(url)
        pg.wait_for_timeout(600)
        pg.evaluate("document.fonts.ready")
        pg.wait_for_timeout(600)
        n = pg.evaluate("document.querySelectorAll('.page').length")
        bad = pg.evaluate("""() => {
          const out = [];
          document.querySelectorAll('img').forEach(im => {
            if (!im.complete || im.naturalWidth === 0) out.push(im.getAttribute('src'));
          });
          return out;
        }""")
        if bad:
            raise RuntimeError(f"이미지 로드 실패: {bad}")
        outdir = os.path.join(BASE, "pages_blank")
        os.makedirs(outdir, exist_ok=True)
        for idx, name in shots:
            if idx >= n:
                raise RuntimeError(f"{html_path}: .page {idx} 없음 (총 {n})")
            f = os.path.join(outdir, name)
            pg.locator(".page").nth(idx).screenshot(path=f, animations="disabled")
            print("  ", name, os.path.getsize(f) // 1024, "KB")
        b.close()


def main():
    # ① 생일 없는 1~12월
    orig_people = bc.PEOPLE_2027
    bc.PEOPLE_2027 = []
    blank_html = write_html("calendar-blank.html", [month_page_clean(m) for m in range(1, 13)])
    print("blank html:", blank_html)
    render(blank_html, [(i, f"page-{i + 1:02d}.png") for i in range(12)])

    # ② 12월 가명 예시 (소제목은 ①과 동일하게 제거, 생일 있음)
    bc.PEOPLE_2027 = [dict(p, name=ALIAS.get(p["name"], p["name"]),
                           face=FACE_OVERRIDE.get(p["name"], p["face"])) for p in orig_people]
    dec_html = write_html("calendar-dec-alias.html", [month_page_clean(12)])
    print("dec alias html:", dec_html)
    print("  names:", [p["name"] for p in bc.PEOPLE_2027 if p["month"] == 12])
    render(dec_html, [(0, "page-dec-alias.png")])

    # 모듈 상태 복원(다른 스크립트가 import 할 경우 대비)
    bc.PEOPLE_2027 = orig_people


if __name__ == "__main__":
    main()
