/* Dear Doran card editor — static Cloudflare Pages site + Google Apps Script backup.
   Same flow as the Muse fullstack editor: 3 steps + done screen, drag/zoom
   photo framing, live face/info card preview.

   Mobile rules kept from the OOM fix (a phone browser closed itself during a
   5-photo submit before this): every photo is decoded once, the on-screen
   preview is downscaled to 1536px and kept as a blob URL, the print file is
   capped at a 2400px long edge / JPEG q0.90, submit POSTs one photo at a time.

   Text is mirrored to localStorage (dd_draft_text_v2) and every uploaded
   photo is mirrored to IndexedDB (dd_draft_photos_v1), so a crashed/reloaded
   tab comes back with both the typing and the photos.

   Typing never re-renders the page: render() rebuilds the whole step, which
   destroys the focused <input> and breaks the Korean IME on phones (that was
   the "특징 한 줄" freeze). While a field is being typed we only patch the
   info-card preview, the chip label and the character counter. */

"use strict";

const SUBMIT_URL = "https://script.google.com/macros/s/AKfycbx4ShIOWXIq0sndVlXaijAbLqItcbLbuet5b9GKszOYX7Akinl7Z4JIqKKXbtdnsuss/exec";

const MIN_PEOPLE = 1;   // 1명부터 제출 가능 · 남는 칸은 질문 카드로 채워 20장
const MAX_PEOPLE = 10;

/* 카드 유형 — 2026-12-13 확정 3유형.
   1·2번은 얼굴 카드를 똑같이 2장씩(10종 × 2장 = 20장), 3번은 무명 얼굴 10장 + 정보 10장.
   카드에 인쇄되는 글자가 유형마다 달라서, 입력칸·미리보기·주문정보.txt·요약이 모두 이 값을 따릅니다. */
const DECK_TYPES = [
  {
    id: "name",
    label: "같은 사진 찾기 (이름)",
    comp: "얼굴 + 이름 카드 20장 (같은 카드 2장씩)",
    desc: "얼굴 카드에 이름을 넣어, 같은 사진끼리 짝을 찾는 가장 가벼운 구성이에요.",
    forWhom: "유아 · 어르신 입문용",
    badge: "name",
  },
  {
    id: "rel",
    label: "같은 사진 찾기 (호칭)",
    comp: "얼굴 + 호칭 카드 20장 (같은 카드 2장씩)",
    desc: "이름 대신 호칭을 넣어, 글자를 읽기 전에도 엄마 · 아빠 · 할머니를 그림처럼 익혀요.",
    forWhom: "가족 관계 익히기용",
    badge: "rel",
  },
  {
    id: "match",
    label: "얼굴·정보 매칭",
    comp: "무명 얼굴 10장 + 정보 10장 (총 20장)",
    desc: "이름 없는 얼굴 카드를 뒤집고, 이름과 특징이 적힌 정보 카드를 짝지어 맞혀요.",
    forWhom: "디어도란 기본 카드",
    badge: "",
  },
];
function typeMeta() { return DECK_TYPES.find((t) => t.id === deckType) || DECK_TYPES[2]; }
function typeBadgeLabel() { return typeMeta().badge === "rel" ? "호칭" : "이름"; }

function P(name, rel, birth, birthCal, job, trait) {
  // img/imgW/imgH: on-screen preview (≤1536px, blob URL) for display/cropping.
  // file/originalW/originalH: print file (≤2400px) sent to Drive + source size.
  // printW/printH: pixel size of the file actually uploaded, for 주문정보.txt.
  // birth: "YYYY-MM-DD" once 8 digits are typed and valid, else "".
  // birthInput: the 8 digits the customer typed (kept so a half-typed date
  // survives a re-render or a reload).
  // birthCal: "양" (solar, default) or "음" (lunar) — printed as "1948.03.12 (양)".
  return { name, rel, birth, birthInput: birth ? birth.replace(/-/g, "") : "", birthCal: birthCal === "음" ? "음" : "양", job, trait, img: null, imgW: 0, imgH: 0, file: null, mimeType: "image/jpeg", originalW: 0, originalH: 0, printW: 0, printH: 0, reencoded: false, zoom: 1, x: 0, y: 0, lowRes: false };
}

function emptyPeople() {
  return Array.from({ length: MAX_PEOPLE }, () => P("", "", "", "양", "", ""));
}

/* [예시로 채워보기] 로만 쓰는 샘플 가족 — 처음 화면은 10칸 모두 비어 있습니다. */
const SAMPLE_PEOPLE = [
  P("김복순", "할머니", "1948-03-12", "음", "전직 초등학교 교사", "노래를 아주 잘 부르심"),
  P("김영수", "할아버지", "1946-11-02", "음", "전직 우체국장", "바둑 고수, 손주 바보"),
  P("김민준", "아빠", "1982-06-25", "양", "회사원", "주말마다 캠핑 러버"),
  P("이서연", "엄마", "1985-09-14", "양", "디자이너", "그림 그리기를 좋아함"),
  P("김지우", "딸", "2016-04-30", "양", "초등학생", "춤추는 걸 제일 좋아함"),
  P("김도윤", "아들", "2019-08-19", "양", "유치원생", "공룡 박사, 티라노 전문가"),
  P("이정자", "외할머니", "1952-01-27", "음", "꽃집 운영", "꽃 이름을 다 외우고 계심"),
  P("박철민", "외삼촌", "1988-12-05", "양", "요리사", "김치찌개 장인"),
  P("김하은", "조카", "2021-05-08", "양", "어린이집", "노래만 나오면 자동 댄스"),
  P("김태양", "막내", "2024-10-01", "양", "아기", "웃음이 많은 우리 집 막내"),
];

/* 특징 한 줄 — 원터치로 들어가는 추천 태그 (24자 이내) */
const TRAIT_TAGS = [
  "노래를 아주 잘 부르심",
  "웃음이 많은 우리 집 막내",
  "바둑 고수, 손주 바보",
  "주말마다 캠핑 러버",
  "요리 솜씨가 최고",
  "꽃 이름을 다 외우심",
  "사진 찍는 걸 좋아함",
  "아침 산책을 매일 하심",
  "우리 집 분위기 메이커",
  "동물을 아주 좋아함",
  "책 읽는 걸 좋아함",
  "춤추는 걸 제일 좋아함",
];

const SKINS = ["#f2c9a4", "#e8b58c", "#d99e6f", "#c98a56"];
const HAIRS = ["#3a2a1e", "#5a4030", "#8a8a8a", "#1f1a16", "#6e5138", "#b5b5b5"];
const CLOTHES = ["#a4553f", "#5d7052", "#46617e", "#8a6742", "#7a5570", "#546e7a"];

let people = emptyPeople();
let current = 0;
let step = 1;
let deckType = "match";
let viewMode = "face";
let confirmed = false;
let showErrors = false;
let submitError = "";
let submitting = false;
let submitProgress = ""; // e.g. "사진 3/10장을 인쇄용으로 저장 중이에요…"
let submitTotal = 0;
let submitDone = 0;
let loadingPhoto = false;
let done = null; // { orderNo, driveFolderUrl }
let photoQuotaWarned = false;

const app = document.getElementById("app");
const stepsNav = document.getElementById("steps");
const toastEl = document.getElementById("toast");
let toastTimer = null;

/* ---------- 입력 내용 자동 임시저장 (localStorage: 글 / IndexedDB: 사진) ----------
   글은 dd_draft_text_v2 (v1 은 예전 예시 인물이 남아 있어 쓰지 않습니다).
   사진(Blob)은 IndexedDB 'dd_draft_photos_v1' 의 슬롯별 레코드로 저장해,
   탭이 튕기거나 새로고침해도 URL.createObjectURL 로 그대로 되살립니다. */

const DRAFT_KEY = "dd_draft_text_v2";
const PHOTO_DB = "dd_draft_photos_v1";
const PHOTO_STORE = "photos";
let draftTimer = null;
let draftDirty = false;

function draftData() {
  return {
    v: 3,
    savedAt: Date.now(),
    type: deckType,
    current,
    people: people.map((p) => ({
      name: p.name, rel: p.rel, birth: p.birth, birthInput: p.birthInput || "",
      birthCal: calLabel(p), job: p.job, trait: p.trait,
      zoom: Number(p.zoom || 1), x: Number(p.x || 0), y: Number(p.y || 0),
    })),
  };
}

function saveDraftNow() {
  if (!draftDirty) return;
  try { localStorage.setItem(DRAFT_KEY, JSON.stringify(draftData())); } catch { /* 사생활 보호 모드·쿼터 초과 */ }
}

function scheduleDraftSave() {
  if (!draftDirty) return;
  clearTimeout(draftTimer);
  draftTimer = setTimeout(saveDraftNow, 500);
}

function clearDraft() {
  clearTimeout(draftTimer);
  draftDirty = false;
  try { localStorage.removeItem(DRAFT_KEY); } catch { /* 무시 */ }
  void clearPhotoStore();
}

function restoreDraft() {
  let raw = null;
  try { raw = localStorage.getItem(DRAFT_KEY); } catch { return false; }
  if (!raw) return false;
  let d = null;
  try { d = JSON.parse(raw); } catch { return false; }
  if (!d || !Array.isArray(d.people)) return false;
  if (DECK_TYPES.some((t) => t.id === d.type)) deckType = d.type;
  const str = (v, fb) => (typeof v === "string" ? v : fb);
  const base = emptyPeople();
  people = base.map((p, i) => {
    const s = (d.people[i] && typeof d.people[i] === "object") ? d.people[i] : {};
    const birth = str(s.birth, p.birth);
    return {
      ...p,
      name: str(s.name, p.name),
      rel: str(s.rel, p.rel),
      birth,
      birthInput: str(s.birthInput, birth ? birth.replace(/-/g, "") : ""),
      birthCal: s.birthCal === "음" ? "음" : "양",
      job: str(s.job, p.job),
      trait: str(s.trait, p.trait),
      zoom: Number.isFinite(s.zoom) && s.zoom > 0 ? s.zoom : 1,
      x: Number.isFinite(s.x) ? s.x : 0,
      y: Number.isFinite(s.y) ? s.y : 0,
    };
  });
  current = Number.isInteger(d.current) && d.current >= 0 && d.current < people.length ? d.current : 0;
  draftDirty = false;
  return true;
}

