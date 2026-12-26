/* micro.js: 13 micro-interactions, no dependencies.
   1 press  2 tab pill  3 number roll  4 expanding cards  5 magnetic  6 spotlight
   7 icon morph  8 expanding buttons  9 slide direction  10 FLIP sorting
   11 drag and drop  12 interruptible (everything here animates from where it is)
   13 undo toast.  Respects "Reduce motion".

   Auto (no code needed):
     buttons and .btn            -> press              (MI.init({press: "selector"}))
     [data-mi-tabs]              -> sliding pill under the active child
     [data-mi-count="key"]       -> number rolls to its new value (text-only element)
     [data-mi-expand]            -> click toggles .mi-open, [data-mi-more] inside opens
     [data-mi-magnet]            -> pulls toward the pointer
     [data-mi-spot]              -> soft glow follows the pointer
     .mi-morph > .mi-a + .mi-b   -> icon swap when aria-pressed/expanded="true" or .mi-on
     .mi-xbtn > svg + .mi-xl     -> label slides out on hover / focus / .mi-on
   Helpers: MI.flip(container, fn), MI.slide(el, dir), MI.sortable(list, opts),
            MI.undo({el, label, commit}), MI.morphOnce(btn), MI.toast(text) */
(() => {
  if (window.MI) return;
  const rmq = matchMedia("(prefers-reduced-motion: reduce)");
  let reduce = rmq.matches;
  rmq.addEventListener?.("change", (e) => (reduce = e.matches));
  const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;
  const EASE = "cubic-bezier(.16,1,.3,1)";
  const dur = (ms) => (reduce ? 0 : ms);
  const opts = { press: "button:not([disabled]), .btn, [data-press], [role=button]", magnet: "", spot: "", count: "", tabs: "", roll: "" };
  Object.assign(opts, window.MI_OPTS || {});

  const css = `
:root{--mi-ease:${EASE};--mi-toast-bg:#0b1020;--mi-toast-ink:#eef1f6;--mi-toast-btn:#ffffff;--mi-glow:rgba(255,255,255,.10)}
.mi-has-pill{position:relative;isolation:isolate}
.mi-has-pill>.mi-pill{position:absolute;left:0;top:0;z-index:0;pointer-events:none;transition:translate .45s var(--mi-ease),width .45s var(--mi-ease),height .45s var(--mi-ease),opacity .2s}
.mi-has-pill>:not(.mi-pill){position:relative;z-index:1}
.mi-has-pill>.mi-active-x,.mi-has-pill>*>.mi-active-x{background-color:transparent!important;box-shadow:none!important}
.mi-glow{position:absolute;inset:0;border-radius:inherit;pointer-events:none;opacity:0;transition:opacity .35s;background:radial-gradient(260px circle at var(--mx,50%) var(--my,50%),var(--mi-glow),transparent 70%);z-index:0}
[data-mi-spot]:hover>.mi-glow,.mi-spot-on:hover>.mi-glow{opacity:1}
.mi-morph{display:inline-grid;place-items:center}
.mi-morph>.mi-a,.mi-morph>.mi-b{grid-area:1/1;transition:opacity .25s,scale .35s var(--mi-ease),rotate .35s var(--mi-ease),filter .25s}
.mi-morph>.mi-b{opacity:0;scale:.4;rotate:-90deg;filter:blur(2px)}
.mi-morph.mi-on>.mi-a,.mi-morph[aria-pressed=true]>.mi-a,.mi-morph[aria-expanded=true]>.mi-a{opacity:0;scale:.4;rotate:90deg;filter:blur(2px)}
.mi-morph.mi-on>.mi-b,.mi-morph[aria-pressed=true]>.mi-b,.mi-morph[aria-expanded=true]>.mi-b{opacity:1;scale:1;rotate:0deg;filter:none}
.mi-burger{display:inline-grid;place-items:center;width:22px;height:16px;position:relative}
.mi-burger>i{position:absolute;left:0;right:0;height:2px;border-radius:2px;background:currentColor;transition:translate .35s var(--mi-ease),rotate .35s var(--mi-ease),opacity .2s}
.mi-burger>i:nth-child(1){top:0}.mi-burger>i:nth-child(2){top:7px}.mi-burger>i:nth-child(3){top:14px}
[aria-expanded=true] .mi-burger>i:nth-child(1),.mi-on .mi-burger>i:nth-child(1){translate:0 7px;rotate:45deg}
[aria-expanded=true] .mi-burger>i:nth-child(2),.mi-on .mi-burger>i:nth-child(2){opacity:0}
[aria-expanded=true] .mi-burger>i:nth-child(3),.mi-on .mi-burger>i:nth-child(3){translate:0 -7px;rotate:-45deg}
.mi-xbtn{display:inline-flex;align-items:center}
.mi-xbtn>.mi-xl{display:grid;grid-template-columns:0fr;transition:grid-template-columns .4s var(--mi-ease),margin .4s var(--mi-ease),opacity .25s;opacity:0;margin-left:0}
.mi-xbtn>.mi-xl>span{overflow:hidden;white-space:nowrap}
.mi-xbtn:hover>.mi-xl,.mi-xbtn:focus-visible>.mi-xl,.mi-xbtn.mi-on>.mi-xl{grid-template-columns:1fr;opacity:1;margin-left:.45em}
[data-mi-expand]{cursor:pointer}
[data-mi-expand]:not(.mi-open) [data-mi-more]{display:none}
.mi-dragging{z-index:50!important;position:relative;cursor:grabbing!important;box-shadow:0 18px 40px rgba(0,0,0,.28)!important}
.mi-drop-on{outline:2px dashed currentColor;outline-offset:3px}
.mi-toasts{position:fixed;left:50%;bottom:22px;translate:-50% 0;z-index:9999;display:flex;flex-direction:column;gap:8px;align-items:center;pointer-events:none}
.mi-toast{pointer-events:auto;display:flex;align-items:center;gap:14px;min-height:44px;padding:6px 6px 6px 18px;border-radius:999px;background:var(--mi-toast-bg);color:var(--mi-toast-ink);font:500 14px/1.2 system-ui,-apple-system,"Segoe UI",sans-serif;box-shadow:0 14px 34px rgba(0,0,0,.3)}
.mi-toast button{min-height:34px;padding:0 14px;border:0;border-radius:999px;background:var(--mi-toast-btn);color:#0b1020;font:600 13px system-ui,sans-serif;cursor:pointer}
.mi-toast:not(:has(button)){padding-right:18px}
@media (prefers-reduced-motion: reduce){.mi-has-pill>.mi-pill,.mi-morph>*,.mi-burger>i,.mi-xbtn>.mi-xl,.mi-glow{transition:none!important}}`;
  const style = document.createElement("style");
  style.id = "mi-css";
  style.textContent = css;
  document.head.appendChild(style);

  // ---------- 1. press ----------
  const pressed = new WeakMap();
  const pressTo = (el, s) => {
    pressed.get(el)?.cancel();
    if (reduce) return;
    const from = getComputedStyle(el).scale;
    const a = el.animate([{ scale: from === "none" ? "1" : from }, { scale: String(s) }], { duration: s < 1 ? 110 : 260, easing: EASE, fill: "forwards" });
    pressed.set(el, a);
    if (s === 1) a.onfinish = () => { a.cancel(); pressed.delete(el); };
  };
  addEventListener("pointerdown", (e) => {
    const el = e.target.closest?.(opts.press);
    if (!el || el.closest("[data-mi-nopress]") || e.button) return;
    pressTo(el, 0.96);
    const up = () => { pressTo(el, 1); removeEventListener("pointerup", up, true); removeEventListener("pointercancel", up, true); };
    addEventListener("pointerup", up, true);
    addEventListener("pointercancel", up, true);
  }, true);

  // ---------- 2. tab pill ----------
  const ACTIVE = '[aria-selected="true"],[aria-pressed="true"],[aria-checked="true"],[aria-current="page"],[aria-current="true"],.active,.is-active,.on,.sel,.current';
  const tabsets = new Set();
  function stylePill(box, act) {
    const pill = box._miPill;
    const cs = getComputedStyle(act);
    const bg = cs.backgroundColor;
    const clear = !bg || bg === "transparent" || bg === "rgba(0, 0, 0, 0)";
    box._miLine = clear && cs.backgroundImage === "none";
    pill.style.background = box._miLine ? "currentColor" : clear ? cs.backgroundImage : bg;
    if (!clear && cs.backgroundImage !== "none") pill.style.backgroundImage = cs.backgroundImage;
    pill.style.borderRadius = cs.borderRadius;
    pill.style.boxShadow = cs.boxShadow === "none" ? "" : cs.boxShadow;
    if (box._miLine) pill.style.color = cs.color;
    box._miStyled = true;
  }
  function setupTabs(box) {
    if (box._mi) return;
    box._mi = true;
    const pill = document.createElement("span");
    pill.className = "mi-pill";
    pill.setAttribute("aria-hidden", "true");
    box._miPill = pill;
    tabsets.add(box);
    placeTabs(box, true);
    new MutationObserver(() => placeTabs(box)).observe(box, { attributes: true, childList: true, subtree: true, attributeFilter: ["class", "aria-selected", "aria-pressed", "aria-checked", "aria-current"] });
  }
  function placeTabs(box, instant) {
    const pill = box._miPill;
    if (!pill || !box.isConnected) return tabsets.delete(box);
    const items = [...box.children].filter((c) => c !== pill);
    const hit = (c) => (c.matches(ACTIVE) ? c : c.firstElementChild?.matches(ACTIVE) ? c.firstElementChild : null);
    let act = null;
    for (const c of items) { act = hit(c); if (act) break; }
    if (act && !box._miStyled) { box.classList.remove("mi-has-pill"); act.classList.remove("mi-active-x"); stylePill(box, act); }
    if (pill.parentNode !== box) { box.prepend(pill); instant = true; }
    if (!box.classList.contains("mi-has-pill")) box.classList.add("mi-has-pill");
    items.forEach((c) => { [c, c.firstElementChild].forEach((n) => { if (!n) return; const want = n === act; if (n.classList.contains("mi-active-x") !== want) n.classList.toggle("mi-active-x", want); }); });
    if (!act || !act.offsetWidth) { pill.style.opacity = "0"; return; }
    const br = box.getBoundingClientRect(), ar = act.getBoundingClientRect();
    const x = ar.left - br.left - box.clientLeft + box.scrollLeft, y = ar.top - br.top - box.clientTop + box.scrollTop, w = ar.width, h = ar.height;
    if (instant || reduce || pill.style.opacity === "0") pill.style.transition = "none";
    pill.style.opacity = "1";
    pill.style.width = w + "px";
    if (box._miLine) { pill.style.height = "2px"; pill.style.translate = `${x}px ${y + h - 2}px`; }
    else { pill.style.height = h + "px"; pill.style.translate = `${x}px ${y}px`; }
    if (pill.style.transition === "none") { pill.offsetWidth; pill.style.transition = ""; }
  }
  addEventListener("resize", () => tabsets.forEach((b) => placeTabs(b, true)));

  // ---------- 3. number roll ----------
  const lastVal = new Map();
  const NUM = /^(\D*?)(-?\d[\d,]*(?:\.\d+)?)(\D*)$/;
  function setupCount(el) {
    if (el._mi) return;
    el._mi = true;
    const key = el.dataset.miCount || el.id || "";
    const parse = () => {
      if (el.children.length) return null;
      const m = (el.textContent || "").trim().match(NUM);
      if (!m) return null;
      const [, pre, raw, suf] = m;
      return { pre, suf, to: parseFloat(raw.replace(/,/g, "")), dec: (raw.split(".")[1] || "").length, comma: raw.includes(",") || Math.abs(parseFloat(raw.replace(/,/g, ""))) >= 10000 };
    };
    const run = (from, p) => {
      if (from === p.to || reduce || document.hidden) return;
      const fmt = (v) => p.pre + (p.comma ? v.toLocaleString("en-US", { minimumFractionDigits: p.dec, maximumFractionDigits: p.dec }) : v.toFixed(p.dec)) + p.suf;
      const final = el.textContent;
      const id = (el._miRun = (el._miRun || 0) + 1);
      const go = () => {
        const t0 = performance.now(), D = 900;
        const tick = (t) => {
          if (el._miRun !== id) return;
          const k = Math.min(1, (t - t0) / D), e = 1 - Math.pow(1 - k, 3);
          el._miLast = k < 1 ? fmt(from + (to0 - from) * e) : final;
          el.textContent = el._miLast;
          if (k < 1) requestAnimationFrame(tick);
        };
        const to0 = p.to;
        el._miLast = fmt(from);
        el.textContent = el._miLast;
        requestAnimationFrame(tick);
      };
      const r = el.getBoundingClientRect();
      if (r.top < innerHeight && r.bottom > 0) go();
      else {
        el._miLast = fmt(from);
        el.textContent = el._miLast;
        const io = new IntersectionObserver((es) => { if (es[0].isIntersecting) { io.disconnect(); go(); } });
        io.observe(el);
        el._miIO = { final };
      }
    };
    const p = parse();
    const roll = el.hasAttribute("data-mi-roll");
    if (p) {
      const from = key && lastVal.has(key) ? lastVal.get(key) : roll ? p.to : 0;
      if (key) lastVal.set(key, p.to);
      el._miVal = p.to;
      run(from, p);
    }
    new MutationObserver(() => {
      if (el.textContent === el._miLast) return;
      const q = parse();
      if (!q) return;
      const from = el._miVal ?? (key && lastVal.get(key)) ?? 0;
      el._miVal = q.to;
      if (key) lastVal.set(key, q.to);
      run(from, q);
    }).observe(el, { childList: true, characterData: true, subtree: true });
  }

  // ---------- 4. expanding cards ----------
  function toggleExpand(el) {
    const before = el.offsetHeight;
    const open = !el.classList.contains("mi-open");
    el.classList.toggle("mi-open", open);
    el.setAttribute("aria-expanded", String(open));
    const after = el.offsetHeight;
    el._miX?.cancel();
    if (reduce || before === after) return;
    const ov = el.style.overflow;
    el.style.overflow = "hidden";
    const a = el.animate([{ height: before + "px" }, { height: after + "px" }], { duration: 420, easing: EASE });
    el._miX = a;
    a.onfinish = a.oncancel = () => (el.style.overflow = ov);
    el.querySelectorAll("[data-mi-more]").forEach((m) => open && m.animate([{ opacity: 0, translate: "0 6px" }, { opacity: 1, translate: "0 0" }], { duration: 380, easing: EASE }));
  }
  addEventListener("click", (e) => {
    const el = e.target.closest?.("[data-mi-expand]");
    if (!el) return;
    const inner = e.target.closest("a,button,input,select,textarea,label,[data-mi-noexpand]");
    if (inner && inner !== el && el.contains(inner)) return;
    toggleExpand(el);
  });
  addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && e.target.matches?.("[data-mi-expand]")) { e.preventDefault(); toggleExpand(e.target); }
  });

  // ---------- 5. magnetic ----------
  function setupMagnet(el) {
    if (el._miM || !fine) return;
    el._miM = true;
    const zone = 28;
    let on = false;
    addEventListener("pointermove", (e) => {
      if (reduce) return;
      const r = el.getBoundingClientRect();
      const inside = e.clientX > r.left - zone && e.clientX < r.right + zone && e.clientY > r.top - zone && e.clientY < r.bottom + zone;
      if (inside) {
        on = true;
        const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
        el.style.translate = `${(dx * 0.22).toFixed(1)}px ${(dy * 0.3).toFixed(1)}px`;
      } else if (on) {
        on = false;
        const cur = el.style.translate || "0px 0px";
        el.style.translate = "";
        el.animate([{ translate: cur }, { translate: "0px 0px" }], { duration: 500, easing: EASE });
      }
    }, { passive: true });
  }

  // ---------- 6. spotlight ----------
  function setupSpot(el) {
    if (el._miS || !fine) return;
    el._miS = true;
    if (getComputedStyle(el).position === "static") el.style.position = "relative";
    const g = document.createElement("span");
    g.className = "mi-glow";
    g.setAttribute("aria-hidden", "true");
    el.prepend(g);
    el.classList.add("mi-spot-on");
    el.addEventListener("pointermove", (e) => {
      const r = el.getBoundingClientRect();
      g.style.setProperty("--mx", e.clientX - r.left + "px");
      g.style.setProperty("--my", e.clientY - r.top + "px");
    }, { passive: true });
  }

  // ---------- 9. slide direction ----------
  function slide(el, dir = 1, dist = 28) {
    if (!el || reduce) return;
    el._miSl?.cancel();
    el._miSl = el.animate([{ opacity: 0, translate: `${dir * dist}px 0` }, { opacity: 1, translate: "0 0" }], { duration: 420, easing: EASE });
  }

  // ---------- 10. FLIP ----------
  function flip(box, mutate, sel) {
    const kids = () => [...(typeof box === "string" ? document.querySelector(box) : box).querySelectorAll(sel || ":scope > *")];
    const keyOf = (n) => n.dataset?.key || n.dataset?.id || n;
    const first = new Map();
    kids().forEach((n) => { if (n.offsetParent) first.set(keyOf(n), n.getBoundingClientRect()); });
    const out = mutate && mutate();
    if (reduce) return out;
    kids().forEach((n) => {
      if (!n.offsetParent) return;
      const f = first.get(keyOf(n));
      const l = n.getBoundingClientRect();
      if (!f) { n.animate([{ opacity: 0, scale: 0.96 }, { opacity: 1, scale: 1 }], { duration: 320, easing: EASE }); return; }
      const dx = f.left - l.left, dy = f.top - l.top;
      if (dx || dy) n.animate([{ translate: `${dx}px ${dy}px` }, { translate: "0 0" }], { duration: 480, easing: EASE });
    });
    return out;
  }

  // ---------- 11. drag and drop ----------
  /* MI.sortable(list, {items, handle, group, onEnd(item, toList, index)})
     Lists with the same group accept each other's items (kanban columns, calendar days). */
  const groups = {};
  let dragging = false;
  addEventListener("touchmove", (e) => { if (dragging) e.preventDefault(); }, { passive: false });
  function sortable(list, o = {}) {
    if (!list || list._miSort) return;
    list._miSort = o;
    const isel = o.items || ":scope > *";
    if (o.group) { groups[o.group] = (groups[o.group] || []).filter((l) => l.isConnected); groups[o.group].push(list); }
    list.addEventListener("pointerdown", (e) => {
      if (e.button) return;
      const item = e.target.closest(isel.replace(":scope > ", ""));
      if (!item || item.parentElement !== list && !list.contains(item)) return;
      if (o.handle && !e.target.closest(o.handle)) return;
      if (e.target.closest("input,textarea,select,[contenteditable],[data-mi-nodrag]")) return;
      const touch = e.pointerType !== "mouse";
      let started = false, holdT, sx = e.clientX, sy = e.clientY, ox = 0, oy = 0, cur = list;
      const begin = () => {
        started = true;
        item.classList.add("mi-dragging");
        dragging = true;
        document.body.style.userSelect = "none";
      };
      if (touch) holdT = setTimeout(begin, 220);
      const move = (ev) => {
        if (!started) {
          if (touch) { if (Math.hypot(ev.clientX - sx, ev.clientY - sy) > 8) cleanup(); return; }
          if (Math.hypot(ev.clientX - sx, ev.clientY - sy) < 5) return;
          begin();
        }
        ev.preventDefault();
        const lists = o.group ? groups[o.group].filter((l) => l.isConnected) : [list];
        const over = lists.find((l) => { const r = l.getBoundingClientRect(); return ev.clientX >= r.left && ev.clientX <= r.right && ev.clientY >= r.top && ev.clientY <= r.bottom; }) || cur;
        lists.forEach((l) => l.classList.toggle("mi-drop-on", l === over && l !== list));
        const sibs = [...over.querySelectorAll(isel)].filter((n) => n !== item);
        let before = null;
        for (const s of sibs) { const r = s.getBoundingClientRect(); const horiz = o.axis === "x"; if (horiz ? ev.clientX < r.left + r.width / 2 : ev.clientY < r.top + r.height / 2) { before = s; break; } }
        const container = before ? before.parentElement : ((o.into && over.querySelector(o.into)) || over);
        if (!before && o.last) before = [...container.children].find((c) => c.matches(o.last)) || null;
        const needs = item.parentElement !== container || item.nextElementSibling !== before;
        if (needs) {
          const r0 = item.getBoundingClientRect();
          flip(over, () => container.insertBefore(item, before), isel);
          const r1 = item.getBoundingClientRect();
          ox += r1.left - r0.left; oy += r1.top - r0.top;
          cur = over;
        }
        item.style.translate = `${ev.clientX - sx - ox}px ${ev.clientY - sy - oy}px`;
      };
      const cleanup = () => {
        clearTimeout(holdT);
        removeEventListener("pointermove", move, true);
        removeEventListener("pointerup", up, true);
        removeEventListener("pointercancel", up, true);
        document.body.style.userSelect = "";
        dragging = false;
      };
      const up = () => {
        cleanup();
        if (!started) return;
        const t = item.style.translate || "0 0";
        item.style.translate = "";
        item.classList.remove("mi-dragging");
        (o.group ? groups[o.group] : [list]).forEach((l) => l.classList.remove("mi-drop-on"));
        if (!reduce) item.animate([{ translate: t }, { translate: "0 0" }], { duration: 380, easing: EASE });
        const idx = [...cur.querySelectorAll(isel)].indexOf(item);
        item.addEventListener("click", (c) => { c.stopPropagation(); c.preventDefault(); }, { capture: true, once: true });
        setTimeout(() => o.onEnd && o.onEnd(item, cur, idx), 0);
      };
      addEventListener("pointermove", move, { capture: true, passive: false });
      addEventListener("pointerup", up, true);
      addEventListener("pointercancel", up, true);
    });
  }

  // ---------- 13. toasts + undo ----------
  let toastBox, pending = null;
  function toastHost() {
    if (!toastBox || !toastBox.isConnected) {
      toastBox = document.createElement("div");
      toastBox.className = "mi-toasts";
      toastBox.setAttribute("role", "status");
      toastBox.setAttribute("aria-live", "polite");
      document.body.appendChild(toastBox);
    }
    return toastBox;
  }
  function toast(text, action, ms = 3200) {
    const t = document.createElement("div");
    t.className = "mi-toast";
    t.textContent = text;
    if (action) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = action.label;
      b.addEventListener("click", () => { action.run(); close(); });
      t.appendChild(b);
    }
    toastHost().appendChild(t);
    if (!reduce) t.animate([{ opacity: 0, translate: "0 14px", scale: 0.96 }, { opacity: 1, translate: "0 0", scale: 1 }], { duration: 380, easing: EASE });
    let done = false;
    const close = () => {
      if (done) return;
      done = true;
      const a = reduce ? null : t.animate([{ opacity: 1 }, { opacity: 0, translate: "0 10px" }], { duration: 220, easing: "ease-in" });
      a ? (a.onfinish = () => t.remove()) : t.remove();
    };
    const timer = setTimeout(close, ms);
    return { close: () => { clearTimeout(timer); close(); } };
  }
  /* MI.undo({el, label, commit}) hides el with a collapse, offers Undo for 5 s,
     then runs commit(). Undo brings el back exactly where it was. */
  function undo({ el, label = "Deleted", commit, ms = 5000, onUndo }) {
    if (pending) pending.flush();
    let gone = false;
    const h = el ? el.offsetHeight : 0;
    if (el) {
      el._miU?.cancel();
      const ov = el.style.overflow;
      el.style.overflow = "hidden";
      const a = reduce ? null : el.animate([{ height: h + "px", opacity: 1 }, { height: "0px", opacity: 0, marginTop: "0px", marginBottom: "0px", paddingTop: "0px", paddingBottom: "0px" }], { duration: 300, easing: EASE });
      const hide = () => { el.style.overflow = ov; el.hidden = true; };
      a ? (a.onfinish = hide) : hide();
      el._miU = a;
    }
    const finish = () => { if (gone) return; gone = true; pending = null; t.close(); el && el.remove(); commit && commit(); };
    const timer = setTimeout(finish, ms);
    const t = toast(label, {
      label: "Undo",
      run: () => {
        clearTimeout(timer);
        gone = true;
        pending = null;
        if (el) {
          el._miU?.cancel();
          el.hidden = false;
          el.style.overflow = "";
          const full = el.offsetHeight;
          if (!reduce) el.animate([{ height: "0px", opacity: 0, overflow: "hidden" }, { height: full + "px", opacity: 1, overflow: "hidden" }], { duration: 380, easing: EASE });
        }
        onUndo && onUndo();
      },
    }, ms);
    pending = { flush: () => { clearTimeout(timer); finish(); } };
    return pending;
  }
  addEventListener("pagehide", () => pending && pending.flush());

  // grow: run fn, then animate the element's height from before to after (show more, filters)
  function grow(el, fn) {
    if (!el) return fn && fn();
    const before = el.offsetHeight;
    const out = fn && fn();
    const after = el.offsetHeight;
    if (reduce || before === after) return out;
    el._miG?.cancel();
    const ov = el.style.overflow;
    el.style.overflow = "hidden";
    const a = el.animate([{ height: before + "px" }, { height: after + "px" }], { duration: 420, easing: EASE });
    el._miG = a;
    a.onfinish = a.oncancel = () => (el.style.overflow = ov);
    return out;
  }

  function morphOnce(btn, ms = 1600) {
    btn.classList.add("mi-on");
    clearTimeout(btn._miMo);
    btn._miMo = setTimeout(() => btn.classList.remove("mi-on"), ms);
  }

  // ---------- auto-enhance ----------
  function scan(root = document) {
    if (!root.querySelectorAll) return;
    const q = (s) => (s ? [...(root.matches?.(s) ? [root] : []), ...root.querySelectorAll(s)] : []);
    q("[data-mi-tabs]" + (opts.tabs ? "," + opts.tabs : "")).forEach(setupTabs);
    if (opts.roll) q(opts.roll).forEach((el) => el.setAttribute("data-mi-roll", ""));
    if (opts.count) q(opts.count).forEach((el) => { if (!el.dataset.miCount) el.dataset.miCount = "auto" + [...document.querySelectorAll(opts.count)].indexOf(el); });
    q("[data-mi-count]").forEach(setupCount);
    q("[data-mi-magnet]" + (opts.magnet ? "," + opts.magnet : "")).forEach(setupMagnet);
    q("[data-mi-spot]" + (opts.spot ? "," + opts.spot : "")).forEach(setupSpot);
    q("[data-mi-expand]").forEach((el) => { if (!el.hasAttribute("tabindex") && !/^(A|BUTTON)$/.test(el.tagName)) el.tabIndex = 0; if (!el.hasAttribute("aria-expanded")) el.setAttribute("aria-expanded", "false"); });
  }
  let queued = new Set(), raf = 0;
  new MutationObserver((ms) => {
    ms.forEach((m) => m.addedNodes.forEach((n) => n.nodeType === 1 && queued.add(n)));
    if (!raf) raf = setTimeout(() => { raf = 0; const list = [...queued]; queued.clear(); list.forEach((n) => n.isConnected && scan(n)); tabsets.forEach((b) => placeTabs(b)); }, 16);
  }).observe(document.documentElement, { childList: true, subtree: true });
  const start = () => { scan(); document.fonts?.ready.then(() => tabsets.forEach((b) => placeTabs(b, true))); };
  document.readyState === "loading" ? addEventListener("DOMContentLoaded", start) : start();

  window.MI = {
    init(o) { Object.assign(opts, o || {}); scan(); },
    scan, flip, slide, sortable, undo, toast, morphOnce, grow,
    tabs: (el) => (el._mi ? placeTabs(el) : setupTabs(el)),
    count: (el) => { el._mi = false; setupCount(el); },
    get reduce() { return reduce; },
  };
})();
