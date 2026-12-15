# -*- coding: utf-8 -*-
"""생일 없는 1~12월 페이지를 실사 마루 바닥 사진(1월 실물)에 합성.

방식(직전 검증본 그대로):
  SIFT + RANSAC 호모그래피로 인쇄 페이지 → 실사 사진 평면을 맞추고,
  실사 사진 자체의 잉크(국소 배경 대비 어두운 픽셀) + p1_warped 잉크 마스크를 합쳐
  cv2.inpaint(..., cv2.INPAINT_TELEA)로 빈 종이(clean_paper)를 만든 뒤,
  월별 페이지를 잉크 대비 1.0 - 0.88*(1-ratio) 로 곱하기 합성한다.
  상단 타공 구멍 영역은 원본 그대로 둔다.
"""
import os

import cv2
import numpy as np

BASE = "/workspace"
CAL = os.path.join(BASE, "work/deardoran-poster/a3-calendar-2027")
REAL_JAN = os.path.join(BASE, "downloads/_tmp_real_jan_rot.jpg")
REAL_DEC_SRC = os.path.join(BASE, "attachments/2026-12-11/1000198698-be6b6fa8b16b47a7a0d5dbe9890d7c9d.jpg")
OUTDIR = os.path.join(BASE, "downloads/deardoran-calendar-blank")
DEC_OUT = os.path.join(BASE, "downloads/deardoran-calendar-dec-real-alias.jpg")

B = 23          # 2mm 재단 여백 (3414px / 301mm ≈ 11.34px/mm)
MATCH_W = 1400.0
BG_BGR = np.array([236, 245, 250], dtype=np.float32)   # 페이지 용지색(#FAF5EC) BGR
CONTRAST = 0.88


def load_page(path):
    im = cv2.imread(path)
    if im is None:
        raise FileNotFoundError(path)
    return im[B:-B, B:-B]