/* ---------- 사진 임시저장 (IndexedDB) ---------- */

let photoDbPromise = null;
function openPhotoDb() {
  if (photoDbPromise) return photoDbPromise;
  photoDbPromise = new Promise((resolve) => {
    let req = null;
    try { req = indexedDB.open(PHOTO_DB, 1); } catch { resolve(null); return; }
    req.onupgradeneeded = () => {
      const db = req.result;
      if (db && !db.objectStoreNames.contains(PHOTO_STORE)) db.createObjectStore(PHOTO_STORE, { keyPath: "slot" });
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

function photoRecord(i) {
  const p = people[i];
  if (!p || !p.file) return null;
  return {
    slot: i, file: p.file,
    imgW: p.imgW, imgH: p.imgH,
    originalW: p.originalW, originalH: p.originalH,
    printW: p.printW, printH: p.printH,
    reencoded: !!p.reencoded, lowRes: !!p.lowRes,
    mimeType: p.mimeType || "image/jpeg",
    savedAt: Date.now(),
  };
}

function savePhotoToDraft(i) {
  const rec = photoRecord(i);
  if (!rec) return;
  // File 은 그대로, Blob 은 IndexedDB structured clone 으로 저장됩니다.
  idbRun("readwrite", (store) => store.put(rec)).then((ok) => {
    if (ok || photoQuotaWarned) return;
    photoQuotaWarned = true;
    toast("사진 임시저장 공간이 부족해요. 사진은 제출 전까지 이 화면에 남아 있어요.");
  });
}

function deletePhotoFromDraft(i) {
  idbRun("readwrite", (store) => store.delete(i));
}

function clearPhotoStore() {
  return idbRun("readwrite", (store) => store.clear());
}

function restorePhotos() {
  return openPhotoDb().then((db) => new Promise((resolve) => {
    if (!db) { resolve(0); return; }
    let rows = [];
    try {
      const tx = db.transaction(PHOTO_STORE, "readonly");
      const req = tx.objectStore(PHOTO_STORE).getAll();
      req.onsuccess = () => { rows = Array.isArray(req.result) ? req.result : []; };
      req.onerror = () => { rows = []; };
      tx.oncomplete = () => resolve(rows);
      tx.onabort = () => resolve([]);
    } catch { resolve(0); }
  })).then((rows) => {
    let n = 0;
    (rows || []).forEach((r) => {
      if (!r || !Number.isInteger(r.slot) || r.slot < 0 || r.slot >= people.length || !r.file) return;
      let url = null;
      try { url = URL.createObjectURL(r.file); } catch { return; }
      const cur = people[r.slot];
      releasePreview(cur);
      people[r.slot] = {
        ...cur,
        img: url,
        imgW: Number(r.imgW) || 0,
        imgH: Number(r.imgH) || 0,
        file: r.file,
        mimeType: r.mimeType || "image/jpeg",
        originalW: Number(r.originalW) || 0,
        originalH: Number(r.originalH) || 0,
        printW: Number(r.printW) || 0,
        printH: Number(r.printH) || 0,
        reencoded: !!r.reencoded,
        lowRes: !!r.lowRes,
      };
      n += 1;
    });
    return n;
  }).catch(() => 0);
}

function toast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2600);
}

/* ---------- 생일: 숫자 8자리 ↔ 1960.03.05 ---------- */

function digitsOf(s) { return String(s || "").replace(/\D/g, "").slice(0, 8); }

function formatBirthDigits(d) {
  if (!d) return "";
  if (d.length <= 4) return d;
  if (d.length <= 6) return `${d.slice(0, 4)}.${d.slice(4)}`;
  return `${d.slice(0, 4)}.${d.slice(4, 6)}.${d.slice(6)}`;
}

function isValidYmd(y, m, d) {
  if (!(y >= 1900 && y <= 2100)) return false;
  if (!(m >= 1 && m <= 12)) return false;
  if (!(d >= 1 && d <= 31)) return false;
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}

function parseBirthDigits(d) {
  if (!d) return { ok: false, partial: true };
  if (d.length < 8) return { ok: false, partial: true };
  const y = +d.slice(0, 4), m = +d.slice(4, 6), dd = +d.slice(6, 8);
  if (!isValidYmd(y, m, dd)) return { ok: false, partial: false };
  return { ok: true, iso: `${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)}` };
}

function birthDisplay(p) {
  const d = p.birthInput || (p.birth ? String(p.birth).replace(/-/g, "") : "");
  return formatBirthDigits(digitsOf(d));
}

function fmtBirth(iso) {
  if (!iso) return "-";
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  return `${parts[0]}년 ${parseInt(parts[1], 10)}월 ${parseInt(parts[2], 10)}일`;
}
function fmtDot(iso) {
  if (!iso) return "-";
  const parts = String(iso).split("-");
  if (parts.length !== 3) return iso;
  return `${parts[0]}.${parts[1]}.${parts[2]}`;
}
/* 생일 양력/음력 — 카드·주문정보.txt·요약 모두 같은 표기를 씁니다. */
function calLabel(p) { return p && p.birthCal === "음" ? "음" : "양"; }
function birthWithCal(p) {
  const d = fmtDot(p.birth);
  return p.birth ? `${d} (${calLabel(p)})` : "-";
}
/* 유형마다 카드에 인쇄되는 값이 달라서 "채운 칸"의 기준도 달라집니다.
   1번은 이름, 2번은 호칭, 3번은 이름+생일이 있으면 그 가족의 카드가 완성됩니다. */
function isFilled(p) {
  const t = deckType;
  if (t === "name") return !!p.name.trim();
  if (t === "rel") return !!p.rel.trim();
  return !!(p.name.trim() && p.birth);
}
function filledCount() { return people.filter(isFilled).length; }
/* 주문정보.txt·요약에 들어가는 이름 (2번은 호칭이 대표) */
function displayName(p) {
  return deckType === "rel" ? (p.rel.trim() || p.name.trim()) : p.name.trim();
}
function anyInput() {
  return people.some((p) => p.name.trim() || p.rel.trim() || p.birthInput || p.job.trim() || p.trait.trim() || p.img);
}
function esc(s) { return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }

function avatarArt(index) {
  const skin = SKINS[index % SKINS.length];
  let hair = HAIRS[index % HAIRS.length];
  if (index === 0) hair = "#cfcfcf";
  if (index === 1) hair = "#9a9a9a";
  const cloth = CLOTHES[index % CLOTHES.length];
  return `<svg viewBox="0 0 200 260" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
    <rect width="200" height="260" fill="#eee3cb"/>
    <circle cx="100" cy="262" r="86" fill="${cloth}"/>
    <circle cx="100" cy="118" r="52" fill="${skin}"/>
    <path d="M48 118 a52 52 0 0 1 104 0 l0 -14 a52 40 0 0 0 -104 0 Z" fill="${hair}"/>
    <circle cx="82" cy="120" r="4.5" fill="#3a2a1e"/><circle cx="118" cy="120" r="4.5" fill="#3a2a1e"/>
    <path d="M86 142 q14 10 28 0" stroke="#3a2a1e" stroke-width="4" fill="none" stroke-linecap="round"/>
    <circle cx="66" cy="136" r="7" fill="#e8a58c" opacity=".55"/><circle cx="134" cy="136" r="7" fill="#e8a58c" opacity=".55"/>
  </svg>`;
}

/* Shared crop transform: same ratio math in editor and preview. */
function layoutPhoto(box) {
  const img = box.querySelector("img");
  if (!img) return;
  const idx = Number(box.dataset.index);
  const p = people[idx];
  if (!p || !p.img || !p.imgW) return;
  const r = box.getBoundingClientRect();
  if (r.width === 0) return;
  const base = Math.max(r.width / p.imgW, r.height / p.imgH);
  const scale = base * (p.zoom || 1);
  img.style.width = `${p.imgW * scale}px`;
  img.style.height = `${p.imgH * scale}px`;
  img.style.transform = `translate(calc(-50% + ${p.x * r.width}px), calc(-50% + ${p.y * r.height}px))`;
}
/* 지금 고치는 사람의 사진이 화면에 여러 장(같은 사진 찾기의 같은 카드 2장 등) 있으면 모두 함께 맞춥니다. */
function layoutCurrentPhotos() {
  document.querySelectorAll(`.face-photo[data-index="${current}"]`).forEach(layoutPhoto);
  refreshPhotoNotes();
}

/* ---------- 얼굴 자동 맞춤 (assets/facefit.js) ---------- */
const CARD_FRAME_ASPECT = 0.708 / 0.926;      // 아치 사진틀 가로/세로 (카드 폭 대비 70.8% × 92.6%)
const CARD_FRAME_INCH = (0.708 * 54) / 25.4;  // 사진틀 가로 (인치) — 실효 dpi 계산용
const DPI_WARN = 200, DPI_BAD = 150;
const DPI_AUTO_MIN = 160;                     // 자동 확대는 여기서 멈춤 (150 경계에 딱 걸리지 않게 여유)          // dd/cards.py 와 같은 기준
const BLUR_LIMIT = 80;                        // 흔들림 안내 (인쇄용 파일, 긴 변 800px 라플라시안 분산). 시험 사진 4장 기준 잠정값: 흔들린 사진 54, 어두운 실내 111

function fitPatch(p, k) {
  const f = p.faces[k];
  const r = window.DDFace.fit(f, p.faces.filter((_, i) => i !== k), {
    imgW: p.imgW, imgH: p.imgH, aspect: CARD_FRAME_ASPECT,
    faceFrac: 0.42, maxFrac: 0.72, centerY: 0.42,
    minFramePx: DPI_AUTO_MIN * CARD_FRAME_INCH, pxScale: (p.printW || p.originalW || p.imgW) / p.imgW,
  });
  return { zoom: r.zoom, x: r.x, y: r.y, faceIdx: k };
}

/* 사진을 올린 직후 한 번. 결과: "found" | "none" | "off"(얼굴 찾기를 못 씀) | "stale"(그새 사진이 바뀜) */
async function autoFitPhoto(idx, src) {
  if (!window.DDFace) { updatePerson(idx, { faceState: "off" }); refreshIfCurrent(idx); return "off"; }
  const p0 = people[idx];
  let r = await window.DDFace.detect(p0.file || src, p0.imgW);
  if (r.err === "image" && p0.file) r = await window.DDFace.detect(src, p0.imgW);
  const p = people[idx];
  if (!p || p.img !== src) return "stale";
  let patch = { faces: r.ok ? r.faces : null, sharp: r.sharp, faceState: !r.ok ? "off" : r.faces.length ? "found" : "none" };
  if (r.ok && r.pick >= 0) patch = { ...patch, ...fitPatch({ ...p, faces: r.faces }, r.pick) };
  updatePerson(idx, patch);
  refreshIfCurrent(idx);
  return patch.faceState;
}
function refreshIfCurrent(idx) {
  if (idx !== current) return;
  const z = document.getElementById("zoom");
  if (z) z.value = String(Math.round((people[idx].zoom || 1) * 100));
  layoutCurrentPhotos();
}

/* ---------- 사진 한꺼번에 올리기 (assets/bulk.js) ---------- */
function openBulk(files) {
  window.DDBulk.open({
    files,
    single: true,
    blurLimit: BLUR_LIMIT,
    toast,
    load: (file) => new Promise((resolve, reject) => loadPhoto(file, resolve, (msg) => reject(new Error(msg)))),
    targets: () => people.map((p, i) => {
      const who = (deckType === "rel" ? p.rel || p.name : p.name || p.rel).trim();
      return { id: i, label: `${i + 1}. ${who || `${i + 1}번 가족`}`, short: String(i + 1), has: !!p.img };
    }),
    existing: (i) => {
      const p = people[i];
      return { img: p.img, imgW: p.imgW, imgH: p.imgH, printW: p.printW, originalW: p.originalW,
               face: p.faces && p.faceIdx >= 0 ? p.faces[p.faceIdx] : null, sharp: p.sharp };
    },
    canAssign: () => "",
    apply: (list) => {
      list.forEach(({ photo, faces, faceIdx, sharp, target }) => {
        releasePreview(people[target]);
        let patch = { ...photo, zoom: 1, x: 0, y: 0, faces: faces || null, faceIdx: -1, sharp,
                      faceState: faces == null ? "off" : faceIdx >= 0 ? "found" : "none" };
        if (faceIdx >= 0) patch = { ...patch, ...fitPatch({ ...people[target], ...patch }, faceIdx) };
        updatePerson(target, patch);
        savePhotoToDraft(target);
      });
      current = Math.min(...list.map((x) => x.target));
      render();
      const none = list.filter((x) => x.faceIdx < 0).length;
      toast(`${list.length}명에게 사진을 넣었어요.${none ? ` 얼굴을 못 찾은 ${none}장은 드래그해 맞춰 주세요.` : " 가족 정보를 적어 주세요."}`);
    },
  });
}

function cardDpi(p) {
  return window.DDFace ? window.DDFace.framePx(p, CARD_FRAME_ASPECT) / CARD_FRAME_INCH : 0;
}
function photoNotesHTML(p) {
  if (!p || !p.img) return "";
  const out = [];
  if (p.faceState === "finding") out.push('<div class="ok-note show">얼굴을 찾고 있어요…</div>');
  if (p.faces && p.faces.length > 1) {
    out.push(`<div class="tool-row face-pick"><span class="zoom-label">이 사진에서 얼굴 ${p.faces.length}개를 찾았어요</span>
      <button class="btn small" type="button" id="next-face">다른 얼굴로 (${p.faceIdx + 1}/${p.faces.length})</button></div>`);
  }
  if (p.faceState === "none") out.push('<div class="warn show" role="status">얼굴을 찾지 못했어요. 카드 위에서 드래그해 얼굴을 가운데로 맞춰 주세요.</div>');
  const dpi = cardDpi(p);
  if (dpi && dpi < DPI_BAD) out.push('<div class="warn show" role="alert">사진이 작아 인쇄하면 흐릿하게 나와요. 원본 사진이나 이 분이 크게 나온 사진을 올려 주세요.</div>');
  else if (dpi && dpi < DPI_WARN) out.push('<div class="warn show" role="status">조금 흐리게 나올 수 있어요. 확대를 줄이거나 원본 사진을 올려 주세요.</div>');
  else if (p.lowRes) out.push(`<div class="warn show" role="alert">사진 해상도가 낮아요 (가로 ${p.originalW || p.imgW}px). 인쇄하면 흐릿하게 나올 수 있으니, 원본 사진을 올려 주세요.</div>`);
  else out.push('<div class="ok-note show">인쇄하기에 충분한 해상도예요.</div>');
  if (p.sharp != null && p.sharp < BLUR_LIMIT) out.push('<div class="warn show" role="status">사진이 흔들린 것 같아요. 더 선명한 사진이 있으면 바꿔 주세요.</div>');
  return out.join("");
}
function refreshPhotoNotes() {
  const box = document.getElementById("photo-notes");
  if (!box) return;
  box.innerHTML = photoNotesHTML(people[current]);
  const nb = document.getElementById("next-face");
  if (nb) nb.addEventListener("click", () => {
    const p = people[current];
    if (!p.faces || p.faces.length < 2) return;
    updatePerson(current, fitPatch(p, (p.faceIdx + 1) % p.faces.length));
    refreshIfCurrent(current);
  });
}
function layoutAllPhotos() {
  document.querySelectorAll(".face-photo").forEach(layoutPhoto);
}

/* 정보카드 값이 길면 말줄임 대신 살짝 작게 줄여서 실제 인쇄물처럼 한 줄에 넣습니다. */
function fitInfoValues() {
  /* 얼굴 명패·정보카드 이름 배지 — 인쇄물(dd/cardparts.plate_fit, cardlib.info_name_size)처럼
     넘치면 말줄임 대신 글자를 줄여 전부 보여 줍니다. */
  document.querySelectorAll(".face-card .fp-name, .info-card .ic-name-badge").forEach((el) => {
    if (!el.offsetWidth) return;
    const inline = el.dataset.baseSize || el.style.fontSize || "";
    el.dataset.baseSize = inline;
    el.style.fontSize = inline;
    const base = parseFloat(getComputedStyle(el).fontSize) || 0;
    const min = base * 0.5;
    let size = base;
    let guard = 0;
    while (el.scrollWidth > el.clientWidth + 1 && size > min && guard < 30) {
      size = Math.max(min, size - base * 0.03);
      el.style.fontSize = size + "px";
      guard += 1;
    }
  });
  document.querySelectorAll(".info-card .ic-row .v").forEach((el) => {
    if (!el.offsetWidth) return; // 화면에 없는 카드
    el.style.fontSize = "";
    const base = parseFloat(getComputedStyle(el).fontSize) || 0;
    const min = base * 0.62;
    let size = base;
    let guard = 0;
    while (el.scrollWidth > el.clientWidth + 1 && size > min && guard < 14) {
      size = Math.max(min, size - base * 0.05);
      el.style.fontSize = size + "px";
      guard += 1;
    }
  });
}

function facePhotoHTML(p, index, interactive) {
  const inner = p.img
    ? `<img src="${p.img}" alt="" draggable="false">${interactive ? '<div class="drag-hint">드래그해서 얼굴 위치 맞추기</div>' : ""}`
    : `<div class="placeholder">${avatarArt(index)}</div>`;
  return `<div class="face-photo${interactive ? "" : " static"}" data-index="${index}" data-interactive="${interactive ? 1 : 0}">${inner}</div>`;
}
/* 실제 인쇄물과 같은 카드. 3번(얼굴·정보 매칭)은 이름표 없이 얼굴만,
   1·2번(같은 사진 찾기)은 얼굴 아래에 이름 또는 호칭을 넣습니다(같은 카드 2장씩). */
function faceCardHTML(p, index, interactive) {
  const badge = typeMeta().badge;
  const text = badge === "name" ? p.name.trim() : badge === "rel" ? p.rel.trim() : "";
  const plate = badge
    ? `<div class="fp-name"${text.length >= 6 ? ' style="font-size:9.6cqw"' : ""}>${esc(text || (badge === "name" ? "이름" : "호칭"))}</div>`
    : "";
  return `<div class="dcard face-card">
    <div class="card-rim"></div>
    ${facePhotoHTML(p, index, interactive)}
    ${plate}
  </div>`;
}
/* 이름 길이에 맞춘 배지 글자 크기 (인쇄물과 같은 축소 방식) */
function nameFontSize(name) {
  const n = (name || "").trim().length;
  if (n >= 6) return "10.2cqw";
  if (n === 5) return "11.4cqw";
  if (n === 4) return "12.4cqw";
  return "";
}
function infoRowsHTML(p) {
  const rows = [["생일", birthWithCal(p)]];
  if (p.rel.trim()) rows.push(["관계", p.rel.trim()]);
  if (p.job.trim()) rows.push(["직업", p.job.trim()]);
  if (p.trait.trim()) rows.push(["특징", p.trait.trim()]);
  return rows.map(([k, v]) => `<div class="ic-row"><span class="k">${esc(k)}</span><span class="v"${k === "생일" ? " data-info-birth" : ""}>${esc(v)}</span></div>`).join("");
}
function infoCardHTML(p) {
  const name = (p.name || "").trim();
  const fs = nameFontSize(name);
  const nameStyle = fs ? ` style="font-size:${fs}"` : "";
  return `<div class="dcard info-card">
    <div class="card-rim"></div>
    <div class="ic-in">
      <div class="ic-name-badge"${nameStyle}>${esc(name || "이름")}</div>
      <div class="ic-rows">
        ${infoRowsHTML(p)}
      </div>
    </div>
  </div>`;
}
/* 입력이 없는 칸은 이렇게 질문 카드로 채워집니다 (10쌍 = 20장은 그대로). */
function questionCardHTML() {
  return `<div class="dcard q-card">
    <div class="card-rim"></div>
    <div class="q-in">
      <div class="q-mark" aria-hidden="true">?</div>
      <div class="q-label">질문 카드</div>
      <div class="q-sub">남는 칸은 질문 카드로</div>
    </div>
  </div>`;
}
function backCardHTML() {
  return `<div class="dcard back-card"><img class="back-art" src="assets/card-back.png" alt="디어도란 카드 뒷면"></div>`;
}

/* ---------- rendering ---------- */

function renderSteps() {
  stepsNav.innerHTML = [1, 2, 3].map((n) => {
    const label = n === 1 ? "가족 편집" : n === 2 ? "전체 미리보기" : "확인 · 제출";
    const cls = `step${step === n ? " on" : ""}${step > n || step === 4 ? " done" : ""}`;
    return `<div class="${cls}"><span class="n">${n}</span>${label}</div>`;
  }).join("");
}

function render() {
  renderSteps();
  const person = people[current];
  const filled = filledCount();
  const missing = people.map((p, i) => (isFilled(p) ? null : i)).filter((v) => v !== null);

  if (step === 1) {
    const t = typeMeta();
    app.innerHTML = `
    <section aria-label="가족 편집">
      <div class="type-pick">
        <div class="tp-head"><h2>카드 유형</h2><span>한 가지를 고르면 미리보기 카드가 그 유형으로 바뀝니다.</span></div>
        <div class="tp-list" role="radiogroup" aria-label="카드 유형">
          ${DECK_TYPES.map((d) => `<button type="button" role="radio" aria-checked="${deckType === d.id}" class="tp${deckType === d.id ? " on" : ""}" data-type="${d.id}">
            <span class="tp-radio" aria-hidden="true"></span>
            <span class="tp-body">
              <span class="tp-name">${d.label}</span>
              <span class="tp-comp">${d.comp}</span>
              <span class="tp-desc">${d.desc} <em>${d.forWhom}</em></span>
            </span>
          </button>`).join("")}
        </div>
      </div>
      <div class="progress-line"><h2>가족 구성원 10명</h2><span class="count">${filled} / 10명 입력 완료</span></div>
      <div class="bulk-box">
        <h3>사진 한꺼번에 올리기</h3>
        <p>가족 사진 여러 장(단체사진도 괜찮아요)을 한 번에 올리면 얼굴을 찾아 모아 드려요. 얼굴을 눌러 몇 번 가족인지 고르면 카드에 맞춰 들어가요.</p>
        <label class="btn small primary" for="bulk-input">사진 여러 장 고르기</label>
        <input class="hidden-file" type="file" id="bulk-input" accept="image/*" multiple aria-label="사진 여러 장 올리기">
      </div>
      <div class="example-row">
        <button class="btn small ghost" type="button" id="fill-sample">예시로 채워보기</button>
        <button class="btn small ghost" type="button" id="clear-all" ${anyInput() ? "" : "disabled"}>모두 비우기</button>
        <span class="min-note">총 20장(10쌍)이 기본 구성이에요 · 1명만 입력해도 되고, 남는 칸은 질문 카드로 채워 드려요</span>
      </div>
      <div class="chips" role="tablist" aria-label="구성원 선택">
        ${people.map((p, i) => `<button type="button" role="tab" aria-selected="${i === current}" class="chip${isFilled(p) ? " filled" : ""}${i === current ? " on" : ""}" data-chip="${i}"><span class="dot"></span>${i + 1}. ${esc(p.name.trim() || "이름 없음")}</button>`).join("")}
      </div>
      <div class="editor">
        <div class="preview-col">
          <div class="pair-labels"><span>얼굴 카드</span><span>${t.id === "match" ? "정보 카드" : "같은 카드 2장"}</span></div>
          <div class="pair">${faceCardHTML(person, current, true)}${t.id === "match" ? infoCardHTML(person) : faceCardHTML(person, current, false)}</div>
          <div class="photo-tools">
            <h3>사진 맞추기</h3>
            <p class="help">사진을 올리면 얼굴을 찾아 자동으로 맞춰 드려요. 마음에 들지 않으면 카드 위에서 드래그하거나 아래 슬라이더로 크기를 조절하세요.</p>
            <div class="tool-row">
              <label class="btn primary" for="file-input">사진 올리기</label>
              ${person.img ? `<button class="btn small" type="button" id="remove-photo">사진 지우기</button>` : ""}
              <input class="hidden-file" type="file" id="file-input" accept="image/*" aria-label="가족 사진 올리기">
            </div>
            <div class="tool-row">
              <label class="zoom-label" for="zoom">확대</label>
              <input type="range" id="zoom" min="100" max="800" step="1" value="${Math.round(person.zoom * 100)}" ${person.img ? "" : "disabled"}>
              <button class="btn small ghost" type="button" id="reset-crop" ${person.img ? "" : "disabled"}>처음 위치로</button>
            </div>
            <div id="photo-notes">${photoNotesHTML(person)}</div>
          </div>
        </div>
        <div class="form-card">
          <h3>${current + 1}번째 가족 정보</h3>
          <p class="sub">${t.id === "match" ? "적어 주신 그대로 카드에 인쇄됩니다. 오타가 없는지 한 번 더 봐 주세요." : `이 유형은 카드에 <b>${t.id === "name" ? "이름" : "호칭"}</b>만 인쇄됩니다. 사진과 함께 확인해 주세요.`}</p>
          <div class="two-col">
            <div class="field${showErrors && t.id !== "rel" && !person.name.trim() ? " invalid" : ""}">
              <label for="in-name">이름 ${t.id === "rel" ? '<span class="opt">(선택)</span>' : '<span class="req">*</span>'}</label>
              <input type="text" id="in-name" autocomplete="off" placeholder="예) 김복순" value="${esc(person.name)}">
              <div class="hint">${t.id === "name" ? "카드에는 이 이름만 인쇄돼요." : t.id === "rel" ? "주문 확인용으로만 쓰고, 카드에는 인쇄되지 않아요." : ""}</div>
              <div class="err">이름을 적어 주세요.</div>
            </div>
            ${t.id === "name" ? "" : `<div class="field${showErrors && t.id === "rel" && !person.rel.trim() ? " invalid" : ""}">
              <label for="in-rel">${t.id === "rel" ? "호칭" : "관계"} ${t.id === "rel" ? '<span class="req">*</span>' : '<span class="opt">(선택)</span>'}</label>
              <input type="text" id="in-rel" autocomplete="off" placeholder="예) 할머니" value="${esc(person.rel)}">
              <div class="hint">${t.id === "rel" ? "카드에는 이 호칭만 인쇄돼요." : "카드 정보 줄에 인쇄돼요. 비워 두셔도 됩니다."}</div>
              <div class="err">${t.id === "rel" ? "호칭을 적어 주세요." : "관계를 적어 주세요."}</div>
            </div>`}
          </div>
          ${t.id !== "match" ? "" : `<div class="field${showErrors && !person.birth ? " invalid" : ""}">
            <label for="in-birth">생일 <span class="req">*</span></label>
            <div class="birth-row">
              <input type="text" id="in-birth" inputmode="numeric" autocomplete="off" maxlength="10" value="${esc(birthDisplay(person))}" placeholder="예) 19600305 (숫자 8자리)">
              <div class="cal-toggle" role="group" aria-label="생일 기준">
                <button type="button" class="cal-btn${calLabel(person) === "양" ? " on" : ""}" data-cal="양" aria-pressed="${calLabel(person) === "양"}">양력</button>
                <button type="button" class="cal-btn${calLabel(person) === "음" ? " on" : ""}" data-cal="음" aria-pressed="${calLabel(person) === "음"}">음력</button>
              </div>
            </div>
            <div class="birth-msg" id="birth-msg" role="status" aria-live="polite"></div>
            <div class="hint">숫자 8자리를 적으면 <b>1960.03.05</b>처럼 카드에 표시돼요. 음력 생일이면 <b>음력</b>을 골라 주세요.</div>
            <div class="err">생일을 적어 주세요.</div>
          </div>
          <div class="field">
            <label for="in-job">직업 <span class="opt">(선택)</span></label>
            <input type="text" id="in-job" autocomplete="off" placeholder="예) 전직 초등학교 교사" value="${esc(person.job)}">
          </div>
          <div class="field">
            <label for="in-trait">특징 한 줄 <span class="opt">(선택)</span> <span class="char-count">${person.trait.length}/24</span></label>
            <input type="text" id="in-trait" autocomplete="off" maxlength="24" placeholder="예) 노래를 아주 잘 부르심" value="${esc(person.trait)}">
            <div class="trait-tags" role="group" aria-label="특징 추천 태그">
              ${TRAIT_TAGS.map((tg) => `<button type="button" class="tag${person.trait === tg ? " on" : ""}" data-tag="${esc(tg)}">${esc(tg)}</button>`).join("")}
            </div>
            <div class="hint">게임할 때 힌트가 되는 한 줄이면 충분해요. 위 태그를 누르면 바로 들어가요.</div>
          </div>`}
          <div class="nav-row">
            <button class="btn" type="button" id="prev-person" ${current === 0 ? "disabled" : ""}>← 이전</button>
            <span class="spacer"></span>
            <button class="btn" type="button" id="next-person" ${current === people.length - 1 ? "disabled" : ""}>다음 →</button>
            <button class="btn primary" type="button" id="to-preview">전체 미리보기</button>
          </div>
        </div>
      </div>
    </section>`;
    bindStep1();
  } else if (step === 2) {
    const t = typeMeta();
    if (t.id !== "match" && viewMode === "info") viewMode = "face";
    const left = MAX_PEOPLE - filled;
    const views = t.id === "match"
      ? [["face", "얼굴 카드"], ["info", "정보 카드"], ["back", "뒷면"]]
      : [["face", typeBadgeLabel() + " 카드"], ["back", "뒷면"]];
    const gridTitle = viewMode === "back"
      ? "카드 뒷면 (20장 공통)"
      : viewMode === "info"
        ? "정보 카드 10장"
        : t.id === "match" ? "얼굴 카드 10장" : `${typeBadgeLabel()} 카드 10종 — 같은 카드 2장씩, 총 20장`;
    app.innerHTML = `
    <section aria-label="전체 미리보기">
      <div class="grid-head">
        <h2>${gridTitle}</h2>
        <div class="view-toggle" role="group" aria-label="미리보기 종류">
          ${views.map(([m, l]) => `<button type="button" class="${viewMode === m ? "on" : ""}" data-view="${m}">${l}</button>`).join("")}
        </div>
      </div>
      ${left > 0 ? `<div class="missing-banner show">${filled}명 입력 완료 · 남는 ${left}칸은 <b>질문 카드</b>로 채워져 총 20장을 맞춰 드려요. (1명만 입력해도 제출할 수 있어요)${missing.length ? `<br><span class="mb-sub">아직 비어 있는 칸: ${missing.map((i) => `${i + 1}번째`).join(", ")} — 카드를 눌러 입력할 수 있어요.</span>` : ""}</div>` : ""}
      <div class="card-grid">
        ${people.map((p, i) => {
          const filledCard = isFilled(p);
          const inner = !filledCard && viewMode !== "back"
            ? questionCardHTML()
            : viewMode === "face" ? faceCardHTML(p, i, false) : viewMode === "info" ? infoCardHTML(p) : backCardHTML();
          const cardName = filledCard ? (t.id === "rel" ? p.rel : p.name).trim() : "";
          const per = t.id === "match" ? "" : " ×2";
          return `<button type="button" class="grid-item" data-edit="${i}" aria-label="${i + 1}번째 ${filledCard ? esc(cardName) + " 편집하기" : "질문 카드 자리 — 눌러서 입력하기"}">
            ${inner}
            <div class="gi-name">${i + 1}. ${filledCard ? esc(cardName) + per : "질문 카드" + per}</div>
          </button>`;
        }).join("")}
      </div>
      <p class="spec-note">카드 크기 54 × 86mm · 스노우지 300g · 양면 무광 코팅 — 카드를 누르면 그 가족의 편집 화면으로 돌아갑니다.</p>
      <div class="nav-row">
        <button class="btn" type="button" id="back-edit">← 편집으로 돌아가기</button>
        <span class="spacer"></span>
        <button class="btn primary" type="button" id="to-submit">확인하고 제출하기 →</button>
      </div>
    </section>`;
    bindStep2(missing);
  } else if (step === 3) {
    const t = typeMeta();
    const left = MAX_PEOPLE - filled;
    const rows = people.map((p, i) => {
      if (!isFilled(p)) return "";
      const who = t.id === "rel"
        ? `${esc(p.rel)}${p.name ? ` (${esc(p.name)})` : ""}`
        : `${esc(p.name)}${p.rel ? ` (${esc(p.rel)})` : ""}`;
      const detail = t.id === "match"
        ? `${esc(fmtBirth(p.birth))}${p.birth ? ` (${calLabel(p)})` : ""}${p.job ? ` · ${esc(p.job)}` : ""}${p.trait ? ` · ${esc(p.trait)}` : ""}`
        : "같은 카드 2장";
      return `<tr><th>${i + 1}. ${who}</th><td>${detail}${p.img ? " · 사진 등록됨" : " · 기본 그림"}</td></tr>`;
    }).join("");
    const productLine = t.id === "match"
      ? "디어 도란 가족 메모리 게임 — 얼굴·정보 매칭 (무명 얼굴 카드 10장 + 정보 카드 10장 · 총 20장)"
      : `디어 도란 가족 메모리 게임 — 같은 사진 찾기 (${typeBadgeLabel()}) (얼굴 카드 10종 × 2장 · 총 20장)`;
    app.innerHTML = `
    <section aria-label="확인 및 제출">
      <div class="progress-line"><h2>제출 전 마지막 확인</h2></div>
      <ul class="check-list">
        <li><span class="ck">✓</span><span>${filled}명 사진의 얼굴 위치와 크기를 미리보기에서 직접 맞췄습니다.</span></li>
        <li><span class="ck">✓</span><span>이름 · 호칭 · 정보의 오타를 확인했습니다. 제출 후에는 적은 그대로 인쇄됩니다.</span></li>
        <li><span class="ck">✓</span><span>올려 주신 사진과 정보는 제작에만 쓰이며, 배송 완료 후 30일 안에 영구 삭제됩니다.</span></li>
      </ul>
      <table class="summary-table" aria-label="주문 요약"><tbody>
        <tr><th>상품</th><td>${productLine}</td></tr>
        <tr><th>유형</th><td>${t.label} — ${t.comp}</td></tr>
        <tr><th>구성</th><td>입력한 가족 ${filled}명${left > 0 ? ` + 질문 카드 ${left}쌍 (남는 칸)` : ""}</td></tr>
        ${rows}
      </tbody></table>
      <div class="confirm-box">
        <label><input type="checkbox" id="confirm" ${confirmed ? "checked" : ""}><span>미리보기에서 완성 카드 20장을 모두 확인했고, 이 내용 그대로 제작에 동의합니다.</span></label>
        <p class="fine">확인 후 제출하면 사진과 정보가 그대로 저장되고 주문번호가 발급됩니다. 스마트스토어에서 주문할 때 주문 메모에 이 주문번호를 입력해 주세요. 미리보기와 다르게 인쇄된 경우에만 재제작해 드립니다.</p>
      </div>
      ${submitError ? `<div class="submit-error" role="alert">${esc(submitError)}</div>` : ""}
      <div class="nav-row">
        <button class="btn" type="button" id="back-preview">← 미리보기로</button>
        <span class="spacer"></span>
        <button class="btn primary" type="button" id="do-submit" ${confirmed && !submitting ? "" : "disabled"}>${submitting ? `저장 중… (${submitDone}/${submitTotal || 0})` : "제출하고 주문번호 받기"}</button>
      </div>
      ${submitting ? `<div class="submit-progress" role="status" aria-live="polite">
        <div class="bar" aria-hidden="true"><span style="width:${submitPercent()}%"></span></div>
        <p class="spec-note">${esc(submitProgress || "사진을 인쇄용 크기로 정리해 저장하고 있어요.")}<br>사진 장수에 따라 30초~2분 걸릴 수 있어요. 이 화면을 닫지 말고 기다려 주세요.</p>
      </div>` : ""}
    </section>`;
    bindStep3();
  } else if (step === 4 && done) {
    app.innerHTML = `
    <section aria-label="제출 완료">
      <div class="done-hero">
        <div class="seal">✓</div>
        <h2>주문번호가 발급됐어요</h2>
        <p style="color: var(--ink-soft); margin: 0;">사진과 정보가 안전하게 저장됐어요. 여기까지 하시면 됩니다. 아래 주문번호만 기억해 주세요.</p>
        <div class="order-no">${esc(done.orderNo)}</div>
        <div class="done-steps">
          <div class="ds"><b>1</b><span>스마트스토어에서 <strong>디어 도란 가족 메모리 게임</strong>을 주문할 때, <strong>주문 메모에 위 주문번호를 입력</strong>해 주세요. 주문번호가 없으면 제작을 시작할 수 없어요.</span></div>
          <div class="ds"><b>2</b><span>주문번호와 결제가 확인되면 시안 확인 없이 바로 제작에 들어갑니다. 방금 확인하신 미리보기가 곧 완성본이에요.</span></div>
          <div class="ds"><b>3</b><span>내용을 바꾸고 싶으면 제출 후 24시간 안에 주문번호와 함께 문의해 주세요.</span></div>
        </div>
        <div class="nav-row" style="justify-content: center; max-width: 520px; margin-left: auto; margin-right: auto;">
          <button class="btn" type="button" id="copy-order">주문 내용 복사하기</button>
          <button class="btn ghost" type="button" id="restart">처음부터 다시 편집</button>
        </div>
      </div>
    </section>`;
    document.getElementById("copy-order").addEventListener("click", copyOrderSummary);
    document.getElementById("restart").addEventListener("click", () => {
      people.forEach(releasePreview);
      clearDraft();
      people = emptyPeople();
      current = 0; confirmed = false; done = null; submitError = ""; showErrors = false;
      submitTotal = 0; submitDone = 0; submitProgress = "";
      goStep(1);
    });
  }
  requestAnimationFrame(() => { layoutAllPhotos(); fitInfoValues(); });
  scheduleDraftSave();
}

/* 입력 중에는 render() 를 부르지 않고, 지금 보고 있는 정보카드 미리보기·칩 이름표·
   글자수만 그 자리에서 고칩니다 (모바일 한글 IME가 끊기지 않도록). */
function syncInfoPreview() {
  const p = people[current];
  if (!p) return;
  const card = document.querySelector(".preview-col .info-card");
  if (card) {
    const badge = card.querySelector(".ic-name-badge");
    if (badge) {
      const name = p.name.trim();
      badge.textContent = name || "이름";
      badge.style.fontSize = nameFontSize(name);
    }
    const rows = card.querySelector(".ic-rows");
    if (rows) rows.innerHTML = infoRowsHTML(p);
  }
  const cc = document.querySelector(".form-card .char-count");
  if (cc) cc.textContent = `${p.trait.length}/24`;
  const chip = document.querySelector(`[data-chip="${current}"]`);
  if (chip) {
    chip.innerHTML = `<span class="dot"></span>${current + 1}. ${esc(p.name.trim() || p.rel.trim() || "이름 없음")}`;
    chip.classList.toggle("filled", isFilled(p));
  }
  const plates = document.querySelectorAll(".preview-col .face-card .fp-name");
  if (plates.length) {
    const badge = typeMeta().badge;
    const txt = badge === "name" ? p.name.trim() : p.rel.trim();
    plates.forEach((el) => {
      el.textContent = txt || (badge === "name" ? "이름" : "호칭");
      el.style.fontSize = txt.length >= 6 ? "9.6cqw" : "";
    });
  }
  const count = document.querySelector(".progress-line .count");
  if (count) count.textContent = `${filledCount()} / 10명 입력 완료`;
  const clearAll = document.getElementById("clear-all");
  if (clearAll) clearAll.disabled = !anyInput();
  requestAnimationFrame(fitInfoValues);
}

function goStep(n) { step = n; window.scrollTo({ top: 0, behavior: "smooth" }); render(); }

function submitPercent() {
  if (!submitTotal) return 8;
  return Math.min(100, Math.max(8, Math.round((submitDone / submitTotal) * 100)));
}
function updatePerson(i, patch) {
  people[i] = { ...people[i], ...patch };
  draftDirty = true;
  scheduleDraftSave();
}

/* 사진 미리보기는 blob URL로 들고 있으므로, 교체·삭제 시 반환해 메모리를 돌려줍니다. */
function releasePreview(p) {
  if (p && typeof p.img === "string" && p.img.indexOf("blob:") === 0) {
    try { URL.revokeObjectURL(p.img); } catch { /* 무시 */ }
  }
}

/* ---------- step 1 bindings ---------- */

function refreshBirthMsg() {
  const el = document.getElementById("in-birth");
  const msg = document.getElementById("birth-msg");
  const p = people[current];
  if (!msg) return;
  const d = el ? digitsOf(el.value) : digitsOf(p.birthInput);
  const res = parseBirthDigits(d);
  if (res.ok) {
    msg.textContent = `${fmtDot(res.iso)} (${calLabel(p)})로 카드에 표시돼요.`;
    msg.className = "birth-msg ok";
  } else if (res.partial) {
    msg.textContent = d ? `숫자 ${8 - d.length}자리를 더 적어 주세요.` : "";
    msg.className = "birth-msg";
  } else {
    msg.textContent = "생일이 올바르지 않아요. 월·일을 확인해 주세요. (예: 19600305)";
    msg.className = "birth-msg bad";
  }
}

function bindStep1() {
  const person = people[current];

  document.querySelectorAll("[data-type]").forEach((b) => b.addEventListener("click", () => {
    const id = b.dataset.type;
    if (id === deckType) return;
    deckType = id;
    if (viewMode === "info" && id !== "match") viewMode = "face";
    showErrors = false;
    draftDirty = true;
    scheduleDraftSave();
    render();
    toast(`카드 유형을 "${typeMeta().label}"로 바꿨어요.`);
  }));

  document.querySelectorAll("[data-chip]").forEach((b) => b.addEventListener("click", () => { current = Number(b.dataset.chip); draftDirty = true; scheduleDraftSave(); render(); }));
  document.getElementById("prev-person").addEventListener("click", () => { if (current > 0) { current -= 1; draftDirty = true; scheduleDraftSave(); render(); } });
  document.getElementById("next-person").addEventListener("click", () => { if (current < people.length - 1) { current += 1; draftDirty = true; scheduleDraftSave(); render(); } });

  const sampleBtn = document.getElementById("fill-sample");
  if (sampleBtn) sampleBtn.addEventListener("click", () => {
    if (anyInput() && !window.confirm("지금 적어 둔 내용이 있어요. 예시 가족 10명으로 바꾸면 지금 내용은 지워져요. 바꿀까요?")) return;
    people.forEach(releasePreview);
    void clearPhotoStore();
    people = SAMPLE_PEOPLE.map((p) => ({ ...p }));
    current = 0; showErrors = false; draftDirty = true; saveDraftNow();
    render();
    toast("예시 가족 10명을 채웠어요. 마음껏 고쳐 보세요.");
  });
  const clearBtn = document.getElementById("clear-all");
  if (clearBtn) clearBtn.addEventListener("click", () => {
    if (!anyInput()) { toast("지울 내용이 없어요."); return; }
    if (!window.confirm("적어 둔 내용과 올린 사진을 모두 지우고 빈 칸 10개로 되돌릴까요?")) return;
    people.forEach(releasePreview);
    void clearPhotoStore();
    people = emptyPeople();
    current = 0; showErrors = false; draftDirty = true; saveDraftNow();
    render();
    toast("모두 비웠어요.");
  });

  document.getElementById("to-preview").addEventListener("click", () => {
    const n = filledCount();
    if (n < MIN_PEOPLE) {
      showErrors = true;
      render();
      toast(`한 가족 이상 입력하면 전체 미리보기를 볼 수 있어요. (지금 ${n}명)`);
      return;
    }
    goStep(2);
  });

  // Typing never re-renders (Korean IME + photo preview must stay alive).
  const bindText = (id, key, max) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener("input", () => {
      const v = max ? el.value.slice(0, max) : el.value;
      if (max && el.value !== v) el.value = v;
      updatePerson(current, { [key]: v });
      const field = el.closest(".field");
      if (field && showErrors) field.classList.toggle("invalid", !v.trim());
      syncInfoPreview();
    });
  };
  bindText("in-name", "name");
  bindText("in-rel", "rel");
  bindText("in-job", "job");
  bindText("in-trait", "trait", 24);

  // 생일: 숫자만 받아 1989.12.18 로 보여 주고, 8자리가 유효할 때만 카드에 반영합니다.
  const birthEl = document.getElementById("in-birth");
  if (birthEl) {
    birthEl.addEventListener("input", () => {
      const d = digitsOf(birthEl.value);
      const shown = formatBirthDigits(d);
      if (birthEl.value !== shown) {
        birthEl.value = shown;
        try { birthEl.setSelectionRange(shown.length, shown.length); } catch { /* 무시 */ }
      }
      const res = parseBirthDigits(d);
      updatePerson(current, { birthInput: d, birth: res.ok ? res.iso : "" });
      const field = birthEl.closest(".field");
      if (field && showErrors) field.classList.toggle("invalid", !res.ok);
      refreshBirthMsg();
      syncInfoPreview();
    });
    refreshBirthMsg();
  }

  // 양력/음력 토글 — 누르면 정보카드 미리보기가 바로 바뀝니다(리렌더 없이).
  document.querySelectorAll("[data-cal]").forEach((b) => b.addEventListener("click", () => {
    const cal = b.dataset.cal;
    if (calLabel(people[current]) === cal) return;
    updatePerson(current, { birthCal: cal });
    document.querySelectorAll("[data-cal]").forEach((x) => {
      const on = x.dataset.cal === cal;
      x.classList.toggle("on", on);
      x.setAttribute("aria-pressed", on ? "true" : "false");
    });
    refreshBirthMsg();
    syncInfoPreview();
  }));

  // 특징 추천 태그 — 누르면 입력칸·글자수·카드가 바로 바뀝니다.
  document.querySelectorAll("[data-tag]").forEach((b) => b.addEventListener("click", () => {
    const tag = b.dataset.tag;
    const next = people[current].trait === tag ? "" : tag.slice(0, 24);
    updatePerson(current, { trait: next });
    const input = document.getElementById("in-trait");
    if (input) input.value = next;
    document.querySelectorAll("[data-tag]").forEach((x) => x.classList.toggle("on", x.dataset.tag === next));
    syncInfoPreview();
  }));

  const bulkInput = document.getElementById("bulk-input");
  if (bulkInput) bulkInput.addEventListener("change", () => {
    const files = Array.from(bulkInput.files || []);
    bulkInput.value = "";
    if (!files.length || !window.DDBulk) return;
    if (loadingPhoto) { toast("사진을 정리하고 있어요. 잠시만 기다려 주세요."); return; }
    openBulk(files);
  });

  const fileInput = document.getElementById("file-input");
  fileInput.addEventListener("change", () => {
    const file = fileInput.files && fileInput.files[0];
    fileInput.value = "";
    if (!file) return;
    if (loadingPhoto) { toast("사진을 정리하고 있어요. 잠시만 기다려 주세요."); return; }
    loadingPhoto = true;
    const idx = current;
    toast("사진을 인쇄용으로 정리하고 있어요…");
    loadPhoto(
      file,
      (result) => {
        loadingPhoto = false;
        releasePreview(people[idx]);
        updatePerson(idx, { ...result, zoom: 1, x: 0, y: 0, faces: null, faceIdx: -1, sharp: null, faceState: "finding" });
        render();
        savePhotoToDraft(idx);
        toast("얼굴을 찾고 있어요…");
        autoFitPhoto(idx, result.img).then((st) => {
          if (st === "found") toast("얼굴을 찾아 맞췄어요. 필요하면 드래그·확대로 고쳐 주세요.");
          else if (st === "none") toast("얼굴을 찾지 못했어요. 드래그해서 얼굴을 맞춰 주세요.");
          else if (st === "off") toast("사진이 올라갔어요. 드래그해서 얼굴을 맞춰 주세요.");
        });
      },
      (msg) => {
        loadingPhoto = false;
        toast(msg);
      }
    );
  });
  const removeBtn = document.getElementById("remove-photo");
  if (removeBtn) removeBtn.addEventListener("click", () => {
    releasePreview(people[current]);
    updatePerson(current, { img: null, imgW: 0, imgH: 0, file: null, mimeType: "image/jpeg", originalW: 0, originalH: 0, printW: 0, printH: 0, reencoded: false, zoom: 1, x: 0, y: 0, lowRes: false, faces: null, faceIdx: -1, sharp: null, faceState: "" });
    deletePhotoFromDraft(current);
    render();
  });
  const zoom = document.getElementById("zoom");
  if (zoom) zoom.addEventListener("input", (e) => {
    updatePerson(current, { zoom: parseInt(e.target.value, 10) / 100 });
    layoutCurrentPhotos();
  });
  const resetBtn = document.getElementById("reset-crop");
  if (resetBtn) resetBtn.addEventListener("click", () => {
    updatePerson(current, { zoom: 1, x: 0, y: 0 });
    const z = document.getElementById("zoom");
    if (z) z.value = "100";
    layoutCurrentPhotos();
  });

  refreshPhotoNotes();

  // Drag to position the face (pointer events, ratio offsets — same math as preview).
  const box = document.querySelector(".face-photo");
  if (box && person.img) {
    let drag = null;
    box.addEventListener("pointerdown", (e) => {
      const r = box.getBoundingClientRect();
      /* people[current] 는 updatePerson 때마다 새 객체로 바뀌므로, 바인딩 때 잡아 둔 person 이 아니라
         지금 값에서 시작해야 두 번째 드래그부터 사진이 처음 위치로 튀지 않습니다. */
      const now = people[current];
      drag = { startX: e.clientX, startY: e.clientY, ox: now.x || 0, oy: now.y || 0, bw: r.width || 1, bh: r.height || 1 };
      box.setPointerCapture(e.pointerId);
    });
    box.addEventListener("pointermove", (e) => {
      if (!drag) return;
      updatePerson(current, { x: drag.ox + (e.clientX - drag.startX) / drag.bw, y: drag.oy + (e.clientY - drag.startY) / drag.bh });
      layoutCurrentPhotos();
    });
    const end = () => { drag = null; };
    box.addEventListener("pointerup", end);
    box.addEventListener("pointercancel", end);
  }
}

function bindStep2(missing) {
  document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => { viewMode = b.dataset.view; render(); }));
  document.querySelectorAll("[data-edit]").forEach((b) => b.addEventListener("click", () => { current = Number(b.dataset.edit); goStep(1); }));
  document.getElementById("back-edit").addEventListener("click", () => goStep(1));
  document.getElementById("to-submit").addEventListener("click", () => {
    const n = filledCount();
    if (n < MIN_PEOPLE) {
      showErrors = true;
      toast(`한 가족 이상 입력해야 제출할 수 있어요. (지금 ${n}명)`);
      return;
    }
    submitError = "";
    goStep(3);
  });
}

