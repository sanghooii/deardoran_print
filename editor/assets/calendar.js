/* Dear Doran 생일 달력 편집기 — 카드 편집기(app.js)와 같은 사이트·같은 Apps Script 저장.

   단계: 1 달력 정보(시작월·표지 문구) → 2 사람·사진 → 3 확인·제출 → 완료(주문번호).
   인쇄 PDF 는 저장소 dd/calendar.py 가 '달력주문.json' + 사진으로 만든다. 여기 규칙은 그쪽과 같아야 한다:
   - 최대 30명, 표지 사진 합계 최대 30장, 같은 날 최대 4명, 생일 필수.
   - 첫 사진 = 대표 사진(월 칸). 표지에는 모든 사진이 이름·날짜와 함께 들어간다.
   - 음력은 평달 기준, 그 해 그 달에 30일이 없으면 29일 (LUNAR_TABLE = tools/make_lunar_table.py).
   - 사진 맞춤(zoom, x, y)은 정사각 틀 기준: base = max(S/w, S/h), scale = base·zoom, 중심 = 틀 중심 + (x·S, y·S).

   휴대폰 메모리 대책은 카드 편집기와 같다: 미리보기 1536px blob URL, 인쇄 파일 긴 변 2400px JPEG 0.90,
   제출은 사진 1장씩. 글은 localStorage, 사진은 IndexedDB 에 임시저장해 새로고침해도 되살린다.
   입력 중에는 render() 를 부르지 않는다 (모바일 한글 IME 끊김 방지). */

"use strict";

const SUBMIT_URL = "https://script.google.com/macros/s/AKfycbx4ShIOWXIq0sndVlXaijAbLqItcbLbuet5b9GKszOYX7Akinl7Z4JIqKKXbtdnsuss/exec";

const START_OPTIONS = [   // 스마트스토어 옵션과 같은 4가지 (2026-12-15 결정)
  { id: "2027-01", label: "27.01 ~ 27.12" },
  { id: "2027-02", label: "27.02 ~ 28.01" },
  { id: "2027-03", label: "27.03 ~ 28.02" },
  { id: "2027-04", label: "27.04 ~ 28.03" },
];
const MAX_PEOPLE = 30;
const MAX_PHOTOS = 30;
const MAX_SAME_DAY = 4;
const LIMIT = { group: 10, subtitle: 26, line: 26, name: 8 };
const DEFAULT_GROUP = "우리 가족";
const DEFAULT_LINE = "한 사람 한 사람, 잊지 않고 싶은 날";
const COUNT_KR = ["", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열",
  "열한", "열두", "열세", "열네", "열다섯", "열여섯", "열일곱", "열여덟", "열아홉", "스무",
  "스물한", "스물두", "스물세", "스물네", "스물다섯", "스물여섯", "스물일곱", "스물여덟", "스물아홉", "서른"];
const MONTH_EN = ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"];

/* [예시로 채워보기] 전용 — 모두 가상의 이름입니다 (실제 고객·가족 이름을 넣지 않는다). */
const SAMPLE = {
  group: "", subtitle: "", line: "",
  people: [
    ["한봄", "19580412", "음"], ["윤여름", "19610820", "양"], ["한가을", "19870915", "양"],
    ["서겨울", "19891203", "양"], ["한새벽", "20190107", "양"], ["한노을", "20230730", "음"],
  ],
};

let uidSeq = 1;
let state = blankState();
let step = 1;
let current = 0;        // 지금 편집 중인 사람
let curPhoto = 0;       // 그 사람의 몇 번째 사진을 맞추는 중인지
let showErrors = false;
let confirmed = false;
let consent = false;
let submitting = false, submitError = "", submitProgress = "", submitTotal = 0, submitDone = 0;
let loadingPhoto = false;
let done = null;

const app = document.getElementById("app");
const stepsNav = document.getElementById("steps");
const toastEl = document.getElementById("toast");
let toastTimer = null;

function blankState() { return { start: "", group: "", subtitle: "", line: "", people: [newPerson()] }; }
function newPerson(name = "", birthInput = "", cal = "양") {
  const p = { uid: `p${Date.now().toString(36)}${(uidSeq++).toString(36)}`, name, birthInput, cal, birth: "", photos: [] };
  p.birth = parseBirth(p).iso || "";
  return p;
}

/* ---------- 작은 도구 ---------- */
function esc(s) { return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
function toast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2600);
}
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const pad2 = (n) => String(n).padStart(2, "0");
function isoOf(y, m, d) { return `${y}-${pad2(m)}-${pad2(d)}`; }
function addDays(iso, n) {
  const [y, m, d] = iso.split("-").map(Number);
  const t = new Date(Date.UTC(y, m - 1, d + n));
  return isoOf(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate());
}
function isLeap(y) { return (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0; }
function daysIn(y, m) { return new Date(Date.UTC(y, m, 0)).getUTCDate(); }
function dot(iso) { const [y, m, d] = iso.split("-"); return `${y}.${m}.${d}`; }
function mmdd(iso) { const [, m, d] = iso.split("-"); return `${m}.${d}`; }
function weekdayKr(iso) { const [y, m, d] = iso.split("-").map(Number); return "일월화수목금토"[new Date(Date.UTC(y, m - 1, d)).getUTCDay()]; }
function clip(s, n) { return Array.from(String(s || "")).slice(0, n).join(""); }
function clean(s) { return String(s || "").replace(/\s+/g, " ").trim(); }

/* ---------- 생일 ---------- */
function digitsOf(s) { return String(s || "").replace(/\D/g, "").slice(0, 8); }
function formatDigits(d) {
  if (d.length <= 4) return d;
  if (d.length <= 6) return `${d.slice(0, 4)}.${d.slice(4)}`;
  return `${d.slice(0, 4)}.${d.slice(4, 6)}.${d.slice(6)}`;
}
function parseBirth(p) {
  const d = digitsOf(p.birthInput);
  if (d.length < 8) return { ok: false, partial: true };
  const y = +d.slice(0, 4), m = +d.slice(4, 6), dd = +d.slice(6, 8);
  if (!(y >= 1900 && y <= 2100) || !(m >= 1 && m <= 12)) return { ok: false };
  if (p.cal === "음") {
    if (!(dd >= 1 && dd <= 30)) return { ok: false };
  } else if (!(dd >= 1 && dd <= daysIn(y, m))) return { ok: false };
  return { ok: true, iso: isoOf(y, m, dd), y, m, d: dd };
}

function spanMonths(start) {
  if (!start) return [];
  let [y, m] = start.split("-").map(Number);
  const out = [];
  for (let i = 0; i < 12; i++) { out.push([y, m]); if (m === 12) { y += 1; m = 1; } else m += 1; }
  return out;
}

/* 기간 안의 생일 — dd/calendar.py birthdays_in_span 과 같은 규칙. */
function birthdaysInSpan(p, start) {
  const b = parseBirth(p);
  const months = spanMonths(start);
  if (!b.ok || !months.length) return [];
  const first = isoOf(months[0][0], months[0][1], 1);
  const [ly, lm] = months[11];
  const last = isoOf(ly, lm, daysIn(ly, lm));
  const out = [];
  if (p.cal !== "음") {
    months.forEach(([y, m]) => {
      if (m !== b.m) return;
      let day = b.d, note = "";
      if (m === 2 && day === 29 && !isLeap(y)) { day = 28; note = `${y}년은 2월 29일이 없어 28일 칸에 넣어요`; }
      out.push({ date: isoOf(y, m, day), note, lunar: null });
    });
  } else {
    for (let yy = months[0][0] - 1; yy <= months[11][0]; yy++) {
      const row = LUNAR_TABLE[String(yy)];
      if (!row) return [{ date: "", note: "음력 환산표에 없는 해예요", lunar: null, unknown: true }];
      const [d1, len] = row[b.m - 1];
      let used = b.d, note = "";
      if (used > len) { used = len; note = `${yy}년 음력 ${b.m}월은 29일까지라 29일로 표시해요`; }
      const date = addDays(d1, used - 1);
      if (date >= first && date <= last) out.push({ date, note, lunar: [b.m, used] });
    }
    if (out.length === 2) out.forEach((o) => { o.note = (o.note ? o.note + " · " : "") + "이 기간에 음력 생일이 두 번 들어 있어 두 번 모두 표시해요"; });
  }
  return out;
}

/* ---------- 사람 상태 ---------- */
function isEmpty(p) { return !clean(p.name) && !digitsOf(p.birthInput) && !p.photos.length; }
function personProblems(p) {
  const out = [];
  if (!clean(p.name)) out.push("이름");
  if (!parseBirth(p).ok) out.push("생일");
  if (!p.photos.length) out.push("사진");
  return out;
}
function activePeople() { return state.people.filter((p) => !isEmpty(p)); }
function photoCount() { return state.people.reduce((n, p) => n + p.photos.length, 0); }
function allBirthdays() {
  const out = [];
  activePeople().forEach((p) => {
    if (!parseBirth(p).ok) return;
    birthdaysInSpan(p, state.start).forEach((b) => out.push({ ...b, p }));
  });
  return out.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : clean(a.p.name) < clean(b.p.name) ? -1 : 1));
}
function crowdedDays() {
  const by = {};
  allBirthdays().forEach((b) => { if (b.date) (by[b.date] = by[b.date] || []).push(clean(b.p.name) || "이름 없음"); });
  return Object.entries(by).filter(([, names]) => names.length > MAX_SAME_DAY);
}
function groupName() { return clean(state.group) || DEFAULT_GROUP; }
function subtitleText() {
  const n = allBirthdays().length;
  return clean(state.subtitle) || `${groupName()}의 열두 달, ${COUNT_KR[n] || n} 번의 생일`;
}
function lineText() { return clean(state.line) || DEFAULT_LINE; }
function yearText() {
  const ms = spanMonths(state.start || START_OPTIONS[0].id);
  return ms[0][0] === ms[11][0] ? `${ms[0][0]}` : `${ms[0][0]}–${ms[11][0]}`;
}
function startLabel() { const o = START_OPTIONS.find((s) => s.id === state.start); return o ? o.label : ""; }

