/* 디어도란 편집기 — 사진 속 얼굴을 찾아 사진틀에 자동으로 맞춥니다 (카드·달력 공용).

   - 얼굴 찾기: MediaPipe Face Detector (assets/vendor/mediapipe, Apache-2.0). 고객 기기 안에서만 돌고,
     사진을 어디에도 보내지 않습니다. 처음 사진을 올릴 때 한 번 불러옵니다 (약 4MB, 이후 브라우저 캐시).
   - 못 불러오거나(오래된 기기 등) 얼굴을 못 찾으면 지금처럼 가운데 맞춤 + 손으로 조절.
   - 결과는 편집기 기존 값(zoom, x, y)으로만 돌려줍니다. 인쇄 생성기(dd/cards, dd/calendar)의
     맞춤 식은 그대로라 미리보기 = 인쇄가 유지됩니다.

   맞춤 식 (편집기 layoutPhoto / layoutCircle 과 같음)
     틀 크기 (Wf, Hf), 사진 (W, H):  base = max(Wf/W, Hf/H),  scale = base·zoom
     사진 중심 = 틀 중심 + (x·Wf, y·Hf)  →  틀 가운데에 오는 사진 지점 = (W/2 − x·Wf/scale, H/2 − y·Hf/scale)
*/
(function () {
  "use strict";

  const VENDOR = "assets/vendor/mediapipe/";
  const MIN_SCORE = 0.35;     // 이보다 낮으면 버림. 아기 얼굴은 0.4 안팎으로 낮게 나와 여유를 둠 (뒷머리 오인식도 0.4~0.5 — "다른 얼굴로"로 넘김)
  const SURE_SCORE = 0.6;
  const MAX_ZOOM = 8;         // 편집기 확대 슬라이더 상한과 같게 (단체사진 속 작은 얼굴용). 실제 상한은 보통 해상도(150dpi)에서 먼저 걸림     // 기본 얼굴은 이 이상 중에서 가장 큰 얼굴
  let detectorPromise = null;

  function loadDetector() {
    if (detectorPromise) return detectorPromise;
    detectorPromise = (async () => {
      const base = new URL(VENDOR, document.baseURI).href;
      const vision = await import(base + "vision_bundle.mjs");
      const fileset = {
        wasmLoaderPath: base + "wasm/vision_wasm_internal.js",
        wasmBinaryPath: base + "wasm/vision_wasm_internal.wasm",
      };
      return vision.FaceDetector.createFromOptions(fileset, {
        baseOptions: { modelAssetPath: base + "blaze_face_full_range.tflite", delegate: "CPU" },
        runningMode: "IMAGE",
        minDetectionConfidence: MIN_SCORE,
      });
    })();
    detectorPromise.catch(() => { detectorPromise = null; });
    return detectorPromise;
  }

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("image"));
      img.src = src;
    });
  }

  function withTimeout(p, ms) {
    return Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error("timeout")), ms))]);
  }

  /* 사진의 흔들림 정도 (라플라시안 분산, 긴 변 800px 기준). 낮을수록 흐림. */
  function sharpness(img) {
    const W = img.naturalWidth, H = img.naturalHeight;
    const s = Math.min(1, 800 / Math.max(W, H));
    const w = Math.max(3, Math.round(W * s)), h = Math.max(3, Math.round(H * s));
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    if (!ctx) return null;
    ctx.drawImage(img, 0, 0, w, h);
    const d = ctx.getImageData(0, 0, w, h).data;
    const g = new Float32Array(w * h);
    for (let i = 0; i < w * h; i++) g[i] = 0.299 * d[i * 4] + 0.587 * d[i * 4 + 1] + 0.114 * d[i * 4 + 2];
    let sum = 0, sum2 = 0, n = 0;
    for (let y = 1; y < h - 1; y++) {
      for (let x = 1; x < w - 1; x++) {
        const i = y * w + x;
        const v = 4 * g[i] - g[i - 1] - g[i + 1] - g[i - w] - g[i + w];
        sum += v; sum2 += v * v; n++;
      }
    }
    c.width = 0; c.height = 0;
    if (!n) return null;
    const m = sum / n;
    return sum2 / n - m * m;
  }

  /* 얼굴 찾기 → { ok, faces:[{x,y,w,h,score}] (outW 기준 px, 왼쪽부터), pick, sharp }
     src: 이미지 URL 또는 Blob. 작은 얼굴(단체사진 속 아기)을 놓치지 않게 인쇄용 파일(긴 변 ≤2400)로 찾고,
     좌표는 outW(편집기 미리보기 가로 px)에 맞춰 돌려준다. */
  async function detect(src, outW) {
    let img, url = null;
    try {
      if (src instanceof Blob) { url = URL.createObjectURL(src); img = await loadImage(url); }
      else img = await loadImage(src);
    } catch {
      if (url) URL.revokeObjectURL(url);
      // 인쇄용 파일을 이 브라우저가 못 여는 경우(원본 그대로 둔 HEIC 등)는 부른 쪽이 미리보기로 다시 시도
      return { ok: false, err: "image", faces: [], pick: -1, sharp: null };
    }
    const k = outW ? outW / img.naturalWidth : 1;
    let sharp = null;
    try { sharp = sharpness(img); } catch { sharp = null; }
    let faces = [];
    try {
      const det = await withTimeout(loadDetector(), 30000);
      const r = det.detect(img);
      faces = (r.detections || []).map((d) => ({
        x: d.boundingBox.originX * k, y: d.boundingBox.originY * k, w: d.boundingBox.width * k, h: d.boundingBox.height * k,
        score: d.categories && d.categories[0] ? d.categories[0].score : 0,
      })).filter((f) => f.score >= MIN_SCORE && f.w > 4 && f.h > 4);
    } catch (e) {
      return { ok: false, faces: [], pick: -1, sharp };
    } finally {
      if (url) URL.revokeObjectURL(url);
    }
    faces = dedupe(faces);
    faces.sort((a, b) => (a.x + a.w / 2) - (b.x + b.w / 2));
    return { ok: true, faces, pick: pickDefault(faces), sharp };
  }

  /* 한 얼굴이 두 번 잡히는 경우(상자가 많이 겹침) 점수 높은 쪽만 남김 */
  function dedupe(faces) {
    const keep = [];
    faces.slice().sort((a, b) => b.score - a.score).forEach((f) => {
      const dup = keep.some((k) => {
        const ix = Math.max(0, Math.min(f.x + f.w, k.x + k.w) - Math.max(f.x, k.x));
        const iy = Math.max(0, Math.min(f.y + f.h, k.y + k.h) - Math.max(f.y, k.y));
        return ix * iy > 0.3 * Math.min(f.w * f.h, k.w * k.h);
      });
      if (!dup) keep.push(f);
    });
    return keep;
  }

  function pickDefault(faces) {
    if (!faces.length) return -1;
    let best = -1, area = -1;
    faces.forEach((f, i) => { if (f.score >= SURE_SCORE && f.w * f.h > area) { best = i; area = f.w * f.h; } });
    if (best >= 0) return best;
    faces.forEach((f, i) => { if (best < 0 || f.score > faces[best].score) best = i; });
    return best;
  }

  /* 얼굴 하나를 틀에 맞춘 zoom/x/y.
     opts: imgW, imgH (얼굴 좌표와 같은 단위의 사진 크기), aspect (틀 가로/세로),
           faceFrac (얼굴 폭 / 틀 폭, 기본), maxFrac (옆 얼굴을 피하려 확대할 때 상한), centerY (얼굴 중심 높이 / 틀 높이),
           minFramePx (틀 가로에 들어가야 하는 최소 원본 px — 인쇄가 너무 흐려지지 않게 확대를 멈춤), pxScale (얼굴 좌표 → 인쇄 파일 px 배율) */
  function fit(face, others, o) {
    const W = o.imgW, H = o.imgH, a = o.aspect;
    const cxFace = face.x + face.w / 2, cyFace = face.y + face.h / 2;
    let frac = o.faceFrac;
    // 옆 사람 얼굴(가운데 30%)이 틀 가로 범위에 들어오면 조금씩 확대
    const minCw = o.minFramePx && o.pxScale ? o.minFramePx / o.pxScale : 0;
    while (frac < o.maxFrac) {
      const cw = face.w / frac;
      const l = cxFace - cw / 2, r = cxFace + cw / 2;
      const hit = others.some((q) => q.x + q.w * 0.35 < r && q.x + q.w * 0.65 > l);
      if (!hit) break;
      if (face.w / (frac + 0.02) < minCw) break;   // 더 확대하면 인쇄가 너무 흐려짐
      frac += 0.02;
    }
    let cw = face.w / frac;
    if (minCw && cw < minCw) cw = minCw;         // 기본 크기로도 너무 흐려지면 덜 확대 (사진이 작을 때)
    let ch = cw / a;
    if (cw > W) { cw = W; ch = cw / a; }
    if (ch > H) { ch = H; cw = ch * a; }
    // 틀이 사진을 덮는 최소 크기(zoom 1)보다 크면 zoom 1
    const base = Math.max(a / W, 1 / H);        // Wf=a, Hf=1 로 둔 cover 배율
    let scale = a / cw;
    let zoom = scale / base;
    if (zoom < 1) { zoom = 1; scale = base; cw = a / scale; ch = 1 / scale; }
    zoom = Math.min(zoom, MAX_ZOOM);             // 편집기 슬라이더 상한 (800%)
    scale = base * zoom; cw = a / scale; ch = 1 / scale;
    let cx = cxFace, cy = cyFace + (0.5 - o.centerY) * ch;
    cx = Math.min(Math.max(cx, cw / 2), W - cw / 2);
    cy = Math.min(Math.max(cy, ch / 2), H - ch / 2);
    const x = (W / 2 - cx) * scale / a;
    const y = (H / 2 - cy) * scale / 1;
    return { zoom: round4(zoom), x: round4(x), y: round4(y), frac };
  }

  function round4(v) { return Math.round(v * 10000) / 10000; }

  /* 지금 zoom 에서 틀 가로에 들어가는 인쇄 파일 px (해상도 안내용) */
  function framePx(p, aspect) {
    if (!p || !p.imgW || !p.imgH) return 0;
    const base = Math.max(aspect / p.imgW, 1 / p.imgH);
    const cwPreview = aspect / (base * Math.max(1, p.zoom || 1));
    const pw = p.printW || p.originalW || p.imgW;
    return cwPreview * pw / p.imgW;
  }

  window.DDFace = { detect, fit, framePx, pickDefault, preload: () => loadDetector().catch(() => null) };
})();