def fit_homography(ref_page, real):
    ph, pw = ref_page.shape[:2]
    s = MATCH_W / pw
    small = cv2.resize(ref_page, (int(pw * s), int(ph * s)), interpolation=cv2.INTER_AREA)
    sift = cv2.SIFT_create(nfeatures=6000)
    kp_a, des_a = sift.detectAndCompute(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), None)
    kp_b, des_b = sift.detectAndCompute(cv2.cvtColor(real, cv2.COLOR_BGR2GRAY), None)
    bf = cv2.BFMatcher()
    good = [m for m, n in bf.knnMatch(des_a, des_b, k=2) if m.distance < 0.7 * n.distance]
    if len(good) < 12:
        raise RuntimeError(f"매칭 부족: {len(good)}")
    src = np.float32([kp_a[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kp_b[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    H, _ = cv2.findHomography(src, dst, cv2.RANSAC, 3.0)
    print(f"  SIFT good matches={len(good)}")
    return H, small.shape[:2]


def warp_to_real(page_trimmed, H, real, small_shape):
    s = MATCH_W / page_trimmed.shape[1]
    small = cv2.resize(page_trimmed, (int(page_trimmed.shape[1] * s), int(page_trimmed.shape[0] * s)),
                       interpolation=cv2.INTER_AREA)
    h, w = small_shape
    if small.shape[:2] != (h, w):          # 페이지별 스크린샷 높이가 ±3px 다를 수 있어 기준 크기로 맞춘다
        small = cv2.resize(small, (w, h), interpolation=cv2.INTER_AREA)
    warped = cv2.warpPerspective(small, H, (real.shape[1], real.shape[0]), borderValue=(255, 255, 255))
    paper = cv2.warpPerspective(np.full((h, w), 255, np.uint8), H, (real.shape[1], real.shape[0])) > 128
    hole_src = np.zeros((h, w), np.uint8)
    cv2.circle(hole_src, (w // 2, int(h * 0.028)), 30, 255, -1)
    hole = cv2.warpPerspective(hole_src, H, (real.shape[1], real.shape[0])) > 128
    return warped, paper, hole


def clean_paper(real, ink_pages, paper_inner, hole, radius=7):
    """실사 사진에서 잉크를 모두 지운 빈 종이 (TELEA 인페인팅)."""
    gray = cv2.cvtColor(real, cv2.COLOR_BGR2GRAY).astype(np.float32)
    local_bg = cv2.medianBlur(real, 45).astype(np.float32)
    local_bg_gray = cv2.cvtColor(local_bg.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
    ink_real = ((local_bg_gray - gray) > 4.0) & paper_inner & (~hole)
    ink = ink_real
    for w in ink_pages:
        ink = ink | ((np.max(np.abs(w.astype(np.float32) - BG_BGR), axis=2) > 8) & paper_inner)
    ink = cv2.dilate(ink.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    mask = (ink & paper_inner & (~hole)).astype(np.uint8) * 255
    clean = cv2.inpaint(real, mask, radius, cv2.INPAINT_TELEA).astype(np.float32)
    rng = np.random.default_rng(42)
    grain = rng.normal(0, 1.2, clean.shape).astype(np.float32)
    m = mask > 0
    clean[m] = clean[m] + grain[m]
    return clean, mask


def composite(real, clean, warped, paper_mask, hole):
    ratio = np.clip(warped.astype(np.float32) / BG_BGR, 0.0, 1.0)
    ratio = 1.0 - CONTRAST * (1.0 - ratio)
    out = real.astype(np.float32).copy()
    apply_m = paper_mask & (~hole)
    out[apply_m] = (clean * ratio)[apply_m]
    return np.clip(out, 0, 255).astype(np.uint8)


def artifact_report(img, paper_mask, hole, label):
    """종이 안(타공 제외)에서 아주 어두운 덩어리가 남았는지 수치 확인."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    inner = cv2.erode((paper_mask & (~hole)).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    dark = (gray < 70) & inner
    n = int(dark.sum())
    # 잉크가 있어야 할 곳(글자) 외의 어두운 픽셀인지 대략 판단: 3x3 팽창 후 덩어리 크기
    nlab, _, stats, _ = cv2.connectedComponentsWithStats(dark.astype(np.uint8), 8)
    big = [tuple(s) for s in stats[1:] if s[4] >= 40]
    print(f"  [{label}] dark<70 px={n}  clusters>=40px={len(big)}")
    return n, big


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    real = cv2.imread(REAL_JAN)
    if real is None:
        raise FileNotFoundError(REAL_JAN)
    print("base real:", real.shape)

    ref = load_page(os.path.join(CAL, "pages_blank/page-01.png"))
    H, small_shape = fit_homography(ref, real)
    _, paper, hole = warp_to_real(ref, H, real, small_shape)
    paper_mask = paper
    paper_inner = cv2.erode(paper_mask.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0

    p1_warped = cv2.warpPerspective(
        cv2.resize(ref, (small_shape[1], small_shape[0]), interpolation=cv2.INTER_AREA),
        H, (real.shape[1], real.shape[0]), borderValue=(255, 255, 255))

    clean, mask = clean_paper(real, [p1_warped], paper_inner, hole)
    print("  inpainted px:", int((mask > 0).sum()))
    artifact_report(np.clip(clean, 0, 255).astype(np.uint8), paper_mask, hole, "clean-paper")

    stats = {}
    for m in range(1, 13):
        page = load_page(os.path.join(CAL, f"pages_blank/page-{m:02d}.png"))
        warped, _, _ = warp_to_real(page, H, real, small_shape)
        out = composite(real, clean, warped, paper_mask, hole)
        f = os.path.join(OUTDIR, f"deardoran-calendar-2027-{m:02d}.jpg")
        cv2.imwrite(f, out, [cv2.IMWRITE_JPEG_QUALITY, 95])
        print("   saved", f, os.path.getsize(f) // 1024, "KB")

    # ── 12월 가명 예시 (사용자가 직접 찍은 12월 실사, 180도 회전) ──────────
    dec = cv2.imread(REAL_DEC_SRC)
    dec = cv2.rotate(dec, cv2.ROTATE_180)
    ref12 = load_page(os.path.join(CAL, "pages/page-12.png"))
    H2, sh2 = fit_homography(ref12, dec)
    _, paper2, hole2 = warp_to_real(ref12, H2, dec, sh2)
    inner2 = cv2.erode(paper2.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    p12_warped = cv2.warpPerspective(
        cv2.resize(ref12, (sh2[1], sh2[0]), interpolation=cv2.INTER_AREA),
        H2, (dec.shape[1], dec.shape[0]), borderValue=(255, 255, 255))
    clean2, mask2 = clean_paper(dec, [p12_warped], inner2, hole2)
    artifact_report(np.clip(clean2, 0, 255).astype(np.uint8), paper2, hole2, "clean-paper-dec")
    alias_page = load_page(os.path.join(CAL, "pages_blank/page-dec-alias.png"))
    warped2, _, _ = warp_to_real(alias_page, H2, dec, sh2)
    out2 = composite(dec, clean2, warped2, paper2, hole2)
    cv2.imwrite(DEC_OUT, out2, [cv2.IMWRITE_JPEG_QUALITY, 95])
    print("   saved", DEC_OUT, os.path.getsize(DEC_OUT) // 1024, "KB")



if __name__ == "__main__":
    main()