function bindStep3() {
  document.getElementById("confirm").addEventListener("change", (e) => { confirmed = e.target.checked; render(); });
  document.getElementById("back-preview").addEventListener("click", () => goStep(2));
  document.getElementById("do-submit").addEventListener("click", submitOrder);
}

/* ---------- photo loading (mobile memory first) ----------
   Every photo is decoded once, then:
   - preview  : long edge ≤1536px, JPEG q0.82, kept as a blob URL for display
                (a data URL would hold another copy in the JS heap).
   - print    : long edge ≤2400px, JPEG q0.90 (~0.8–1.5MB). A 54×86mm card
                prints at 300dpi from ~1600–2000px, so 2400px leaves margin.
                Photos already ≤2400px, ≤2MB and JPEG/PNG are sent unchanged.
   Both canvases are filled with the card's cream (#F1EAD9) first: a cutout PNG
   has transparent pixels, and JPEG has no alpha, so without the fill every
   transparent area would turn black in the preview and in the print file.
   The decoded bitmap and each canvas are released before the next step. */

const PHOTO_BG = "#F1EAD9";   // 실물 아치 사진틀 배경 크림
const MAX_PREVIEW_EDGE = 1536;
const MAX_PRINT_EDGE = 2400;
const PRINT_JPEG_QUALITY = 0.9;
const PREVIEW_JPEG_QUALITY = 0.82;
const KEEP_AS_IS_MAX_BYTES = 2 * 1024 * 1024;
const KEEP_AS_IS_TYPE = /^image\/(jpeg|png)$/;
const PHOTO_TYPE_ERROR = "사진 파일이 아니에요. JPG·PNG 사진을 골라 주세요.";
const HEIC_ERROR = "이 사진은 브라우저에서 열 수 없어요. 아이폰 HEIC 사진이면 사진 앱에서 'JPG로 복사'하거나, 설정 › 카메라 › 포맷을 '높은 호환성'으로 바꾸고 다시 올려 주세요.";
const DECODE_ERROR = "사진을 열지 못했어요. JPG 사진으로 다시 저장해 올려 주세요.";

