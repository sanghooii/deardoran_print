# -*- coding: utf-8 -*-
"""디어도란 2027 가족 생일 달력 — '빈 기본형' 인쇄용 PDF 생성.

사용자 요청(2026-12-14): 사진·생일이 들어가기 전 기본 양식을 레드프린팅 A3 타공형
벽걸이 캘린더 규격 인쇄용 PDF로 저장. 나중에 사진만 넣어 쓰도록.

구성: 표지(page-00, 생일 요약·얼굴 그리드 없음) + 1~12월(생일 없음, 공휴일 유지)
      = 13p, 재단 297×420mm / 작업 301×424mm (도련 2mm 포함)
수정 반영: 영어 월 이름 밑 한글 소제목 제거, 헤더 오른쪽 MMXXVII 제거
출력: deardoran-2027-a3-13p-blank.pdf  (기존 deardoran-2027-a3-13p.pdf 는 덮어쓰지 않음)
      pages_blank/page-00.png (표지 미리보기)
      preview-blank-13pages.png (13p 몽타주)
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import build_calendar as bc                     # noqa: E402
from build_blank_months import month_page_clean  # noqa: E402  (소제목·MMXXVII 치환 포함)

EXE = "/workspace/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell"
W_PX = round(301 / 25.4 * 96)   # 1138
H_PX = round(424 / 25.4 * 96)   # 1603

HTML_OUT = os.path.join(BASE, "calendar-blank-print.html")
PDF_OUT = os.path.join(BASE, "deardoran-2027-a3-13p-blank.pdf")
PNG_DIR = os.path.join(BASE, "pages_blank")
MONTAGE = os.path.join(BASE, "preview-blank-13pages.png")


def cover_page_blank():
    """생일 요약 문구·얼굴 그리드 없이 브랜드·연도·제목만 남긴 기본형 표지.

    - '우리 가족의 열두 달, 열 번의 생일' (생일 요약) 삭제
    - 인물 그리드(.cpeople) 삭제 → 사진은 나중에 들어가므로 자리 비움
    - 태그라인은 원본과 같은 344mm 위치 유지 (비어 있는 인물 영역이 곧 사진 자리)
    - MMXXVII 는 원래 표지에 없음(헤더 줄은 월 페이지에만 존재)
    """
    return f'''<section class="page page-cover">
  <div class="cmark"><img src="../../deardoran-logo/monogram-cocoa.png" alt="DD"></div>
  <div class="cbrand"><span class="en">DEAR DORAN</span><span class="kr">디어도란</span></div>
  <div class="crule"></div>
  <div class="cyear">2027</div>
  <div class="ctitle">FAMILY BIRTHDAY CALENDAR</div>
  <div class="cline">한 사람 한 사람, 잊지 않고 싶은 날</div>
  <div class="foot">
    <img class="fmark" src="../../deardoran-logo/monogram-cocoa.png" alt="">
    <span>DEAR DORAN</span>
    <span class="mid">2027 우리 가족 생일 달력</span>
    <span>A3 &nbsp;·&nbsp; 13 SHEETS</span>
  </div>
</section>'''


CHECK_JS = """() => {
  const MM = 96/25.4;
  const out = {pages: document.querySelectorAll('.page').length, issues: []};
  document.querySelectorAll('.page').forEach((pg, i) => {
    const pr = pg.getBoundingClientRect();
    const holeTop = pr.top + 24*MM, holeL = pr.left + pr.width/2 - 20*MM, holeR = pr.left + pr.width/2 + 20*MM;
    pg.querySelectorAll('img,span,div').forEach(el => {
      if (el.classList.contains('page') || el.tagName === 'BODY') return;
      if (!el.offsetParent) return;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) return;
      if (r.top < holeTop && r.right > holeL && r.left < holeR)
        out.issues.push(`p${i} 타공영역 침범: ${el.className||el.tagName}`);
    });
    pg.querySelectorAll('img').forEach(im => {
      if (!im.complete || im.naturalWidth === 0) out.issues.push(`p${i} 이미지 로드 실패: ${im.getAttribute('src')}`);
    });
    // 표지: 연도/제목/태그라인/푸터 세로 순서
    const cy = pg.querySelector('.cyear'), ct = pg.querySelector('.ctitle'),
          cl = pg.querySelector('.cline'), cf = pg.querySelector('.foot');
    if (cy && ct) {
      if (cy.getBoundingClientRect().bottom > ct.getBoundingClientRect().top + 0.5) out.issues.push(`p${i} 연도/제목 겹침`);
      if (cl.getBoundingClientRect().bottom > cf.getBoundingClientRect().top) out.issues.push(`p${i} 태그라인/푸터 겹침`);
    }
    // 월 페이지: 생일 칸·소제목·MMXXVII 가 없어야 함
    if (pg.querySelectorAll('.c.bd').length) out.issues.push(`p${i} 생일 칸 잔존`);
    if (pg.querySelectorAll('.meta .kr').length) out.issues.push(`p${i} 월 소제목 잔존`);
    const txt = pg.innerText;
    if (txt.includes('MMXXVII')) out.issues.push(`p${i} MMXXVII 잔존`);
    if (!pg.classList.contains('page-cover') && !txt.includes('FAMILY BIRTHDAY CALENDAR'))
      out.issues.push(`p${i} 헤더 문구 없음`);
  });
  return out;
}
"""


def main():
    orig_people = bc.PEOPLE_2027
    bc.PEOPLE_2027 = []
    pages = [cover_page_blank()] + [month_page_clean(m) for m in range(1, 13)]
    bc.PEOPLE_2027 = orig_people

    html = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<title>Dear Doran · 2027 가족 생일 달력 빈 기본형 A3 13p</title>
<style>{bc.CSS}</style></head><body>
{''.join(pages)}
</body></html>"""
    with open(HTML_OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print("html:", HTML_OUT)

    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=EXE)
        pg = b.new_page(viewport={"width": W_PX, "height": H_PX}, device_scale_factor=3)
        pg.goto("file://" + HTML_OUT)
        pg.wait_for_timeout(700)
        pg.evaluate("document.fonts.ready")
        pg.wait_for_timeout(700)

        info = pg.evaluate(CHECK_JS)
        print("pages:", info["pages"])
        print("issues:", info["issues"] if info["issues"] else "없음")
        if info["pages"] != 13:
            raise RuntimeError(f"페이지 수 {info['pages']} (13 이어야 함)")
        if info["issues"]:
            raise RuntimeError("검증 실패: " + "; ".join(info["issues"]))

        # 표지·월별 미리보기 PNG (3x ≈ 290dpi)
        os.makedirs(PNG_DIR, exist_ok=True)
        previews = []
        for i in range(13):
            f = os.path.join(PNG_DIR, f"page-{i:02d}.png")
            pg.locator(".page").nth(i).screenshot(path=f, animations="disabled")
            im = Image.open(f)
            dpi = round(im.width / (301 / 25.4), 1)
            im.save(f, dpi=(dpi, dpi), optimize=True)
            previews.append(f)
            print("  png", i, im.size, f"{os.path.getsize(f)/1e6:.2f}MB")

        # 인쇄용 PDF (13p, 301×424mm)
        pg.pdf(path=PDF_OUT, width="301mm", height="424mm", print_background=True,
               margin={"top": "0", "bottom": "0", "left": "0", "right": "0"},
               prefer_css_page_size=True, scale=1)
        print("pdf:", PDF_OUT, f"{os.path.getsize(PDF_OUT)/1e6:.2f}MB")
        b.close()

    # 13p 몽타주
    CW = 560
    GAP, M, CAP = 26, 50, 30
    TH = round(CW * 424 / 301)
    cols, rows = 5, 3
    wd = M * 2 + CW * cols + GAP * (cols - 1)
    ht = M * 2 + (TH + CAP) * rows + GAP * (rows - 1)
    canvas = Image.new("RGB", (wd, ht), "#EFE7DA")
    d = ImageDraw.Draw(canvas)
    try:
        ft = ImageFont.truetype("/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.otf", 22)
    except Exception:
        ft = ImageFont.load_default()
    titles = ["COVER (blank)"] + [f"2027 · {m:02d}" for m in range(1, 13)]
    for i, f in enumerate(previews):
        im = Image.open(f).convert("RGB").resize((CW, TH), Image.LANCZOS)
        r, c = divmod(i, cols)
        x, y = M + c * (CW + GAP), M + r * (TH + CAP + GAP)
        canvas.paste(im, (x, y))
        d.rectangle([x - 1, y - 1, x + CW, y + TH], outline="#D6C9B6")
        d.text((x + 2, y + TH + 6), titles[i], font=ft, fill="#6B5748")
    canvas.save(MONTAGE, optimize=True)
    print("montage:", MONTAGE, canvas.size)


if __name__ == "__main__":
    main()
