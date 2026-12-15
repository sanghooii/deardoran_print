# -*- coding: utf-8 -*-
"""calendar.html → ① 13p 인쇄용 PDF(301×424mm) ② 미리보기 PNG ③ 몽타주 ④ 타공 가이드"""
import io
import os

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

BASE = os.path.dirname(os.path.abspath(__file__))
EXE = "/workspace/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell"
URL = "file://" + os.path.join(BASE, "calendar.html")
PDF = os.path.join(BASE, "deardoran-2027-a3-13p.pdf")

# CSS px (96dpi) 환산: 301mm/424mm
W_PX = round(301 / 25.4 * 96)   # 1138
H_PX = round(424 / 25.4 * 96)   # 1603

CHECK_JS = """() => {
  const MM = 96/25.4;
  const out = {pages: document.querySelectorAll('.page').length, issues: [], metrics: []};
  document.querySelectorAll('.page').forEach((pg, i) => {
    const pr = pg.getBoundingClientRect();
    // 타공 안전영역: 상단에서 24mm 이내 & 좌우 중앙 ±20mm
    const holeTop = pr.top + 24*MM, holeL = pr.left + pr.width/2 - 20*MM, holeR = pr.left + pr.width/2 + 20*MM;
    let minTop = 1e9, cellIssues = 0;
    pg.querySelectorAll('img,span,div').forEach(el => {
      if (!el.offsetParent && el.tagName !== 'BODY') return;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) return;
      if (el.classList.contains('page')) return;
      if (r.top - pr.top < minTop) minTop = r.top - pr.top;
      if (r.top < holeTop && r.right > holeL && r.left < holeR) {
        out.issues.push(`p${i} 타공영역 침범: ${el.className||el.tagName} top=${((r.top-pr.top)/MM).toFixed(1)}mm`);
      }
    });
    // 이미지 로드 확인
    pg.querySelectorAll('img').forEach(im => {
      if (!im.complete || im.naturalWidth === 0) out.issues.push(`p${i} 이미지 로드 실패: ${im.getAttribute('src')}`);
    });
    // 블록 사이 겹침
    const pairs = [['.num', '.dow'], ['.dow', '.grid'], ['.grid', '.foot'], ['.brand', '.mast']];
    pairs.forEach(([a, b]) => {
      const A = pg.querySelector(a), B = pg.querySelector(b);
      if (!A || !B) return;
      const ra = A.getBoundingClientRect(), rb = B.getBoundingClientRect();
      if (ra.bottom > rb.top + 0.5) out.issues.push(`p${i} ${a}(${ra.bottom.toFixed(0)}) 가 ${b}(${rb.top.toFixed(0)}) 와 겹침`);
    });
    // 표지: 연도와 제목
    const cy = pg.querySelector('.cyear'), ct = pg.querySelector('.ctitle'), cp = pg.querySelector('.cpeople'), cf = pg.querySelector('.foot');
    if (cy && ct) {
      if (cy.getBoundingClientRect().bottom > ct.getBoundingClientRect().top + 0.5) out.issues.push(`p${i} 연도/제목 겹침`);
      if (cp.getBoundingClientRect().bottom > cf.getBoundingClientRect().top) out.issues.push(`p${i} 인물영역/푸터 겹침`);
    }
    // 생일 칸 안에서 person 블록이 넘치는지
    pg.querySelectorAll('.c.bd').forEach(c => {
      const cr = c.getBoundingClientRect();
      const per = c.querySelector('.person');
      const fw = c.querySelector('.fw'), hb = c.querySelector('.hb');
      const hbr = hb.getBoundingClientRect(), fwr = fw.getBoundingClientRect();
      if (hbr.bottom > cr.bottom - 0.5) { out.issues.push(`p${i} 생일칸 하단 넘침 ${Math.round(hbr.bottom-cr.bottom)}px`); cellIssues++; }
      const nr = c.querySelector('.n').getBoundingClientRect();
      if (fwr.top < nr.bottom + 1) { out.issues.push(`p${i} 생일칸 날짜숫자와 얼굴 겹침`); cellIssues++; }
      if (hbr.width > cr.width) { out.issues.push(`p${i} HAPPY BIRTHDAY 가로 넘침`); cellIssues++; }
    });
    out.metrics.push({page: i, minTopMM: +(minTop/MM).toFixed(1), cellIssues});
  });
  out.docH = document.body.scrollHeight;
  return out;
}"""

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=EXE)
    pg = b.new_page(viewport={"width": W_PX, "height": H_PX}, device_scale_factor=3)
    pg.goto(URL)
    pg.wait_for_timeout(700)
    pg.evaluate("document.fonts.ready")
    pg.wait_for_timeout(700)

    info = pg.evaluate(CHECK_JS)
    print("pages:", info["pages"], "docH:", info["docH"])
    for m in info["metrics"]:
        print("  page", m["page"], "minTop", m["minTopMM"], "mm")
    print("issues:", info["issues"] if info["issues"] else "없음")

    # ① PDF
    pg.pdf(path=PDF, width="301mm", height="424mm", print_background=True,
           margin={"top": "0", "bottom": "0", "left": "0", "right": "0"},
           prefer_css_page_size=True, scale=1)
    print("pdf", PDF, f"{os.path.getsize(PDF)/1e6:.2f}MB")

    # ② 페이지별 고해상도 PNG (3x = 약 290dpi)
    os.makedirs(os.path.join(BASE, "pages"), exist_ok=True)
    paths = []
    labels = ["cover"] + [f"{m:02d}" for m in range(1, 13)]
    for i, lab in enumerate(labels):
        el = pg.locator(".page").nth(i)
        f = os.path.join(BASE, "pages", f"page-{i:02d}.png")
        el.screenshot(path=f, animations="disabled")
        im = Image.open(f)
        dpi = round(im.width / (301 / 25.4), 1)
        im.save(f, dpi=(dpi, dpi), optimize=True)
        paths.append(f)
        print("  png", lab, im.size, f"{os.path.getsize(f)/1e6:.2f}MB")
    b.close()

# ③ 몽타주 (5열 × 3행)
CW = 560
GAP, M, CAP = 26, 50, 30
TW = [Image.open(f).convert("RGB") for f in paths]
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
titles = ["COVER"] + [f"2027 · {m:02d}" for m in range(1, 13)]
for i, im in enumerate(TW):
    r, c = divmod(i, cols)
    x = M + c * (CW + GAP)
    y = M + r * (TH + CAP + GAP)
    canvas.paste(im.resize((CW, TH), Image.LANCZOS), (x, y))
    d.rectangle([x - 1, y - 1, x + CW, y + TH], outline="#D6C9B6")
    d.text((x + 2, y + TH + 6), titles[i], font=ft, fill="#6B5748")
canvas.save(os.path.join(BASE, "preview-all-13pages.png"), optimize=True)
print("montage", canvas.size)