function canvasToBlob(canvas, type, quality) {
  return new Promise((resolve) => {
    if (!canvas.toBlob) { resolve(null); return; }
    try { canvas.toBlob((b) => resolve(b), type, quality); } catch { resolve(null); }
  });
}

function loadPhoto(file, doneCb, failCb) {
  const fail = (msg) => { if (typeof failCb === "function") failCb(msg); else alert(msg); };
  if (!file) { fail(DECODE_ERROR); return; }
  const type = (file.type || "").toLowerCase();
  if (type === "image/heic" || type === "image/heif") { fail(HEIC_ERROR); return; }
  if (type && type.indexOf("image/") !== 0) { fail(PHOTO_TYPE_ERROR); return; }

  let objectUrl = "";
  try { objectUrl = URL.createObjectURL(file); } catch { fail(DECODE_ERROR); return; }
  const img = new Image();
  let released = false;
  const release = () => {
    if (released) return;
    released = true;
    img.onload = null;
    img.onerror = null;
    try { img.src = ""; } catch { /* 무시 */ }
    try { URL.revokeObjectURL(objectUrl); } catch { /* 무시 */ }
  };

  img.onerror = () => { release(); fail(type === "image/heic" || type === "image/heif" ? HEIC_ERROR : DECODE_ERROR); };
  img.onload = async () => {
    try {
      const sw = img.naturalWidth || img.width;
      const sh = img.naturalHeight || img.height;
      if (!sw || !sh) { release(); fail(DECODE_ERROR); return; }
      const maxEdge = Math.max(sw, sh);

      // 1) 미리보기 — 작은 캔버스에 그리고 바로 Blob URL로 만듭니다.
      const pScale = Math.min(1, MAX_PREVIEW_EDGE / maxEdge);
      const pw = Math.max(1, Math.round(sw * pScale));
      const ph = Math.max(1, Math.round(sh * pScale));
      let previewSrc = null;
      const pCanvas = document.createElement("canvas");
      pCanvas.width = pw;
      pCanvas.height = ph;
      const pCtx = pCanvas.getContext("2d");
      if (pCtx) {
        pCtx.imageSmoothingEnabled = true;
        pCtx.imageSmoothingQuality = "high";
        pCtx.fillStyle = PHOTO_BG;           // 투명 PNG → 크림 (검정 방지)
        pCtx.fillRect(0, 0, pw, ph);
        pCtx.drawImage(img, 0, 0, pw, ph);
        const pBlob = await canvasToBlob(pCanvas, "image/jpeg", PREVIEW_JPEG_QUALITY);
        if (pBlob) {
          try { previewSrc = URL.createObjectURL(pBlob); } catch { previewSrc = null; }
        }
        if (!previewSrc) { try { previewSrc = pCanvas.toDataURL("image/jpeg", PREVIEW_JPEG_QUALITY); } catch { previewSrc = null; } }
      }
      pCanvas.width = 0;
      pCanvas.height = 0;

      // 2) 인쇄용 — 이미 충분히 작은 JPG/PNG는 원본 그대로, 아니면 2400px로 재인코딩.
      let printFile = file;
      let printMime = file.type || "image/jpeg";
      let printW = sw;
      let printH = sh;
      let reencoded = false;
      const keepAsIs = maxEdge <= MAX_PRINT_EDGE && file.size <= KEEP_AS_IS_MAX_BYTES && KEEP_AS_IS_TYPE.test(type);
      if (!keepAsIs) {
        const tScale = Math.min(1, MAX_PRINT_EDGE / maxEdge);
        const tw = Math.max(1, Math.round(sw * tScale));
        const th = Math.max(1, Math.round(sh * tScale));
        const tCanvas = document.createElement("canvas");
        tCanvas.width = tw;
        tCanvas.height = th;
        const tCtx = tCanvas.getContext("2d");
        if (tCtx) {
          tCtx.imageSmoothingEnabled = true;
          tCtx.imageSmoothingQuality = "high";
          tCtx.fillStyle = PHOTO_BG;         // 인쇄 파일도 투명 영역을 크림으로
          tCtx.fillRect(0, 0, tw, th);
          tCtx.drawImage(img, 0, 0, tw, th);
          const tBlob = await canvasToBlob(tCanvas, "image/jpeg", PRINT_JPEG_QUALITY);
          if (tBlob && tBlob.size > 1024) {
            printFile = tBlob;
            printMime = "image/jpeg";
            printW = tw;
            printH = th;
            reencoded = true;
          }
        }
        tCanvas.width = 0;
        tCanvas.height = 0;
      }

      release();
      if (!previewSrc) { fail(DECODE_ERROR); return; }
      doneCb({
        img: previewSrc,
        imgW: pw,
        imgH: ph,
        file: printFile,
        mimeType: printMime,
        originalW: sw,
        originalH: sh,
        printW,
        printH,
        reencoded,
        lowRes: sw < 640,
      });
    } catch (e) {
      release();
      fail(DECODE_ERROR);
    }
  };
  img.src = objectUrl;
}