/* ---------- 임시저장 ---------- */
const DRAFT_KEY = "dd_cal_draft_v1";
const PHOTO_DB = "dd_cal_photos_v1";
const PHOTO_STORE = "photos";
let draftTimer = null;

function saveDraftNow() {
  const d = {
    v: 1, savedAt: Date.now(), step: step === 4 ? 1 : step, current,
    start: state.start, group: state.group, subtitle: state.subtitle, line: state.line,
    people: state.people.map((p) => ({ uid: p.uid, name: p.name, birthInput: p.birthInput, cal: p.cal,
      photos: p.photos.map((ph) => ({ pid: ph.pid, zoom: ph.zoom, x: ph.x, y: ph.y })) })),
  };
  try { localStorage.setItem(DRAFT_KEY, JSON.stringify(d)); } catch { /* 사생활 보호 모드·쿼터 초과 */ }
}
function scheduleDraftSave() { clearTimeout(draftTimer); draftTimer = setTimeout(saveDraftNow, 500); }
function clearDraft() {
  clearTimeout(draftTimer);
  try { localStorage.removeItem(DRAFT_KEY); } catch { /* 무시 */ }
  void idbRun("readwrite", (s) => s.clear());
}

let photoDbPromise = null;
function openPhotoDb() {
  if (photoDbPromise) return photoDbPromise;
  photoDbPromise = new Promise((resolve) => {
    let req = null;
    try { req = indexedDB.open(PHOTO_DB, 1); } catch { resolve(null); return; }
    req.onupgradeneeded = () => {
      const db = req.result;
      if (db && !db.objectStoreNames.contains(PHOTO_STORE)) db.createObjectStore(PHOTO_STORE, { keyPath: "pid" });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve(null);
    req.onblocked = () => resolve(null);
  });
  return photoDbPromise;
}
function idbRun(mode, fn) {
  return openPhotoDb().then((db) => new Promise((resolve) => {
    if (!db) { resolve(false); return; }
    let tx = null;
    try { tx = db.transaction(PHOTO_STORE, mode); } catch { resolve(false); return; }
    tx.oncomplete = () => resolve(true);
    tx.onerror = () => resolve(false);
    tx.onabort = () => resolve(false);
    try { fn(tx.objectStore(PHOTO_STORE)); } catch { resolve(false); }
  })).catch(() => false);
}
let quotaWarned = false;
function savePhotoToDraft(ph) {
  const rec = { pid: ph.pid, file: ph.file, imgW: ph.imgW, imgH: ph.imgH, originalW: ph.originalW, originalH: ph.originalH,
    printW: ph.printW, printH: ph.printH, reencoded: !!ph.reencoded, lowRes: !!ph.lowRes, mimeType: ph.mimeType };
  idbRun("readwrite", (s) => s.put(rec)).then((ok) => {
    if (ok || quotaWarned) return;
    quotaWarned = true;
    toast("사진 임시저장 공간이 부족해요. 사진은 제출 전까지 이 화면에 남아 있어요.");
  });
}
function deletePhotoFromDraft(pid) { idbRun("readwrite", (s) => s.delete(pid)); }

function restoreDraft() {
  let d = null;
  try { d = JSON.parse(localStorage.getItem(DRAFT_KEY) || "null"); } catch { d = null; }
  if (!d || !Array.isArray(d.people)) return Promise.resolve(false);
  const str = (v) => (typeof v === "string" ? v : "");
  state = {
    start: START_OPTIONS.some((o) => o.id === d.start) ? d.start : "",
    group: str(d.group), subtitle: str(d.subtitle), line: str(d.line),
    people: d.people.slice(0, MAX_PEOPLE).map((s) => {
      const p = newPerson(str(s.name), str(s.birthInput), s.cal === "음" ? "음" : "양");
      p.photos = (Array.isArray(s.photos) ? s.photos : []).map((q) => ({
        pid: str(q.pid), zoom: Number(q.zoom) > 0 ? Number(q.zoom) : 1,
        x: Number.isFinite(q.x) ? q.x : 0, y: Number.isFinite(q.y) ? q.y : 0, img: null }));
      return p;
    }),
  };
  if (!state.people.length) state.people = [newPerson()];
  current = Math.min(Math.max(0, d.current | 0), state.people.length - 1);
  step = [1, 2, 3].includes(d.step) ? d.step : 1;
  return openPhotoDb().then((db) => new Promise((resolve) => {
    if (!db) { resolve([]); return; }
    try {
      const req = db.transaction(PHOTO_STORE, "readonly").objectStore(PHOTO_STORE).getAll();
      req.onsuccess = () => resolve(Array.isArray(req.result) ? req.result : []);
      req.onerror = () => resolve([]);
    } catch { resolve([]); }
  })).then((rows) => {
    const by = {};
    rows.forEach((r) => { if (r && r.pid && r.file) by[r.pid] = r; });
    state.people.forEach((p) => {
      p.photos = p.photos.filter((ph) => by[ph.pid]).map((ph) => {
        const r = by[ph.pid];
        let url = null;
        try { url = URL.createObjectURL(r.file); } catch { url = null; }
        return { ...ph, img: url, imgW: r.imgW, imgH: r.imgH, file: r.file, mimeType: r.mimeType || "image/jpeg",
          originalW: r.originalW, originalH: r.originalH, printW: r.printW, printH: r.printH,
          reencoded: !!r.reencoded, lowRes: !!r.lowRes };
      });
    });
    return true;
  });
}

/* ---------- 사진 불러오기 (카드 편집기 loadPhoto 와 같은 방식) ---------- */
const PHOTO_BG = "#F1EAD9";
const MAX_PREVIEW_EDGE = 1536, MAX_PRINT_EDGE = 2400, PRINT_JPEG_QUALITY = 0.9, PREVIEW_JPEG_QUALITY = 0.82;
const KEEP_AS_IS_MAX_BYTES = 2 * 1024 * 1024, KEEP_AS_IS_TYPE = /^image\/(jpeg|png)$/;
const PHOTO_TYPE_ERROR = "사진 파일이 아니에요. JPG·PNG 사진을 골라 주세요.";
const HEIC_ERROR = "이 사진은 브라우저에서 열 수 없어요. 아이폰 HEIC 사진이면 사진 앱에서 'JPG로 복사'하거나, 설정 › 카메라 › 포맷을 '높은 호환성'으로 바꾸고 다시 올려 주세요.";
const DECODE_ERROR = "사진을 열지 못했어요. JPG 사진으로 다시 저장해 올려 주세요.";

function canvasToBlob(canvas, type, quality) {
  return new Promise((resolve) => {
    if (!canvas.toBlob) { resolve(null); return; }
    try { canvas.toBlob((b) => resolve(b), type, quality); } catch { resolve(null); }
  });
}
function drawScaled(img, sw, sh, scale) {
  const w = Math.max(1, Math.round(sw * scale)), h = Math.max(1, Math.round(sh * scale));
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const ctx = c.getContext("2d");
  if (!ctx) return null;
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.fillStyle = PHOTO_BG;
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(img, 0, 0, w, h);
  return { c, w, h };
}
function loadPhoto(file) {
  return new Promise((resolve, reject) => {
    if (!file) { reject(new Error(DECODE_ERROR)); return; }
    const type = (file.type || "").toLowerCase();
    if (type === "image/heic" || type === "image/heif") { reject(new Error(HEIC_ERROR)); return; }
    if (type && type.indexOf("image/") !== 0) { reject(new Error(PHOTO_TYPE_ERROR)); return; }
    let objectUrl = "";
    try { objectUrl = URL.createObjectURL(file); } catch { reject(new Error(DECODE_ERROR)); return; }
    const img = new Image();
    const release = () => { img.onload = null; img.onerror = null; try { img.src = ""; } catch { /* 무시 */ } try { URL.revokeObjectURL(objectUrl); } catch { /* 무시 */ } };
    img.onerror = () => { release(); reject(new Error(DECODE_ERROR)); };
    img.onload = async () => {
      try {
        const sw = img.naturalWidth || img.width, sh = img.naturalHeight || img.height;
        if (!sw || !sh) { release(); reject(new Error(DECODE_ERROR)); return; }
        const maxEdge = Math.max(sw, sh);
        const pv = drawScaled(img, sw, sh, Math.min(1, MAX_PREVIEW_EDGE / maxEdge));
        let previewSrc = null;
        if (pv) {
          const b = await canvasToBlob(pv.c, "image/jpeg", PREVIEW_JPEG_QUALITY);
          if (b) { try { previewSrc = URL.createObjectURL(b); } catch { previewSrc = null; } }
          pv.c.width = 0; pv.c.height = 0;
        }
        let printFile = file, printMime = file.type || "image/jpeg", printW = sw, printH = sh, reencoded = false;
        const keep = maxEdge <= MAX_PRINT_EDGE && file.size <= KEEP_AS_IS_MAX_BYTES && KEEP_AS_IS_TYPE.test(type);
        if (!keep) {
          const t = drawScaled(img, sw, sh, Math.min(1, MAX_PRINT_EDGE / maxEdge));
          if (t) {
            const b = await canvasToBlob(t.c, "image/jpeg", PRINT_JPEG_QUALITY);
            if (b && b.size > 1024) { printFile = b; printMime = "image/jpeg"; printW = t.w; printH = t.h; reencoded = true; }
            t.c.width = 0; t.c.height = 0;
          }
        }
        release();
        if (!previewSrc) { reject(new Error(DECODE_ERROR)); return; }
        resolve({ img: previewSrc, imgW: pv.w, imgH: pv.h, file: printFile, mimeType: printMime,
          originalW: sw, originalH: sh, printW, printH, reencoded, lowRes: Math.min(sw, sh) < 600 });
      } catch { release(); reject(new Error(DECODE_ERROR)); }
    };
    img.src = objectUrl;
  });
}
function releasePhoto(ph) { if (ph && ph.img && ph.img.startsWith("blob:")) { try { URL.revokeObjectURL(ph.img); } catch { /* 무시 */ } } }

/* ---------- 원형 틀에 사진 맞추기 (dd/calendar.py crop_square 와 같은 식) ---------- */
function layoutCircle(box, ph) {
  const img = box.querySelector("img");
  if (!img || !ph || !ph.imgW) return;
  const S = box.offsetWidth;   // 표지 미리보기는 transform 으로 줄어 있으므로 화면 크기가 아니라 레이아웃 크기로 계산
  if (!S) return;
  const scale = Math.max(S / ph.imgW, S / ph.imgH) * (ph.zoom || 1);
  img.style.width = `${ph.imgW * scale}px`;
  img.style.height = `${ph.imgH * scale}px`;
  img.style.transform = `translate(calc(-50% + ${ph.x * S}px), calc(-50% + ${ph.y * S}px))`;
}
function findPhoto(pid) {
  for (const p of state.people) for (const ph of p.photos) if (ph.pid === pid) return ph;
  return null;
}
function layoutAll() { document.querySelectorAll("[data-pid]").forEach((box) => layoutCircle(box, findPhoto(box.dataset.pid))); }
function circleHTML(ph, cls = "") {
  return `<div class="cc ${cls}" data-pid="${esc(ph.pid)}">${ph.img ? `<img src="${esc(ph.img)}" alt="" draggable="false">` : ""}</div>`;
}

/* ---------- 표지 배치 (dd/calendar.py cover_layout 과 같은 계산) ---------- */
function coverLayout(n) {
  const W = 265, TOP = 196, BOTTOM = 346, FW = 41, PER = 47;
  let best = null;
  for (let cols = 1; cols <= Math.min(Math.max(n, 1), 10); cols++) {
    const rows = Math.ceil(n / cols);
    const rgap = rows <= 2 ? 13 : rows === 3 ? 7 : 5;
    const per = Math.min(PER, (W - (cols - 1) * 4) / cols);
    let fw = Math.min(FW, per - 6);
    for (let i = 0; i < 3; i++) {
      const k = fw / FW;
      const label = (4.3 * 1.2 + 3 + 2.5 * 1.2 + 1.3) * Math.max(k, 0.7);
      fw = Math.min(FW, per - 6, (BOTTOM - TOP - (rows - 1) * rgap) / rows - label);
    }
    const key = [Math.round(fw * 100) / 100, -rows];
    if (!best || key[0] > best.key[0] || (key[0] === best.key[0] && key[1] > best.key[1])) best = { key, cols, rows, fw, per, rgap };
  }
  const cgap = best.cols > 1 ? Math.min(12, (W - best.cols * best.per) / (best.cols - 1)) : 0;
  return { ...best, cgap, k: Math.max(best.fw / FW, 0.7) };
}

function coverItems() {
  const bds = allBirthdays();
  const items = [];
  activePeople().forEach((p) => {
    const b = bds.find((x) => x.p === p && x.date);
    p.photos.forEach((ph) => items.push({ ph, name: clean(p.name), dt: b ? mmdd(b.date) : "" }));
  });
  return items;
}

/* 실제 인쇄 표지와 같은 mm 좌표로 그린 뒤 화면 폭에 맞춰 줄인다. */
function coverHTML() {
  const items = coverItems();
  const L = coverLayout(Math.max(items.length, 1));
  let grid = "";
  for (let r = 0; r < L.rows; r++) {
    const row = items.slice(r * L.cols, (r + 1) * L.cols);
    grid += `<div class="cv-row" style="gap:${L.cgap}mm">${row.map((it) => `
      <div class="cv-per" style="width:${L.per}mm">
        <div class="cv-fw" style="width:${L.fw}mm;height:${L.fw}mm">${circleHTML(it.ph, "cv-face")}</div>
        <span class="cv-nm" style="font-size:${(4.3 * L.k).toFixed(2)}mm;margin-top:${(3 * L.fw / 41).toFixed(2)}mm">${esc(it.name || "이름")}</span>
        <span class="cv-dt" style="font-size:${(2.5 * L.k).toFixed(2)}mm">${esc(it.dt || "MM.DD")}</span>
      </div>`).join("")}</div>`;
  }
  const yt = yearText();
  return `<div class="cover-scale"><div class="cover-page">
    <img class="cv-mark" src="assets/logo-top.png" alt="">
    <div class="cv-brand"><span class="en">DEAR DORAN</span><span class="kr">디어도란</span></div>
    <div class="cv-rule"></div>
    <div class="cv-year${yt.includes("–") ? " range" : ""}">${yt.replace("–", '<span class="dash">–</span>')}</div>
    <div class="cv-title">FAMILY BIRTHDAY CALENDAR</div>
    <div class="cv-kr">${esc(subtitleText())}</div>
    <div class="cv-people" style="gap:${L.rgap}mm">${items.length ? grid : '<div class="cv-empty">사진을 올리면 여기에 얼굴이 들어가요</div>'}</div>
    <div class="cv-line">${esc(lineText())}</div>
    <div class="cv-foot"><span>DEAR DORAN</span><span class="mid">${esc(yt)} ${esc(groupName())} 생일 달력</span><span>A3 · 13 SHEETS</span></div>
  </div></div>`;
}
function fitCovers() {
  document.querySelectorAll(".cover-scale").forEach((wrap) => {
    const page = wrap.querySelector(".cover-page");
    const k = wrap.clientWidth / page.offsetWidth;
    page.style.transform = `scale(${k})`;
    wrap.style.height = `${page.offsetHeight * k}px`;
  });
}

/* ---------- 화면 ---------- */
function renderSteps() {
  stepsNav.innerHTML = [1, 2, 3].map((n) => {
    const label = n === 1 ? "달력 정보" : n === 2 ? "사람 · 사진" : "확인 · 제출";
    const cls = `step${step === n ? " on" : ""}${step > n || step === 4 ? " done" : ""}`;
    return `<div class="${cls}"><span class="n">${n}</span>${label}</div>`;
  }).join("");
}
function goStep(n) { step = n; window.scrollTo({ top: 0, behavior: "smooth" }); render(); }

function render() {
  renderSteps();
  if (step === 1) renderInfo();
  else if (step === 2) renderPeople();
  else if (step === 3) renderConfirm();
  else if (step === 4 && done) renderDone();
  requestAnimationFrame(() => { fitCovers(); layoutAll(); });
  if (step !== 4) scheduleDraftSave();
}

function counterHTML(key, val) { return `<span class="char-count" data-count="${key}">${Array.from(val || "").length}/${LIMIT[key]}</span>`; }

function renderInfo() {
  const startErr = showErrors && !state.start;
  app.innerHTML = `
  <section aria-label="달력 정보" class="cal-info">
    <div class="form-card">
      <h3>1. 시작월</h3>
      <p class="sub">스마트스토어에서 고르신 옵션과 같은 기간을 골라 주세요. 고른 달부터 12개월이 인쇄돼요.</p>
      <div class="start-pick${startErr ? " invalid" : ""}" role="radiogroup" aria-label="시작월">
        ${START_OPTIONS.map((o) => `<button type="button" role="radio" aria-checked="${state.start === o.id}" class="sp${state.start === o.id ? " on" : ""}" data-start="${o.id}">
          <span class="sp-radio" aria-hidden="true"></span><span class="sp-label">${o.label}</span></button>`).join("")}
      </div>
      ${startErr ? '<div class="err show">시작월을 골라 주세요.</div>' : ""}

      <h3 class="mt">2. 표지 문구 <span class="opt">(선택)</span></h3>
      <p class="sub">비워 두면 회색 예시 문구 그대로 인쇄돼요. 오른쪽(아래) 표지 미리보기에 바로 보여요.</p>
      <div class="field">
        <label for="in-group">모임 이름 ${counterHTML("group", state.group)}</label>
        <input type="text" id="in-group" data-key="group" maxlength="${LIMIT.group}" autocomplete="off" placeholder="${DEFAULT_GROUP}" value="${esc(state.group)}">
        <div class="hint">예) 우리 가족 · 행복한 우리집. 표지와 매달 아래쪽에 들어가요.</div>
      </div>
      <div class="field">
        <label for="in-subtitle">큰 문구 ${counterHTML("subtitle", state.subtitle)}</label>
        <input type="text" id="in-subtitle" data-key="subtitle" maxlength="${LIMIT.subtitle}" autocomplete="off" placeholder="${esc(`${groupName()}의 열두 달, N 번의 생일`)}" value="${esc(state.subtitle)}">
        <div class="hint">비워 두면 생일 횟수가 자동으로 들어가요.</div>
      </div>
      <div class="field">
        <label for="in-line">아래 문구 ${counterHTML("line", state.line)}</label>
        <input type="text" id="in-line" data-key="line" maxlength="${LIMIT.line}" autocomplete="off" placeholder="${DEFAULT_LINE}" value="${esc(state.line)}">
      </div>
      <div class="nav-row">
        <span class="spacer"></span>
        <button class="btn primary" type="button" id="to-people">다음: 사람 · 사진 →</button>
      </div>
    </div>
    <div class="cover-col">
      <div class="pair-labels"><span>표지 미리보기</span></div>
      <div id="cover-box">${coverHTML()}</div>
    </div>
  </section>`;

  document.querySelectorAll("[data-start]").forEach((b) => b.addEventListener("click", () => {
    state.start = b.dataset.start; render();
  }));
  document.querySelectorAll("input[data-key]").forEach((inp) => inp.addEventListener("input", () => {
    const key = inp.dataset.key;
    state[key] = clip(inp.value, LIMIT[key]);
    const c = document.querySelector(`[data-count="${key}"]`);
    if (c) c.textContent = `${Array.from(state[key]).length}/${LIMIT[key]}`;
    if (key === "group") { const s = document.getElementById("in-subtitle"); if (s) s.placeholder = `${groupName()}의 열두 달, N 번의 생일`; }
    refreshCover();
    scheduleDraftSave();
  }));
  document.getElementById("to-people").addEventListener("click", () => {
    if (!state.start) { showErrors = true; render(); toast("시작월을 골라 주세요."); return; }
    showErrors = false; goStep(2);
  });
}
function refreshCover() {
  const box = document.getElementById("cover-box");
  if (!box) return;
  box.innerHTML = coverHTML();
  fitCovers(); layoutAll();
}

function birthMsg(p) {
  const d = digitsOf(p.birthInput);
  if (!d) return { cls: "", text: "" };
  const b = parseBirth(p);
  if (!b.ok) return b.partial ? { cls: "", text: "숫자 8자리를 모두 적어 주세요." } : { cls: "bad", text: p.cal === "음" ? "음력 날짜를 다시 확인해 주세요 (1~12월, 1~30일)." : "없는 날짜예요. 다시 확인해 주세요." };
  const bs = birthdaysInSpan(p, state.start);
  if (!bs.length) return { cls: "bad", text: "고른 12개월 안에 이 생일이 들어가지 않아요. 날짜와 양력/음력을 확인해 주세요." };
  const shown = bs.map((x) => `${dot(x.date)}(${weekdayKr(x.date)})`).join(", ");
  const notes = bs.map((x) => x.note).filter(Boolean);
  return { cls: notes.length ? "note" : "ok", text: `달력에는 ${shown} 칸에 들어가요.${p.cal === "음" ? " (음력 → 양력 환산)" : ""}${notes.length ? " " + notes.join(" · ") : ""}` };
}

/* ---------- 얼굴 자동 맞춤 (assets/facefit.js) ---------- */
const FACE_INCH = 39.4 / 25.4;               // 표지 얼굴 최대 지름 — dd/calendar.py 와 같은 기준
const DPI_WARN = 200, DPI_BAD = 150;
const DPI_AUTO_MIN = 160;                     // 자동 확대는 여기서 멈춤 (150 경계에 딱 걸리지 않게 여유)
const BLUR_LIMIT = 80;                        // 흔들림 안내 (인쇄용 파일, 긴 변 800px 라플라시안 분산). 시험 사진 4장 기준 잠정값: 흔들린 사진 54, 어두운 실내 111

function fitPatch(ph, k) {
  const r = window.DDFace.fit(ph.faces[k], ph.faces.filter((_, i) => i !== k), {
    imgW: ph.imgW, imgH: ph.imgH, aspect: 1, faceFrac: 0.5, maxFrac: 0.75, centerY: 0.47,
    minFramePx: DPI_AUTO_MIN * FACE_INCH, pxScale: (ph.printW || ph.originalW || ph.imgW) / ph.imgW,
  });
  ph.zoom = r.zoom; ph.x = r.x; ph.y = r.y; ph.faceIdx = k;
}
/* 결과: "found" | "none" | "off" */
async function autoFitPhoto(ph) {
  if (!window.DDFace) { ph.faceState = "off"; return "off"; }
  let r = await window.DDFace.detect(ph.file || ph.img, ph.imgW);
  if (r.err === "image" && ph.file) r = await window.DDFace.detect(ph.img, ph.imgW);
  ph.sharp = r.sharp;
  ph.faces = r.ok ? r.faces : null;
  ph.faceState = !r.ok ? "off" : r.faces.length ? "found" : "none";
  if (r.ok && r.pick >= 0) fitPatch(ph, r.pick);
  return ph.faceState;
}
/* ---------- 사진 한꺼번에 올리기 (assets/bulk.js) ---------- */
function openBulk(files) {
  window.DDBulk.open({
    files,
    single: false,
    blurLimit: BLUR_LIMIT,
    toast,
    load: (file) => loadPhoto(file),
    targets: () => state.people.map((p, i) => {
      const nm = clean(p.name);
      return { id: i, label: `${i + 1}. ${nm || "이름 없음"}${p.photos.length ? ` (사진 ${p.photos.length})` : ""}`, short: nm || `${i + 1}번`, has: p.photos.length > 0 };
    }),
    newTarget: (k) => ({ id: `new${k}`, label: `${state.people.length + k}. 새 사람`, short: `${state.people.length + k}번`, has: false }),
    canNew: (made) => (state.people.length + made >= MAX_PEOPLE ? `최대 ${MAX_PEOPLE}명까지 넣을 수 있어요.` : ""),
    canAssign: (n) => (photoCount() + n > MAX_PHOTOS ? `표지 사진은 모두 합쳐 ${MAX_PHOTOS}장까지예요 (지금 ${photoCount()}장).` : ""),
    apply: (list, made) => {
      const before = state.people.map((p) => p.photos.length);
      const idxOf = {};
      made.forEach((t) => {   // 실제로 얼굴이 들어간 새 사람만, 만든 순서대로 추가
        if (list.some((x) => x.target === t.id)) { state.people.push(newPerson()); idxOf[t.id] = state.people.length - 1; }
      });
      list.forEach(({ photo, faces, faceIdx, sharp, q, target }) => {
        const idx = typeof target === "number" ? target : idxOf[target];
        const person = state.people[idx];
        if (!person) return;
        const ph = { pid: `f${Date.now().toString(36)}${(uidSeq++).toString(36)}`, ...photo, zoom: 1, x: 0, y: 0,
                     faces: faces || null, faceIdx: -1, sharp, q, faceState: faces == null ? "off" : faceIdx >= 0 ? "found" : "none" };
        if (faceIdx >= 0) fitPatch(ph, faceIdx);
        person.photos.push(ph);
        savePhotoToDraft(ph);
      });
      // 사진이 없던 사람: 가장 크고 선명한 얼굴을 대표(생일 칸 사진)로 먼저 골라 둠
      state.people.forEach((p, i) => {
        if ((before[i] || 0) > 0 || p.photos.length < 2) return;
        let best = 0;
        p.photos.forEach((ph, k) => { if ((ph.q || 0) > (p.photos[best].q || 0)) best = k; });
        if (best > 0) p.photos.unshift(p.photos.splice(best, 1)[0]);
      });
      const touched = state.people.map((p, i) => (p.photos.length > (before[i] || 0) ? i : -1)).filter((i) => i >= 0);
      current = touched.length ? touched[0] : current;
      curPhoto = 0;
      scheduleDraftSave();
      render();
      const none = list.filter((x) => x.faceIdx < 0).length;
      toast(`${touched.length}명에게 사진 ${list.length}장을 넣었어요.${none ? ` 얼굴을 못 찾은 ${none}장은 드래그해 맞춰 주세요.` : " 이름·생일을 적어 주세요."}`);
    },
  });
}

function photoDpi(ph) {
  return window.DDFace ? window.DDFace.framePx(ph, 1) / FACE_INCH : 0;
}
function photoNotesHTML(ph) {
  if (!ph) return "";
  const out = [];
  if (ph.faces && ph.faces.length > 1) {
    out.push(`<div class="tool-row face-pick"><span class="zoom-label">이 사진에서 얼굴 ${ph.faces.length}개를 찾았어요</span>
      <button class="btn small" type="button" id="next-face">다른 얼굴로 (${ph.faceIdx + 1}/${ph.faces.length})</button></div>`);
  }
  if (ph.faceState === "none") out.push('<div class="warn show" role="status">얼굴을 찾지 못했어요. 원 안에서 드래그해 얼굴을 가운데로 맞춰 주세요.</div>');
  const dpi = photoDpi(ph);
  if (dpi && dpi < DPI_BAD) out.push('<div class="warn show" role="alert">사진이 작아 표지에서 흐릿하게 나와요. 원본 사진이나 이 분이 크게 나온 사진을 올려 주세요.</div>');
  else if (dpi && dpi < DPI_WARN) out.push('<div class="warn show" role="status">표지에서 조금 흐리게 나올 수 있어요. 확대를 줄이거나 원본 사진을 올려 주세요.</div>');
  else if (ph.lowRes) out.push(`<div class="warn show" role="alert">사진 해상도가 낮아요 (${ph.originalW}×${ph.originalH}px). 표지에서 흐릿하게 나올 수 있으니 원본 사진을 올려 주세요.</div>`);
  if (ph.sharp != null && ph.sharp < BLUR_LIMIT) out.push('<div class="warn show" role="status">사진이 흔들린 것 같아요. 더 선명한 사진이 있으면 바꿔 주세요.</div>');
  return out.join("");
}
function refreshPhotoNotes(ph) {
  const box = document.getElementById("photo-notes");
  if (!box) return;
  box.innerHTML = photoNotesHTML(ph);
  const nb = document.getElementById("next-face");
  if (nb && ph) nb.addEventListener("click", () => {
    if (!ph.faces || ph.faces.length < 2) return;
    fitPatch(ph, (ph.faceIdx + 1) % ph.faces.length);
    render(); scheduleDraftSave();
  });
}

function renderPeople() {
  if (current >= state.people.length) current = state.people.length - 1;
  const p = state.people[current];
  if (curPhoto >= p.photos.length) curPhoto = Math.max(0, p.photos.length - 1);
  const ph = p.photos[curPhoto];
  const nPhotos = photoCount();
  const crowd = crowdedDays();
  const bm = birthMsg(p);
  const probs = showErrors ? personProblems(p) : [];
  app.innerHTML = `
  <section aria-label="사람과 사진">
    <div class="progress-line"><h2>${esc(groupName())} · ${state.people.length}명</h2><span class="count">표지 사진 <b class="${nPhotos >= MAX_PHOTOS ? "full" : ""}">${nPhotos}</b> / ${MAX_PHOTOS}장</span></div>
    <div class="bulk-box">
      <h3>사진 한꺼번에 올리기</h3>
      <p>가족 사진 여러 장(단체사진도 괜찮아요)을 한 번에 올리면 얼굴을 찾아 모아 드려요. 얼굴을 눌러 사람을 고르면 그 사람의 사진으로 들어가요. 한 사람에게 여러 얼굴을 넣어도 돼요.</p>
      <label class="btn small primary" for="bulk-input">사진 여러 장 고르기</label>
      <input class="hidden-file" type="file" id="bulk-input" accept="image/*" multiple aria-label="사진 여러 장 올리기">
    </div>
    <div class="example-row">
      <button class="btn small ghost" type="button" id="fill-sample">예시로 채워보기</button>
      <button class="btn small ghost" type="button" id="clear-all">모두 비우기</button>
      <span class="min-note">생일이 있는 사람만 넣을 수 있어요 · 최대 ${MAX_PEOPLE}명 · 같은 날 생일은 한 칸에 ${MAX_SAME_DAY}명까지</span>
    </div>
    ${crowd.length ? `<div class="warn show" role="alert">${crowd.map(([d, ns]) => `${dot(d)} 생일이 ${ns.length}명이에요 (${esc(ns.join(", "))}). 한 칸에는 ${MAX_SAME_DAY}명까지 들어가요. 문의해 주세요.`).join("<br>")}</div>` : ""}
    <div class="chips" role="tablist" aria-label="사람 선택">
      ${state.people.map((q, i) => `<button type="button" role="tab" aria-selected="${i === current}" class="chip${personProblems(q).length ? "" : " filled"}${i === current ? " on" : ""}" data-chip="${i}"><span class="dot"></span>${i + 1}. ${esc(clean(q.name) || "이름 없음")}</button>`).join("")}
      ${state.people.length < MAX_PEOPLE ? '<button type="button" class="chip add" id="add-person">+ 사람 추가</button>' : ""}
    </div>
    <div class="editor cal-editor">
      <div class="preview-col">
        <div class="pair-labels"><span>${ph ? (curPhoto === 0 ? "대표 사진 · 달력 날짜 칸" : `${curPhoto + 1}번째 사진 · 표지`) : "사진"}</span></div>
        <div class="frame-wrap">
          ${ph ? circleHTML(ph, "big") : `<label class="cc big empty" for="file-input"><span>사진 올리기</span></label>`}
        </div>
        <div class="thumbs" aria-label="이 사람의 사진">
          ${p.photos.map((q, k) => `<div class="thumb${k === curPhoto ? " on" : ""}">
            <button type="button" class="thumb-btn" data-photo="${k}" aria-label="${k + 1}번째 사진 맞추기">${circleHTML(q, "small")}</button>
            ${k === 0 ? '<span class="badge">대표</span>' : `<button type="button" class="mini-btn" data-main="${k}">대표로</button>`}
          </div>`).join("")}
          ${nPhotos < MAX_PHOTOS ? `<label class="thumb add" for="file-input" aria-label="사진 추가"><span>+</span></label>` : ""}
        </div>
        <input class="hidden-file" type="file" id="file-input" accept="image/*" multiple aria-label="사진 올리기">
        <div class="photo-tools">
          <p class="help">사진을 올리면 얼굴을 찾아 원 안에 자동으로 맞춰 드려요. 마음에 들지 않으면 원 안에서 드래그하거나 아래 슬라이더로 크기를 조절하세요. <b>첫 번째 사진(대표)</b>이 생일 날짜 칸에 들어가고, 표지에는 모든 사진이 들어가요.</p>
          <div class="tool-row">
            <label class="zoom-label" for="zoom">확대</label>
            <input type="range" id="zoom" min="100" max="800" step="1" value="${ph ? Math.round(ph.zoom * 100) : 100}" ${ph ? "" : "disabled"}>
            <button class="btn small ghost" type="button" id="reset-crop" ${ph ? "" : "disabled"}>처음 위치로</button>
            ${ph ? '<button class="btn small" type="button" id="remove-photo">이 사진 지우기</button>' : ""}
          </div>
          <div id="photo-notes">${photoNotesHTML(ph)}</div>
        </div>
      </div>
      <div class="form-card">
        <h3>${current + 1}번째 사람</h3>
        <div class="field${probs.includes("이름") ? " invalid" : ""}">
          <label for="in-name">이름 <span class="req">*</span> ${counterHTML("name", p.name)}</label>
          <input type="text" id="in-name" autocomplete="off" maxlength="${LIMIT.name}" placeholder="예) 한봄" value="${esc(p.name)}">
          <div class="hint">달력과 표지에 적은 그대로 인쇄돼요. 호칭(예: 할머니)으로 적으셔도 돼요.</div>
          <div class="err">이름을 적어 주세요.</div>
        </div>
        <div class="field${probs.includes("생일") ? " invalid" : ""}">
          <label for="in-birth">생일 <span class="req">*</span></label>
          <div class="birth-row">
            <input type="text" id="in-birth" inputmode="numeric" autocomplete="off" maxlength="10" value="${esc(formatDigits(digitsOf(p.birthInput)))}" placeholder="예) 19580412 (숫자 8자리)">
            <div class="cal-toggle" role="group" aria-label="생일 기준">
              <button type="button" class="cal-btn${p.cal === "양" ? " on" : ""}" data-cal="양" aria-pressed="${p.cal === "양"}">양력</button>
              <button type="button" class="cal-btn${p.cal === "음" ? " on" : ""}" data-cal="음" aria-pressed="${p.cal === "음"}">음력</button>
            </div>
          </div>
          <div class="birth-msg ${bm.cls}" id="birth-msg" role="status" aria-live="polite">${esc(bm.text)}</div>
          <div class="hint">음력 생일이면 <b>음력</b>을 골라 주세요. 윤달 생일도 평달 날짜로 넣어 드려요.</div>
          <div class="err">생일을 적어 주세요.</div>
        </div>
        ${probs.includes("사진") ? '<div class="warn show" role="alert">사진을 1장 이상 올려 주세요.</div>' : ""}
        <div class="nav-row">
          <button class="btn" type="button" id="back-info">← 달력 정보</button>
          ${state.people.length > 1 ? '<button class="btn small ghost" type="button" id="del-person">이 사람 빼기</button>' : ""}
          <span class="spacer"></span>
          <button class="btn" type="button" id="next-person">${current < state.people.length - 1 ? "다음 사람 →" : state.people.length < MAX_PEOPLE ? "+ 다음 사람 추가" : "마지막 사람"}</button>
          <button class="btn primary" type="button" id="to-confirm">확인하러 가기</button>
        </div>
      </div>
    </div>
  </section>`;
  bindPeople();
}

function bindPeople() {
  const p = state.people[current];
  document.querySelectorAll("[data-chip]").forEach((b) => b.addEventListener("click", () => { current = Number(b.dataset.chip); curPhoto = 0; render(); }));
  const add = () => {
    if (state.people.length >= MAX_PEOPLE) { toast(`최대 ${MAX_PEOPLE}명까지 넣을 수 있어요.`); return; }
    state.people.push(newPerson()); current = state.people.length - 1; curPhoto = 0; showErrors = false; render();
  };
  const addBtn = document.getElementById("add-person");
  if (addBtn) addBtn.addEventListener("click", add);
  document.getElementById("next-person").addEventListener("click", () => {
    if (current < state.people.length - 1) { current += 1; curPhoto = 0; render(); } else add();
  });
  document.getElementById("back-info").addEventListener("click", () => goStep(1));
  const del = document.getElementById("del-person");
  if (del) del.addEventListener("click", () => {
    if (!isEmpty(p) && !window.confirm(`${clean(p.name) || "이 사람"}을(를) 빼고 사진도 지울까요?`)) return;
    p.photos.forEach((ph) => { releasePhoto(ph); deletePhotoFromDraft(ph.pid); });
    state.people.splice(current, 1);
    current = Math.max(0, current - 1); curPhoto = 0; render();
  });
  document.getElementById("to-confirm").addEventListener("click", () => {
    const people = activePeople();
    const bad = people.map((q, i) => [q, personProblems(q)]).filter(([, pr]) => pr.length);
    if (!people.length) { toast("한 사람 이상 넣어 주세요."); return; }
    if (bad.length) {
      showErrors = true;
      current = state.people.indexOf(bad[0][0]); curPhoto = 0; render();
      toast(`${clean(bad[0][0].name) || `${current + 1}번째 사람`}: ${bad[0][1].join(", ")}을(를) 채워 주세요.`);
      return;
    }
    const out = people.filter((q) => !birthdaysInSpan(q, state.start).length);
    if (out.length) { current = state.people.indexOf(out[0]); render(); toast(`${clean(out[0].name)}: 고른 12개월 안에 생일이 없어요.`); return; }
    if (crowdedDays().length) { toast(`같은 날 생일은 ${MAX_SAME_DAY}명까지예요. 문의해 주세요.`); return; }
    showErrors = false; goStep(3);
  });

  document.getElementById("fill-sample").addEventListener("click", () => {
    if (activePeople().length && !window.confirm("지금 적어 둔 내용과 사진이 지워져요. 예시로 바꿀까요?")) return;
    state.people.forEach((q) => q.photos.forEach(releasePhoto));
    void idbRun("readwrite", (s) => s.clear());
    state.people = SAMPLE.people.map(([n, b, c]) => newPerson(n, b, c));
    if (!state.start) state.start = START_OPTIONS[0].id;
    current = 0; curPhoto = 0; showErrors = false; render();
    toast("예시 이름·생일을 채웠어요. 사진은 직접 올려 주세요.");
  });
  document.getElementById("clear-all").addEventListener("click", () => {
    if (!activePeople().length) { toast("지울 내용이 없어요."); return; }
    if (!window.confirm("적어 둔 사람과 사진을 모두 지울까요?")) return;
    state.people.forEach((q) => q.photos.forEach(releasePhoto));
    void idbRun("readwrite", (s) => s.clear());
    state.people = [newPerson()]; current = 0; curPhoto = 0; showErrors = false; render();
  });

  const refreshChip = () => {
    const chip = document.querySelector(`[data-chip="${current}"]`);
    if (!chip) return;
    chip.classList.toggle("filled", !personProblems(p).length);
    chip.innerHTML = `<span class="dot"></span>${current + 1}. ${esc(clean(p.name) || "이름 없음")}`;
  };
  const nameIn = document.getElementById("in-name");
  nameIn.addEventListener("input", () => {
    p.name = clip(nameIn.value, LIMIT.name);
    const c = document.querySelector('[data-count="name"]');
    if (c) c.textContent = `${Array.from(p.name).length}/${LIMIT.name}`;
    refreshChip();
    scheduleDraftSave();
  });
  const birthIn = document.getElementById("in-birth");
  const refreshBirth = () => {
    const m = birthMsg(p);
    const el = document.getElementById("birth-msg");
    el.className = `birth-msg ${m.cls}`;
    el.textContent = m.text;
  };
  birthIn.addEventListener("input", () => {
    const d = digitsOf(birthIn.value);
    p.birthInput = d;
    p.birth = parseBirth(p).iso || "";
    const f = formatDigits(d);
    if (birthIn.value !== f) birthIn.value = f;
    refreshBirth(); refreshChip(); scheduleDraftSave();
  });
  // blur 때 render() 하지 않는다: 입력 직후 '음력' 버튼을 누르면 그 클릭이 사라진다 (같은 날 인원은 다음 화면에서 검사).
  document.querySelectorAll("[data-cal]").forEach((b) => b.addEventListener("click", () => {
    p.cal = b.dataset.cal === "음" ? "음" : "양";
    p.birth = parseBirth(p).iso || "";
    render();
  }));

  document.querySelectorAll("[data-photo]").forEach((b) => b.addEventListener("click", () => { curPhoto = Number(b.dataset.photo); render(); }));
  document.querySelectorAll("[data-main]").forEach((b) => b.addEventListener("click", () => {
    const k = Number(b.dataset.main);
    const [ph] = p.photos.splice(k, 1);
    p.photos.unshift(ph); curPhoto = 0; render();
    toast("대표 사진으로 바꿨어요. 생일 날짜 칸에 이 사진이 들어가요.");
  }));

  const bulkInput = document.getElementById("bulk-input");
  if (bulkInput) bulkInput.addEventListener("change", () => {
    const files = Array.from(bulkInput.files || []);
    bulkInput.value = "";
    if (!files.length || !window.DDBulk) return;
    if (loadingPhoto) { toast("사진을 정리하고 있어요. 잠시만 기다려 주세요."); return; }
    if (photoCount() >= MAX_PHOTOS) { toast(`표지 사진은 모두 합쳐 ${MAX_PHOTOS}장까지예요.`); return; }
    openBulk(files);
  });

  const fileInput = document.getElementById("file-input");
  fileInput.addEventListener("change", async () => {
    const files = Array.from(fileInput.files || []);
    fileInput.value = "";
    if (!files.length) return;
    if (loadingPhoto) { toast("사진을 정리하고 있어요. 잠시만 기다려 주세요."); return; }
    const room = MAX_PHOTOS - photoCount();
    if (room <= 0) { toast(`표지 사진은 모두 합쳐 ${MAX_PHOTOS}장까지예요.`); return; }
    const take = files.slice(0, room);
    if (files.length > room) toast(`표지 사진은 ${MAX_PHOTOS}장까지라 ${take.length}장만 올릴게요.`);
    loadingPhoto = true;
    const person = p;
    let found = 0, missed = 0;
    for (let i = 0; i < take.length; i++) {
      toast(`사진을 인쇄용으로 정리하고 있어요… (${i + 1}/${take.length})`);
      try {
        const r = await loadPhoto(take[i]);
        const ph = { pid: `f${Date.now().toString(36)}${(uidSeq++).toString(36)}`, ...r, zoom: 1, x: 0, y: 0 };
        person.photos.push(ph);
        toast(`얼굴을 찾고 있어요… (${i + 1}/${take.length})`);
        const st = await autoFitPhoto(ph);
        if (st === "found") found++; else if (st === "none") missed++;
        savePhotoToDraft(ph);
      } catch (e) { toast(e.message || DECODE_ERROR); await pause(1500); }
      await pause(120);
    }
    loadingPhoto = false;
    if (state.people[current] === person) curPhoto = person.photos.length - 1;
    render();
    if (missed && !found) toast("얼굴을 찾지 못했어요. 원 안에서 드래그해 얼굴을 맞춰 주세요.");
    else if (missed) toast(`${found}장은 얼굴을 맞췄고, ${missed}장은 찾지 못했어요. 그 사진은 드래그해 맞춰 주세요.`);
    else if (found) toast("얼굴을 찾아 맞췄어요. 필요하면 드래그·확대로 고쳐 주세요.");
    else toast("사진이 올라갔어요. 원 안에서 드래그해 얼굴을 맞춰 주세요.");
  });

  const ph = p.photos[curPhoto];
  const box = document.querySelector(".cc.big[data-pid]");
  const zoom = document.getElementById("zoom");
  if (zoom && ph) zoom.addEventListener("input", () => {
    ph.zoom = parseInt(zoom.value, 10) / 100;
    if (box) layoutCircle(box, ph);
    const t = document.querySelector(`.thumb.on [data-pid]`); if (t) layoutCircle(t, ph);
    refreshPhotoNotes(ph);
    scheduleDraftSave();
  });
  refreshPhotoNotes(ph);
  const reset = document.getElementById("reset-crop");
  if (reset && ph) reset.addEventListener("click", () => { ph.zoom = 1; ph.x = 0; ph.y = 0; render(); });
  const rm = document.getElementById("remove-photo");
  if (rm && ph) rm.addEventListener("click", () => {
    releasePhoto(ph); deletePhotoFromDraft(ph.pid);
    p.photos.splice(curPhoto, 1); curPhoto = Math.max(0, curPhoto - 1); render();
  });
  if (box && ph) {
    let drag = null;
    box.addEventListener("pointerdown", (e) => {
      const S = box.offsetWidth || 1;
      drag = { sx: e.clientX, sy: e.clientY, ox: ph.x, oy: ph.y, S };
      box.setPointerCapture(e.pointerId);
    });
    box.addEventListener("pointermove", (e) => {
      if (!drag) return;
      ph.x = drag.ox + (e.clientX - drag.sx) / drag.S;
      ph.y = drag.oy + (e.clientY - drag.sy) / drag.S;
      layoutCircle(box, ph);
    });
    const end = () => {
      if (!drag) return;
      drag = null;
      const t = document.querySelector(`.thumb.on [data-pid]`); if (t) layoutCircle(t, ph);
      refreshPhotoNotes(ph);
      scheduleDraftSave();
    };
    box.addEventListener("pointerup", end);
    box.addEventListener("pointercancel", end);
  }
}

function monthListHTML() {
  const bds = allBirthdays();
  return spanMonths(state.start).map(([y, m]) => {
    const list = bds.filter((b) => b.date.startsWith(`${y}-${pad2(m)}-`));
    return `<div class="ml-month${list.length ? "" : " none"}">
      <div class="ml-head"><b>${y}.${pad2(m)}</b><span>${MONTH_EN[m - 1]}</span></div>
      ${list.length ? `<ul>${list.map((b) => `<li${b.note ? ' class="noted"' : ""}>
        ${circleHTML(b.p.photos[0], "tiny")}
        <span class="ml-d">${mmdd(b.date)}(${weekdayKr(b.date)})</span>
        <span class="ml-n">${esc(clean(b.p.name))}</span>
        ${b.p.cal === "음" ? `<span class="ml-l">음력 ${b.lunar[0]}.${b.lunar[1]} → 양력 ${mmdd(b.date)}</span>` : ""}
        ${b.note ? `<span class="ml-note">${esc(b.note)}</span>` : ""}
      </li>`).join("")}</ul>` : '<p class="ml-empty">생일 없음</p>'}
    </div>`;
  }).join("");
}

function renderConfirm() {
  const people = activePeople();
  const n = allBirthdays().length;
  app.innerHTML = `
  <section aria-label="확인 및 제출">
    <div class="progress-line"><h2>제출 전 마지막 확인</h2><span class="count">${people.length}명 · 생일 ${n}번 · 사진 ${photoCount()}장</span></div>
    <div class="editor confirm-grid">
      <div class="cover-col">
        <div class="pair-labels"><span>표지</span></div>
        ${coverHTML()}
      </div>
      <div>
        <table class="summary-table" aria-label="주문 요약"><tbody>
          <tr><th>상품</th><td>디어 도란 가족 생일 달력 — 벽걸이 A3 · 13장 (표지 + 12개월)</td></tr>
          <tr><th>기간</th><td>${esc(startLabel())} (${spanMonths(state.start)[0][0]}년 ${spanMonths(state.start)[0][1]}월부터 12개월)</td></tr>
          <tr><th>모임 이름</th><td>${esc(groupName())}</td></tr>
          <tr><th>표지 문구</th><td>${esc(subtitleText())}<br>${esc(lineText())}</td></tr>
        </tbody></table>
        <h3 class="ml-title">달마다 들어가는 생일</h3>
        <p class="sub">음력 생일은 고른 기간의 양력 날짜로 바꿔서 넣어요. <b>날짜가 맞는지 꼭 확인해 주세요.</b></p>
        <div class="month-list">${monthListHTML()}</div>
      </div>
    </div>
    <ul class="check-list">
      <li><span class="ck">✓</span><span>올려 주신 사진과 정보는 달력 제작에만 쓰이며, 배송 완료 후 30일 안에 영구 삭제됩니다.</span></li>
    </ul>
    <div class="confirm-box">
      <label><input type="checkbox" id="consent" ${consent ? "checked" : ""}><span><b>(필수)</b> 사진 속 분들(어린이는 보호자)께 이 달력에 사진과 이름·생일을 넣는 것에 대해 동의를 받았습니다.</span></label>
      <label><input type="checkbox" id="confirm" ${confirmed ? "checked" : ""}><span><b>(필수)</b> 표지와 달마다 들어가는 생일 날짜를 모두 확인했고, 이 내용 그대로 제작에 동의합니다.</span></label>
      <p class="fine">제출하면 사진과 정보가 저장되고 주문번호가 발급됩니다. 스마트스토어에서 주문할 때 주문 메모에 이 주문번호를 입력해 주세요.</p>
    </div>
    ${submitError ? `<div class="submit-error" role="alert">${esc(submitError)}</div>` : ""}
    <div class="nav-row">
      <button class="btn" type="button" id="back-people">← 사람 · 사진으로</button>
      <span class="spacer"></span>
      <button class="btn primary" type="button" id="do-submit" ${consent && confirmed && !submitting ? "" : "disabled"}>${submitting ? `저장 중… (${submitDone}/${submitTotal})` : "제출하고 주문번호 받기"}</button>
    </div>
    ${submitting ? `<div class="submit-progress" role="status" aria-live="polite">
      <div class="bar" aria-hidden="true"><span style="width:${submitTotal ? Math.round(submitDone / submitTotal * 100) : 5}%"></span></div>
      <p class="spec-note">${esc(submitProgress)}<br>사진 장수에 따라 1~3분 걸릴 수 있어요. 이 화면을 닫지 말고 기다려 주세요.</p>
    </div>` : ""}
  </section>`;
  document.getElementById("back-people").addEventListener("click", () => goStep(2));
  const sync = () => {
    consent = document.getElementById("consent").checked;
    confirmed = document.getElementById("confirm").checked;
    document.getElementById("do-submit").disabled = !(consent && confirmed) || submitting;
  };
  document.getElementById("consent").addEventListener("change", sync);
  document.getElementById("confirm").addEventListener("change", sync);
  document.getElementById("do-submit").addEventListener("click", submitOrder);
}

function renderDone() {
  app.innerHTML = `
  <section aria-label="제출 완료">
    <div class="done-hero">
      <div class="seal">✓</div>
      <h2>주문번호가 발급됐어요</h2>
      <p style="color: var(--ink-soft); margin: 0;">사진과 정보가 안전하게 저장됐어요. 아래 주문번호만 기억해 주세요.</p>
      <div class="order-no">${esc(done.orderNo)}</div>
      <div class="done-steps">
        <div class="ds"><b>1</b><span>스마트스토어에서 <strong>디어 도란 가족 생일 달력</strong>(${esc(done.startLabel)})을 주문할 때, <strong>주문 메모에 위 주문번호를 입력</strong>해 주세요.</span></div>
        <div class="ds"><b>2</b><span>주문번호와 결제가 확인되면 제작에 들어갑니다. 방금 확인하신 날짜와 사진 그대로 인쇄돼요.</span></div>
        <div class="ds"><b>3</b><span>내용을 바꾸고 싶으면 제출 후 24시간 안에 주문번호와 함께 문의해 주세요.</span></div>
      </div>
      <div class="nav-row" style="justify-content: center;">
        <button class="btn" type="button" id="copy-order">주문번호 복사하기</button>
        <button class="btn ghost" type="button" id="restart">새 달력 만들기</button>
      </div>
    </div>
  </section>`;
  document.getElementById("copy-order").addEventListener("click", () => {
    const t = done.orderNo;
    (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(() => toast("주문번호를 복사했어요."), () => toast(t));
  });
  document.getElementById("restart").addEventListener("click", () => {
    state.people.forEach((q) => q.photos.forEach(releasePhoto));
    clearDraft();
    state = blankState(); current = 0; curPhoto = 0; consent = false; confirmed = false; done = null; submitError = "";
    goStep(1);
  });
}

/* ---------- 제출 ---------- */
function generateOrderNo() {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  const [yyyy, mm, dd] = parts.split("-");
  return `DD-${yyyy.slice(2)}${mm}${dd}-${Math.floor(1000 + Math.random() * 9000)}`;
}
function sanitizeFileName(name) { return String(name || "").replace(/[\\/:*?"<>|\s]/g, "").trim() || "가족"; }
function extForMime(m) { const s = String(m || "").split("/")[1] || ""; return s === "jpeg" ? "jpg" : /^[a-z0-9]+$/.test(s) ? s : "jpg"; }

function orderPayload(orderNo) {
  const people = activePeople();
  const files = [];
  const pj = people.map((p, i) => {
    const b = parseBirth(p);
    return {
      name: clean(p.name),
      birth: { cal: p.cal === "음" ? "lunar" : "solar", year: b.y, month: b.m, day: b.d },
      photos: p.photos.map((ph, k) => {
        const file = `${pad2(i + 1)}_${sanitizeFileName(p.name)}_${k + 1}.${extForMime(ph.mimeType)}`;
        files.push({ ph, file });
        return { file, zoom: +Number(ph.zoom || 1).toFixed(4), x: +Number(ph.x || 0).toFixed(4), y: +Number(ph.y || 0).toFixed(4),
          origW: ph.originalW, origH: ph.originalH, printW: ph.printW, printH: ph.printH, reencoded: !!ph.reencoded };
      }),
    };
  });
  const json = {
    order: orderNo, product: "calendar", editor: "calendar-v1",
    submittedAt: new Date().toISOString(), start: state.start,
    group: clean(state.group) || null, subtitle: clean(state.subtitle) || null, line: clean(state.line) || null,
    consent: true, people: pj,
  };
  return { json, files };
}

function buildInfoText(orderNo, json) {
  const at = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", dateStyle: "full", timeStyle: "short" }).format(new Date());
  const bds = allBirthdays();
  const lines = [
    "[디어 도란 가족 생일 달력 주문]",
    `주문번호: ${orderNo}`,
    `제출 시각: ${at}`,
    "상품: 디어 도란 가족 생일 달력 — 벽걸이 A3 타공형 13장 (표지 + 12개월)",
    `기간: ${startLabel()} (스마트스토어 옵션과 대조해 주세요)`,
    `모임 이름: ${groupName()}${clean(state.group) ? "" : " (기본)"}`,
    `표지 큰 문구: ${subtitleText()}${clean(state.subtitle) ? "" : " (기본)"}`,
    `표지 아래 문구: ${lineText()}${clean(state.line) ? "" : " (기본)"}`,
    `구성: ${json.people.length}명 · 생일 ${bds.length}번 · 사진 ${photoCount()}장`,
    "사진 동의: 고객이 '사진 속 분들의 동의를 받았습니다'에 체크함",
    "인쇄 데이터: 달력주문.json (dd/calendar.py 가 읽는 파일)",
    "",
  ];
  activePeople().forEach((p, i) => {
    const pj = json.people[i];
    const b = pj.birth;
    lines.push(`${i + 1}. ${pj.name}`);
    lines.push(`   생일: ${b.year}.${pad2(b.month)}.${pad2(b.day)} (${b.cal === "lunar" ? "음" : "양"})`);
    bds.filter((x) => x.p === p).forEach((x) => lines.push(`   달력 칸: ${dot(x.date)}${x.note ? ` — ${x.note}` : ""}`));
    pj.photos.forEach((q, k) => lines.push(`   사진 ${k + 1}${k === 0 ? " (대표)" : ""}: ${q.file} · 원본 ${q.origW}×${q.origH}px · 확대 ${q.zoom}배 · 위치 (${q.x}, ${q.y})`));
    lines.push("");
  });
  return lines.join("\n");
}

async function postJson(payload) {
  let res;
  try {
    res = await fetch(SUBMIT_URL, { method: "POST", headers: { "Content-Type": "text/plain;charset=utf-8" }, body: JSON.stringify(payload) });
  } catch {
    throw new Error("제출이 되지 않았어요. 인터넷 연결을 확인하고 다시 시도해 주세요. 입력하신 사진과 정보는 이 화면에 그대로 남아 있어요.");
  }
  let data = {};
  try { data = await res.json(); } catch { /* 아래에서 처리 */ }
  if (!data || data.ok !== true) {
    const err = new Error(data.error || data.message || `제출에 실패했습니다. (HTTP ${res.status})`);
    if (data.code === "duplicate") err.code = "DUPLICATE_ORDER_NO";
    throw err;
  }
  return data;
}
function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => { const s = String(r.result || ""); r.onload = null; r.onerror = null; const c = s.indexOf(","); resolve(c >= 0 ? s.slice(c + 1) : s); };
    r.onerror = () => reject(new Error("사진을 읽지 못했어요. 다시 시도해 주세요."));
    r.readAsDataURL(file);
  });
}

async function submitOrder() {
  if (submitting) return;
  submitting = true; submitError = ""; submitProgress = "주문 폴더를 만들고 있어요…"; submitTotal = photoCount(); submitDone = 0; render();
  try {
    try { await submitWithNo(generateOrderNo()); }
    catch (e) { if (e && e.code === "DUPLICATE_ORDER_NO") await submitWithNo(generateOrderNo()); else throw e; }
  } catch (e) {
    submitError = (e && e.message) || "제출이 되지 않았어요. 다시 시도해 주세요.";
    submitting = false; submitProgress = ""; render();
  }
}

async function submitWithNo(orderNo) {
  const { json, files } = orderPayload(orderNo);
  submitTotal = files.length; submitDone = 0;
  const init = await postJson({ mode: "init", orderNo, infoText: buildInfoText(orderNo, json), calendarJson: JSON.stringify(json, null, 1) });
  const folderId = init.folderId;
  if (!folderId) throw new Error("주문 폴더를 만들지 못했어요. 다시 시도해 주세요.");
  if (!init.calendarSaved) throw new Error("달력 정보 파일을 저장하지 못했어요. 잠시 후 다시 시도해 주세요. (저장 서버가 아직 달력을 지원하지 않을 수 있어요)");
  let wakeLock = null;
  try { if (navigator.wakeLock && navigator.wakeLock.request) wakeLock = await navigator.wakeLock.request("screen"); } catch { wakeLock = null; }
  try {
    for (let n = 0; n < files.length; n++) {
      const { ph, file } = files[n];
      submitProgress = `사진 ${n + 1}/${files.length}장을 인쇄용 크기로 저장하고 있어요…`; render();
      await pause(250);
      const base64 = await fileToBase64(ph.file);
      await postJson({ mode: "photo", folderId, base64, mimeType: ph.mimeType || "image/jpeg", fileName: file });
      submitDone = n + 1; render();
      await pause(150);
    }
  } finally {
    if (wakeLock && typeof wakeLock.release === "function") { try { await wakeLock.release(); } catch { /* 무시 */ } }
  }
  done = { orderNo: init.orderNo || orderNo, startLabel: startLabel() };
  submitting = false; submitProgress = "";
  clearDraft();
  goStep(4);
}

/* ---------- 시작 ---------- */
window.addEventListener("resize", () => { fitCovers(); layoutAll(); });
window.addEventListener("pagehide", saveDraftNow);
restoreDraft().then((ok) => {
  render();
  if (ok && activePeople().length) toast("이전에 작성하던 내용을 불러왔어요.");
});
