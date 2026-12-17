/* 디어도란 편집기 — 사진 한꺼번에 올리기 (카드·달력 공용, 2026-12-17 확정 A안)

   흐름: 여러 장 올리기 → 사진별로 얼굴을 모아 보여주기 → 얼굴을 누르고 가족(사람)을 고르기 → '다 골랐어요'에서 한 번에 넣기.
   - 얼굴 찾기는 assets/facefit.js (고객 기기 안). 같은 사람인지 컴퓨터가 알아맞히지 않는다 (고객이 직접 고름).
   - '추천'은 같은 칸에 두 번째 얼굴을 넣을 때 그 자리에서 크기·선명도로 비교해 보여준다.
   - 얼굴을 못 찾은 사진은 사진 통째로 고를 수 있다 (넣은 뒤 손으로 맞춤).
   - 고른 결과는 '다 골랐어요'를 눌러야 편집기에 들어간다. 닫으면 버린다.

   DDBulk.open(opts)
     files          File[]
     load(file)     → Promise<photo>  (편집기 loadPhoto 결과: img(미리보기 blob URL), imgW, imgH, file(인쇄용), printW …)
     targets()      → [{ id, label, short, has }]   has = 편집기에 이미 사진이 있음
     single         true = 한 칸에 얼굴 하나 (카드). false = 한 사람에게 여러 장 (달력)
     existing(id)   single 일 때, 이미 있는 사진 {img, imgW, imgH, printW, face|null, sharp}
     newTarget      (n) → { id, label, short } | null   ('+ 새 사람', 달력만)
     canNew(n)      → 오류 문구 | ""   (n = 이번에 이미 만든 새 사람 수)
     canAssign(n)   → 오류 문구 | ""   (n = 넣으려는 얼굴 수, 이번 것 포함)
     apply(list)    list = [{ photo, faces, faceIdx, sharp, q, target }]  (photo.img 는 항목마다 새 blob URL)
     blurLimit      흔들림 기준 (추천 계산용)
     toast(msg)
*/
(function () {
  "use strict";

  const MAX_FILES = 20;
  const THUMB = 66;

  function esc(s) { return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }

  /* 얼굴 크기(인쇄 파일 px) × 선명도 — 추천 비교용 */
  function quality(photo, face, sharp, blurLimit) {
    if (!photo || !face) return null;
    const k = (photo.printW || photo.originalW || photo.imgW) / (photo.imgW || 1);
    return face.w * k * (sharp != null && sharp < blurLimit ? 0.5 : 1);
  }

  /* 얼굴(없으면 사진 전체)을 동그라미 썸네일로 — 미리보기 사진을 배경으로 잘라 보여줌 */
  function thumbStyle(photo, face, size) {
    const url = String(photo.img).replace(/"/g, "%22");
    if (!face) return `width:${size}px;height:${size}px;background-image:url("${url}");background-size:cover;background-position:center`;
    const side = Math.min(Math.max(face.w, face.h) * 1.7, photo.imgW, photo.imgH);
    const cx = face.x + face.w / 2, cy = face.y + face.h / 2;
    const s = size / side;
    const left = Math.min(Math.max(cx - side / 2, 0), photo.imgW - side);
    const top = Math.min(Math.max(cy - side / 2, 0), photo.imgH - side);
    return `width:${size}px;height:${size}px;background-image:url("${url}");background-size:${(photo.imgW * s).toFixed(1)}px ${(photo.imgH * s).toFixed(1)}px;background-position:${(-left * s).toFixed(1)}px ${(-top * s).toFixed(1)}px`;
  }

  function open(opts) {
    if (document.querySelector(".bk-overlay")) return;
    let files = Array.from(opts.files || []);
    if (files.length > MAX_FILES) { opts.toast(`한 번에 ${MAX_FILES}장까지 올릴 수 있어요. 앞의 ${MAX_FILES}장만 볼게요.`); files = files.slice(0, MAX_FILES); }
    const items = files.map(() => ({ status: "loading", photo: null, faces: null, sharp: null, blob: null }));
    const assign = new Map();      // "사진번호:얼굴번호(-1=사진 통째)" → target id
    const made = [];               // 이번에 만든 새 사람 [{id,label,short}]
    let closed = false;
    let loading = true;

    const root = document.createElement("div");
    root.className = "bk-overlay";
    root.setAttribute("role", "dialog");
    root.setAttribute("aria-modal", "true");
    root.setAttribute("aria-label", "얼굴 고르기");
    document.body.appendChild(root);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const allTargets = () => opts.targets().concat(made);
    const targetOf = (id) => allTargets().find((t) => t.id === id);
    const keyFace = (key) => { const [pi, fi] = key.split(":").map(Number); const it = items[pi]; return { it, pi, fi, face: fi >= 0 && it.faces ? it.faces[fi] : null }; };

    function tileHTML(pi, fi, it) {
      const key = `${pi}:${fi}`;
      const t = assign.has(key) ? targetOf(assign.get(key)) : null;
      const face = fi >= 0 ? it.faces[fi] : null;
      return `<button type="button" class="bk-face${t ? " on" : ""}${fi < 0 ? " whole" : ""}" data-key="${key}" aria-label="사진 ${pi + 1}${fi >= 0 ? ` 얼굴 ${fi + 1}` : " 전체"}${t ? ` — ${esc(t.label)}` : ""}">
        <span class="bk-img" style='${thumbStyle(it.photo, face, THUMB)}'></span>
        ${t ? `<span class="bk-badge">${esc(t.short)}</span>` : ""}
      </button>`;
    }

    function render() {
      if (closed) return;
      const done = items.filter((x) => x.status !== "loading").length;
      const nFaces = items.reduce((n, x) => n + (x.faces ? x.faces.length : 0), 0);
      const head = loading
        ? `사진을 정리하고 얼굴을 찾고 있어요… (${done}/${items.length})`
        : `사진 ${items.filter((x) => x.status === "ok").length}장에서 얼굴 ${nFaces}개를 찾았어요. 얼굴을 눌러 ${opts.single ? "몇 번 가족인지" : "누구인지"} 골라 주세요.`;
      const groups = items.map((it, pi) => {
        if (it.status === "loading") return `<div class="bk-group"><div class="bk-gname">사진 ${pi + 1} · 정리하는 중…</div></div>`;
        if (it.status === "fail") return `<div class="bk-group"><div class="bk-gname">사진 ${pi + 1} · ${esc(it.err || "열 수 없는 사진이에요")}</div></div>`;
        const tiles = it.faces && it.faces.length
          ? it.faces.map((_, fi) => tileHTML(pi, fi, it)).join("")
          : tileHTML(pi, -1, it) + `<span class="bk-nofind">얼굴을 못 찾았어요.<br>사진을 통째로 눌러 고를 수 있어요 (넣은 뒤 손으로 맞추기).</span>`;
        return `<div class="bk-group"><div class="bk-gname">사진 ${pi + 1}${it.faces && it.faces.length ? ` · 얼굴 ${it.faces.length}개` : ""}</div><div class="bk-tiles">${tiles}</div></div>`;
      }).join("");
      const n = assign.size;
      root.innerHTML = `
        <div class="bk-panel">
          <div class="bk-top"><h2>얼굴 고르기</h2><button type="button" class="btn small ghost" data-act="close">닫기</button></div>
          <p class="bk-sub">${head}</p>
          <div class="bk-groups">${groups}</div>
        </div>
        <div class="bk-bar"><button type="button" class="btn primary" data-act="done" ${loading || !n ? "disabled" : ""}>${loading ? "얼굴을 찾고 있어요…" : `다 골랐어요 (${opts.single ? `${n}명` : `${n}장`})`}</button></div>`;
    }

    function closeSheet() { const s = root.querySelector(".bk-sheet-wrap"); if (s) s.remove(); }

    function openSheet(key) {
      closeSheet();
      const cur = assign.get(key);
      const ts = allTargets();
      const used = new Set(assign.values());
      const chips = ts.map((t) => {
        const has = t.has || (opts.single && used.has(t.id));
        return `<button type="button" class="chip${t.id === cur ? " on" : ""}${has ? " filled" : ""}" data-target="${esc(String(t.id))}"><span class="dot"></span>${esc(t.label)}${opts.single && has && t.id !== cur ? " ✓" : ""}</button>`;
      }).join("");
      const { it, face } = keyFace(key);
      const wrap = document.createElement("div");
      wrap.className = "bk-sheet-wrap";
      wrap.innerHTML = `<div class="bk-dim" data-act="sheet-close"></div>
        <div class="bk-sheet" role="dialog" aria-label="${opts.single ? "몇 번 가족인지 고르기" : "누구인지 고르기"}">
          <div class="bk-sheet-head"><span class="bk-img" style='${thumbStyle(it.photo, face, 48)}'></span><b>${opts.single ? "이 얼굴은 몇 번 가족인가요?" : "이 얼굴은 누구인가요?"}</b></div>
          <div class="chips">${chips}
            ${opts.newTarget ? '<button type="button" class="chip add" data-act="new">+ 새 사람</button>' : ""}
            <button type="button" class="chip add" data-act="skip">${cur != null ? "빼기 (이 얼굴은 안 써요)" : "이 얼굴은 안 써요"}</button>
          </div>
          <p class="bk-note">${opts.single ? "호칭·이름은 나중에 가족 정보에서 적어요. ✓ 는 이미 얼굴이 있는 칸이에요." : "단체사진 한 장을 여러 사람에게 넣으면 사람마다 1장으로 세요. 새 사람은 나중에 이름·생일을 적어요."}</p>
        </div>`;
      root.appendChild(wrap);
      wrap.addEventListener("click", (e) => {
        const b = e.target.closest("[data-target],[data-act]");
        if (!b) return;
        if (b.dataset.act === "sheet-close") { closeSheet(); return; }
        if (b.dataset.act === "skip") { assign.delete(key); closeSheet(); render(); return; }
        if (b.dataset.act === "new") {
          const err = opts.canNew(made.length);
          if (err) { opts.toast(err); return; }
          if (cur == null) { const e2 = opts.canAssign(assign.size + 1); if (e2) { opts.toast(e2); return; } }
          const t = opts.newTarget(made.length + 1);
          made.push(t);
          assign.set(key, t.id);
          closeSheet(); render(); return;
        }
        const raw = b.dataset.target;
        const t = ts.find((x) => String(x.id) === raw);
        if (t) choose(key, t.id);
      });
    }

    function choose(key, tid) {
      const cur = assign.get(key);
      if (cur === tid) { closeSheet(); return; }
      if (!opts.single) {
        if (cur == null) { const err = opts.canAssign(assign.size + 1); if (err) { opts.toast(err); return; } }
        assign.set(key, tid); closeSheet(); render(); return;
      }
      // 한 칸에 얼굴 하나: 같은 칸에 이미 고른 얼굴(이번) 또는 원래 있던 사진이 있으면 비교
      let otherKey = null;
      assign.forEach((v, k) => { if (v === tid && k !== key) otherKey = k; });
      const t = targetOf(tid);
      if (otherKey) {
        const o = keyFace(otherKey);
        compare(tid, { photo: o.it.photo, face: o.face, sharp: o.it.sharp, label: `지금 고른 얼굴 (사진 ${o.pi + 1})` }, key, () => { assign.delete(otherKey); assign.set(key, tid); });
      } else if (t && t.has && opts.existing) {
        const ex = opts.existing(tid);
        compare(tid, { photo: ex, face: ex.face, sharp: ex.sharp, label: "원래 있던 사진" }, key, () => { assign.set(key, tid); });
      } else {
        assign.set(key, tid); closeSheet(); render();
      }
    }

    function compare(tid, a, keyB, takeB) {
      closeSheet();
      const b = keyFace(keyB);
      const qa = quality(a.photo, a.face, a.sharp, opts.blurLimit);
      const qb = quality(b.it.photo, b.face, b.it.sharp, opts.blurLimit);
      const rec = qa != null && qb != null ? (qb > qa * 1.05 ? "b" : qa > qb * 1.05 ? "a" : "") : "";
      const t = targetOf(tid);
      const side = (which, photo, face, label) => `
        <div class="bk-cmp-side${rec === which ? " rec" : ""}">
          <span class="bk-img big" style='${thumbStyle(photo, face, 92)}'></span>
          ${rec === which ? '<span class="bk-rec">추천</span>' : ""}
          <div class="bk-cmp-label">${esc(label)}${rec === which ? "<br><b>더 크고 선명해요</b>" : ""}</div>
          <button type="button" class="btn small${rec === which ? " primary" : ""}" data-pick="${which}">이 얼굴로</button>
        </div>`;
      const wrap = document.createElement("div");
      wrap.className = "bk-sheet-wrap";
      wrap.innerHTML = `<div class="bk-dim"></div>
        <div class="bk-cmp" role="dialog" aria-label="얼굴 비교">
          <b>${esc(t ? t.label : "")}에 이미 얼굴이 있어요</b>
          <p>어느 얼굴로 할까요?</p>
          <div class="bk-cmp-row">${side("a", a.photo, a.face, a.label)}${side("b", b.it.photo, b.face, `새 얼굴 (사진 ${b.pi + 1})`)}</div>
        </div>`;
      root.appendChild(wrap);
      wrap.addEventListener("click", (e) => {
        const p = e.target.closest("[data-pick]");
        if (!p) return;
        if (p.dataset.pick === "b") takeB();
        closeSheet(); render();
      });
    }

    function finish(applyIt) {
      closed = true;
      const list = [];
      if (applyIt) {
        assign.forEach((tid, key) => {
          const { it, fi, face } = keyFace(key);
          if (!it || !it.photo || !it.blob) return;
          let img;
          try { img = URL.createObjectURL(it.blob); } catch { return; }
          list.push({ photo: { ...it.photo, img }, faces: it.faces, faceIdx: fi, sharp: it.sharp,
                      q: quality(it.photo, face, it.sharp, opts.blurLimit), target: tid });
        });
      }
      items.forEach((it) => { if (it.photo && typeof it.photo.img === "string" && it.photo.img.indexOf("blob:") === 0) { try { URL.revokeObjectURL(it.photo.img); } catch { /* 무시 */ } } });
      root.remove();
      document.body.style.overflow = prevOverflow;
      if (applyIt && list.length) opts.apply(list, made);
    }

    root.addEventListener("click", (e) => {
      if (e.target.closest(".bk-sheet-wrap")) return;
      const f = e.target.closest("[data-key]");
      if (f) { openSheet(f.dataset.key); return; }
      const a = e.target.closest("[data-act]");
      if (!a) return;
      if (a.dataset.act === "close") {
        if (assign.size && !window.confirm("고른 내용이 사라져요. 닫을까요?")) return;
        finish(false);
      }
      if (a.dataset.act === "done") finish(true);
    });

    render();
    (async () => {
      for (let i = 0; i < files.length; i++) {
        if (closed) return;
        const it = items[i];
        try {
          it.photo = await opts.load(files[i]);
          it.blob = await (await fetch(it.photo.img)).blob();
        } catch (e) {
          it.status = "fail"; it.err = e && e.message ? e.message : "";
          render(); continue;
        }
        if (closed) { try { URL.revokeObjectURL(it.photo.img); } catch { /* 무시 */ } return; }
        if (window.DDFace) {
          let r = await window.DDFace.detect(it.photo.file || it.photo.img, it.photo.imgW);
          if (r.err === "image" && it.photo.file) r = await window.DDFace.detect(it.photo.img, it.photo.imgW);
          it.faces = r.ok ? r.faces : null;
          it.sharp = r.sharp;
        }
        it.status = "ok";
        if (closed) { try { URL.revokeObjectURL(it.photo.img); } catch { /* 무시 */ } return; }
        render();
      }
      loading = false;
      render();
    })();
  }

  window.DDBulk = { open };
})();