/* ---------- submit ---------- */

function generateOrderNo() {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  const [yyyy, mm, dd] = parts.split("-");
  return `DD-${yyyy.slice(2)}${mm}${dd}-${Math.floor(1000 + Math.random() * 9000)}`;
}

function peoplePayload() {
  return people.map((p) => ({
    name: p.name.trim(), rel: p.rel.trim(), birth: p.birth, birthCal: calLabel(p),
    job: p.job.trim(), trait: p.trait.trim(),
    zoom: p.zoom, posX: p.x, posY: p.y,
    imgW: p.imgW, imgH: p.imgH,
    origW: p.originalW || p.imgW, origH: p.originalH || p.imgH,
    printW: p.printW || p.originalW || p.imgW, printH: p.printH || p.originalH || p.imgH,
    reencoded: !!p.reencoded,
    hasPhoto: !!p.file, mimeType: p.mimeType,
  }));
}

function sanitizeFileName(name) {
  return String(name || "").replace(/[\\/:*?"<>|]/g, "").trim() || "가족";
}
function extForMime(mimeType) {
  const sub = String(mimeType || "").split("/")[1] ? String(mimeType || "").split("/")[1].toLowerCase() : "";
  if (sub === "jpeg") return "jpg";
  if (/^[a-z0-9]+$/.test(sub)) return sub;
  return "jpg";
}
function photoFileName(p, i) {
  return `${String(i + 1).padStart(2, "0")}_${sanitizeFileName(p.name || p.rel)}.${extForMime(p.mimeType)}`;
}

/* 주문정보.txt — the same text the old server function wrote into Drive.
   Built here and sent to Apps Script, which saves it into the order folder.
   카드 유형과, 남는 칸이 질문 카드로 채워진다는 안내가 함께 들어갑니다. */
function buildInfoText(orderNo, peopleInfo) {
  const t = typeMeta();
  const submittedAt = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    dateStyle: "full",
    timeStyle: "short",
  }).format(new Date());
  const infoFilled = (p) => (t.id === "name" ? !!p.name : t.id === "rel" ? !!p.rel : !!(p.name && p.birth));
  const filledInfo = peopleInfo.filter(infoFilled);
  const qPairs = MAX_PEOPLE - filledInfo.length;
  const productLine = t.id === "match"
    ? "디어 도란 가족 메모리 게임 — 얼굴·정보 매칭 (무명 얼굴 카드 10장 + 정보 카드 10장, 총 20장)"
    : `디어 도란 가족 메모리 게임 — 같은 사진 찾기 (${typeBadgeLabel()}) (얼굴 카드 10종 × 2장, 총 20장)`;
  const lines = [
    "[디어 도란 가족 카드 주문]",
    `주문번호: ${orderNo}`,
    `제출 시각: ${submittedAt}`,
    `유형: ${t.label}`,
    `상품: ${productLine}`,
    `구성: 입력한 가족 ${filledInfo.length}명${qPairs > 0 ? ` + 질문 카드 ${qPairs}쌍 (남는 칸)` : " (10쌍 모두 채움)"}`,
    "스마트스토어 주문 메모의 주문번호와 대조해 주세요.",
    "",
  ];
  peopleInfo.forEach((p, i) => {
    if (!infoFilled(p)) return;   // 빈칸은 질문 카드로 제작
    const head = t.id === "rel"
      ? `${p.rel}${p.name ? ` (${p.name})` : ""}`
      : `${p.name}${p.rel ? ` (${p.rel})` : ""}`;
    const fileLabel = p.hasPhoto
      ? `사진 파일: ${String(i + 1).padStart(2, "0")}_${sanitizeFileName(p.name || p.rel)}.${extForMime(p.mimeType)}`
      : "사진: 없음 (기본 그림 사용)";
    lines.push(`${i + 1}. ${head}`);
    if (t.id === "match") {
      lines.push(`   생일: ${p.birth ? `${fmtDot(p.birth)} (${p.birthCal === "음" ? "음" : "양"})` : "-"}`);
      if (p.job) lines.push(`   직업: ${p.job}`);
      if (p.trait) lines.push(`   특징: ${p.trait}`);
    }
    lines.push(`   ${fileLabel}`);
    if (p.imgW > 0) {
      const ow = p.origW || p.imgW, oh = p.origH || p.imgH;
      const sw = p.printW || ow, sh = p.printH || oh;
      lines.push(`   사진 원본: ${ow}×${oh}px`);
      if (p.reencoded) {
        lines.push(`   저장 파일 크기: ${sw}×${sh}px (모바일 전송 안정을 위해 인쇄용으로 다시 저장한 파일입니다. 카드 인쇄에 충분한 화질)`);
      } else {
        lines.push(`   저장 파일 크기: 원본 그대로 (${sw}×${sh}px)`);
      }
      lines.push(`   확대 ${Number(p.zoom || 1).toFixed(2)}배 · 위치 오프셋 (${Number(p.posX || 0).toFixed(3)}, ${Number(p.posY || 0).toFixed(3)})`);
      lines.push("   (위치 오프셋은 사진 틀 너비·높이 대비 비율입니다. 편집기 미리보기와 같은 크롭으로 제작해 주세요.)");
    }
    lines.push("");
  });
  if (qPairs > 0) {
    lines.push(`[질문 카드 ${qPairs}쌍 = ${qPairs * 2}장]`);
    lines.push(`   입력하지 않은 ${qPairs}칸은 디어도란 질문 카드로 제작해 주세요.`);
    lines.push("   (남는 칸은 질문 카드로 채워 총 20장입니다.)");
    lines.push("");
  }
  return lines.join("\n");
}

/* Google Apps Script web app: POST JSON as text/plain so the browser skips a
   CORS preflight. The script answers { ok: true, ... } or { ok: false, ... }. */
async function postJson(payload) {
  let res;
  try {
    res = await fetch(SUBMIT_URL, {
      method: "POST",
      headers: { "Content-Type": "text/plain;charset=utf-8" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new Error("제출이 되지 않았어요. 인터넷 연결을 확인하고 다시 시도해 주세요. 입력하신 사진과 정보는 이 화면에 그대로 남아 있어요.");
  }
  let data = {};
  try { data = await res.json(); } catch { /* fall through */ }
  if (!data || data.ok !== true) {
    const err = new Error(data.error || data.message || `제출에 실패했습니다. (HTTP ${res.status})`);
    if (data.code === "duplicate") err.code = "DUPLICATE_ORDER_NO";
    throw err;
  }
  return data;
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const s = String(reader.result || "");
      const comma = s.indexOf(",");
      // 결과 문자열만 넘기고 reader는 바로 버려지도록 참조를 끊습니다.
      reader.onload = null;
      reader.onerror = null;
      resolve(comma >= 0 ? s.slice(comma + 1) : s);
    };
    reader.onerror = () => reject(new Error("사진을 읽지 못했어요. 다시 시도해 주세요."));
    reader.readAsDataURL(file);
  });
}

const pause = (ms) => new Promise((r) => setTimeout(r, ms));

// Submit in two phases through the Apps Script web app:
// 1) init — create the Drive folder + 주문정보.txt (no photos yet).
// 2) one photo at a time — each print-sized file as base64 in its own request,
//    with a short pause between them so a phone can free the previous payload
//    before the next one is built. The order number is shown only after every
//    photo is saved; if a photo fails, nothing is marked complete and the input
//    stays on screen for a retry.
async function submitOrder() {
  if (submitting) return;
  submitting = true; submitError = ""; submitProgress = "주문 폴더를 만들고 있어요…"; submitTotal = people.filter((p) => p.file).length; submitDone = 0; render();
  try {
    await submitOrderWithNo(generateOrderNo());
  } catch (e) {
    if (e && e.code === "DUPLICATE_ORDER_NO") {
      // Extremely unlikely collision: issue a fresh number and retry once.
      try {
        submitProgress = "주문 폴더를 만들고 있어요…"; submitDone = 0; render();
        await submitOrderWithNo(generateOrderNo());
        return;
      } catch (e2) {
        submitError = e2.message || "제출이 되지 않았어요. 다시 시도해 주세요.";
      }
    } else {
      submitError = (e && e.message) || "제출이 되지 않았어요. 인터넷 연결을 확인하고 다시 시도해 주세요. 입력하신 사진과 정보는 이 화면에 그대로 남아 있어요.";
    }
    submitting = false; submitProgress = ""; submitTotal = 0; submitDone = 0;
    render();
  }
}

async function submitOrderWithNo(orderNo) {
  const peopleInfo = peoplePayload();
  const photos = people.map((p, i) => ({ p, i })).filter(({ p }) => p.file);
  submitTotal = photos.length;
  submitDone = 0;
  submitProgress = "주문 폴더를 만들고 있어요…";
  render();
  const init = await postJson({ mode: "init", orderNo, infoText: buildInfoText(orderNo, peopleInfo) });
  const folderId = init.folderId;
  if (!folderId) throw new Error("주문 폴더를 만들지 못했어요. 다시 시도해 주세요.");

  // 제출 중 화면이 꺼져 탭 전송이 끊기는 것도 막아 둡니다 (지원 기기만).
  let wakeLock = null;
  try { if (navigator.wakeLock && navigator.wakeLock.request) wakeLock = await navigator.wakeLock.request("screen"); } catch { wakeLock = null; }
  try {
    for (let n = 0; n < photos.length; n++) {
      const { p, i } = photos[n];
      submitProgress = `사진 ${n + 1}/${photos.length}장을 인쇄용 크기로 저장하고 있어요…`;
      render();
      await pause(250); // 휴대폰이 직전 사진 메모리를 정리할 틈
      const base64 = await fileToBase64(p.file);
      await postJson({
        mode: "photo",
        folderId,
        base64,
        mimeType: p.mimeType || "image/jpeg",
        fileName: photoFileName(p, i),
      });
      submitDone = n + 1;
      submitProgress = `사진 ${submitDone}/${photos.length}장을 저장했어요…`;
      render();
      await pause(150);
    }
  } finally {
    if (wakeLock && typeof wakeLock.release === "function") { try { await wakeLock.release(); } catch { /* 무시 */ } }
  }
  done = { orderNo: init.orderNo || orderNo, driveFolderUrl: "https://drive.google.com/drive/folders/" + folderId };
  submitting = false; submitProgress = ""; submitTotal = 0; submitDone = 0;
  clearDraft(); // 제출이 끝난 주문 내용(글·사진)은 다음 방문 때 되살리지 않습니다.
  goStep(4);
}

function copyOrderSummary() {
  if (!done) return;
  const t = typeMeta();
  const lines = [
    "[디어 도란 카드 편집 주문]",
    `주문번호: ${done.orderNo}`,
    `유형: ${t.label}`,
    "상품: 가족 메모리 게임 (카드 20장)",
    "스마트스토어 주문 시 주문 메모에 위 주문번호를 입력해 주세요.",
    "",
    ...people.map((p, i) => {
      if (!isFilled(p)) return "";
      if (t.id === "rel") return `${i + 1}. ${p.rel}${p.name ? ` (${p.name})` : ""}`;
      if (t.id === "name") return `${i + 1}. ${p.name}${p.rel ? ` (${p.rel})` : ""}`;
      return `${i + 1}. ${p.name}${p.rel ? ` / ${p.rel}` : ""} / ${fmtBirth(p.birth)}${p.birth ? ` (${calLabel(p)})` : ""}${p.job ? ` / ${p.job}` : ""}${p.trait ? ` / ${p.trait}` : ""}`;
    }).filter(Boolean),
  ];
  const text = lines.join("\n");
  const finish = () => toast("주문 내용이 복사됐어요.");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(finish, () => { fallbackCopy(text); finish(); });
  } else { fallbackCopy(text); finish(); }
}
function fallbackCopy(text) {
  const ta = document.createElement("textarea");
  ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
  document.body.appendChild(ta); ta.select();
  try { document.execCommand("copy"); } catch { /* clipboard unavailable */ }
  document.body.removeChild(ta);
}

window.addEventListener("resize", layoutAllPhotos);

// 페이지를 새로 열었을 때: 튕겨서 다시 들어왔어도 적어 둔 내용과 올린 사진이 살아 있습니다.
const restoredDraft = restoreDraft();
render();
if (restoredDraft) {
  setTimeout(() => toast("이전에 작성 중이던 내용을 불러왔어요."), 350);
}
restorePhotos().then((n) => {
  if (!n) return;
  render();
  setTimeout(() => toast(`올려 두신 사진 ${n}장도 그대로 살렸어요.`), 450);
});
