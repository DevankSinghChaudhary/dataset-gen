/*
 * instrumentation.js - captures real human browser interactions for dataset_gen.
 *
 * Runs in the top frame's main world, after panel.js (so window.BrowserPanel exists).
 * Sends one JSON string per interaction to Python via window.__dgRecord(payload).
 *
 * Design rules:
 *   - Panel interactions are filtered out with BrowserPanel.isPanelEvent(e).
 *   - Passwords / tokens / sensitive fields are never recorded as values.
 *   - High-frequency streams (scroll, keystrokes) are debounced, not emitted per tick.
 *   - __jevFast node ids are initialized to match snapshot.js, so a click's `node`
 *     can be correlated with the same element in a later observation.
 */
(function () {
  "use strict";
  if (window.__dgInstrumentation) return; // idempotent across re-injection in same document
  if (window !== window.top) return;      // top frame only

  var VIEW_ID = (crypto && crypto.randomUUID) ? crypto.randomUUID()
                : (Date.now().toString(36) + Math.random().toString(36).slice(2));
  var SEND = (typeof window.__dgRecord === "function")
    ? function (obj) { try { window.__dgRecord(JSON.stringify(obj)); } catch (e) {} }
    : function () {};

  // ---- __jevFast identity, kept compatible with snapshot.js ----------------
  function ensureCache() {
    window.__jevFast ||= { ids: new WeakMap(), nodes: new Map(), next: 1 };
    return window.__jevFast;
  }
  function identity(e) {
    var c = ensureCache();
    if (!c.ids.has(e)) c.ids.set(e, c.next++);
    var id = c.ids.get(e);
    c.nodes.set(id, e);
    return id;
  }

  function roleOf(e) {
    var explicit = e.getAttribute && e.getAttribute("role");
    if (explicit) return explicit;
    var t = e.tagName, ty = ((e.type || "") + "").toLowerCase();
    if (t === "BUTTON" || t === "SUMMARY") return "button";
    if (t === "A") return "link";
    if (t === "SELECT") return "combobox";
    if (t === "TEXTAREA" || e.isContentEditable) return "textbox";
    if (t === "INPUT") {
      if (["checkbox", "radio"].includes(ty)) return ty;
      if (["button", "submit", "reset", "image"].includes(ty)) return "button";
      if (ty === "search") return "searchbox";
      if (ty === "number") return "spinbutton";
      return "textbox";
    }
    return null;
  }

  function labelOf(e, seen) {
    seen = seen || new Set();
    if (!e || seen.has(e)) return "";
    seen.add(e);
    var ref = (e.getAttribute && e.getAttribute("aria-labelledby")) || "";
    var refText = ref.split(/\s+/).map(function (id) { return labelOf(document.getElementById(id), seen); })
      .filter(Boolean).join(" ");
    if (refText) return refText;
    if (e.getAttribute && e.getAttribute("aria-label")) return e.getAttribute("aria-label");
    if (e.labels) return [].map.call(e.labels, function (l) { return labelOf(l, seen); }).filter(Boolean).join(" ");
    if (["button", "submit", "reset"].includes((e.type || "").toLowerCase())) return e.value || "";
    if (e.getAttribute && e.getAttribute("alt")) return e.getAttribute("alt");
    var txt = "";
    if (e.tagName !== "INPUT") {
      txt = [].map.call(e.childNodes, function (n) {
        return n.nodeType === 3 ? n.textContent
          : (n.nodeType === 1 && n.getAttribute && n.getAttribute("aria-hidden") !== "true") ? labelOf(n, seen) : "";
      }).join(" ").trim();
    }
    if (txt) return txt;
    if (e.getAttribute) {
      if (e.getAttribute("title")) return e.getAttribute("title");
      if (e.getAttribute("placeholder")) return e.getAttribute("placeholder");
    }
    return "";
  }

  function rectOf(e) {
    var r = e.getBoundingClientRect ? e.getBoundingClientRect() : { x: 0, y: 0, width: 0, height: 0 };
    return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) };
  }

  function describe(e) {
    if (!e || e.nodeType !== 1) return null;
    return {
      tag: e.tagName.toLowerCase(),
      type: e.getAttribute ? (e.getAttribute("type") || null) : null,
      id: e.id || null,
      name: e.getAttribute ? (e.getAttribute("name") || null) : null,
      role: roleOf(e),
      label: (labelOf(e) || "").slice(0, 300),
      href: e.getAttribute ? (e.getAttribute("href") || null) : null,
      rect: rectOf(e),
      node: identity(e),
      aria: {
        expanded: e.getAttribute ? e.getAttribute("aria-expanded") : null,
        checked: e.getAttribute ? e.getAttribute("aria-checked") : null,
        selected: e.getAttribute ? e.getAttribute("aria-selected") : null
      }
    };
  }

  // ---- sensitive-field detection (no values recorded for these) -----------
  function isSensitive(el) {
    if (!el) return false;
    var ty = ((el.type || "") + "").toLowerCase();
    if (["password", "file", "hidden"].includes(ty)) return true;
    var ac = ((el.getAttribute && el.getAttribute("autocomplete")) || "").toLowerCase();
    if (/(cc-number|cc-csc|cc-exp|current-password|new-password|one-time-code|otp|pin|ssn|security-code|transactional-pin)/.test(ac)) return true;
    var n = ((el.name || el.id || "") + "").toLowerCase();
    if (/(password|passwd|pwd|passcode|token|secret|ssn|social.security|creditcard|credit.card|cardnumber|card-number|cvv|cvc|csc|pan)/.test(n)) return true;
    return false;
  }

  function isPanelEvent(e) {
    return window.BrowserPanel && typeof window.BrowserPanel.isPanelEvent === "function"
      && window.BrowserPanel.isPanelEvent(e);
  }

  function base(kind) {
    return { source: "web", kind: kind, ts: Date.now(), url: location.href, view_id: VIEW_ID };
  }

  // ---- click ---------------------------------------------------------------
  // Capture-phase so we see the event before page handlers can stopPropagation,
  // then we drop it if it originated inside the panel.
  document.addEventListener("click", function (e) {
    if (isPanelEvent(e)) return;
    var el = e.target.closest ? e.target.closest("a,button,input,select,textarea,summary,[contenteditable='true'],[role]") : e.target;
    if (!el) el = e.target;
    var ev = base("click");
    ev.target = describe(el);
    ev.modifiers = { alt: e.altKey, ctrl: e.ctrlKey, meta: e.metaKey, shift: e.shiftKey };
    SEND(ev);
  }, true);

  // ---- text input (debounced per field, trailing) --------------------------
  var inputTimers = {};      // key -> timeout id
  var inputLast = {};        // key -> {target, value, redacted}
  function keyOf(el) { return identity(el); }
  function flushInput(key) {
    var rec = inputLast[key]; if (!rec) return;
    delete inputLast[key]; delete inputTimers[key];
    var ev = base("input");
    ev.target = describe(rec.target);
    ev.value = rec.redacted ? "[redacted]" : String(rec.value).slice(0, 4000);
    ev.redacted = rec.redacted;
    SEND(ev);
  }
  document.addEventListener("input", function (e) {
    if (isPanelEvent(e)) return;
    var el = e.target;
    if (!el || el.nodeType !== 1) return;
    var sensitive = isSensitive(el);
    var key = keyOf(el);
    inputLast[key] = { target: el, value: el.value != null ? el.value : (el.innerText || ""), redacted: sensitive };
    if (inputTimers[key]) clearTimeout(inputTimers[key]);
    inputTimers[key] = setTimeout(function () { flushInput(key); }, 350);
  }, true);
  document.addEventListener("blur", function (e) {
    if (isPanelEvent(e)) return;
    var el = e.target; if (!el) return;
    var key = keyOf(el);
    if (inputLast[key]) flushInput(key);
  }, true);

  // ---- keydown (meaningful keys only) --------------------------------------
  var MEANINGFUL_CODES = ["Enter","Tab","Escape","ArrowUp","ArrowDown","ArrowLeft","ArrowRight",
    "Backspace","Delete","Home","End","PageUp","PageDown"," "];
  document.addEventListener("keydown", function (e) {
    if (isPanelEvent(e)) return;
    var meaningful = MEANINGFUL_CODES.includes(e.key) || e.ctrlKey || e.metaKey || e.altKey || /^F\d{1,2}$/.test(e.key);
    if (!meaningful) return;
    var el = e.target;
    var sensitive = isSensitive(el);
    // Don't leak printable characters typed into sensitive fields.
    if (sensitive && e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) return;
    var ev = base("keydown");
    ev.target = el && el.nodeType === 1 ? describe(el) : null;
    ev.key = sensitive ? "[redacted]" : e.key;
    ev.code = e.code;
    ev.modifiers = { alt: e.altKey, ctrl: e.ctrlKey, meta: e.metaKey, shift: e.shiftKey };
    SEND(ev);
  }, true);

  // ---- form submit ---------------------------------------------------------
  document.addEventListener("submit", function (e) {
    if (isPanelEvent(e)) return;
    var form = e.target;
    if (!form || form.tagName !== "FORM") return;
    var ev = base("submit");
    ev.target = {
      tag: "form", action: form.getAttribute("action") || form.action || null,
      method: (form.getAttribute("method") || form.method || "get").toLowerCase()
    };
    SEND(ev);
  }, true);

  // ---- scroll (debounced; one event per gesture) ---------------------------
  var scrollTimer = null, lastScroll = null;
  function flushScroll() {
    scrollTimer = null;
    var now = { x: window.scrollX, y: window.scrollY, h: document.documentElement.scrollHeight };
    if (lastScroll && Math.abs(now.y - lastScroll.y) < 1 && Math.abs(now.x - lastScroll.x) < 1) return;
    lastScroll = now;
    var ev = base("scroll");
    ev.scroll = now;
    SEND(ev);
  }
  window.addEventListener("scroll", function () {
    if (scrollTimer) clearTimeout(scrollTimer);
    scrollTimer = setTimeout(flushScroll, 220);
  }, true);

  // ---- navigation: SPA pushState/replaceState + history + hashchange -------
  var lastUrl = location.href;
  function nav(navKind, to) {
    var from = lastUrl;
    lastUrl = to || location.href;
    if (from === lastUrl) return;
    var ev = base("navigation");
    ev.nav_kind = navKind;
    ev.from = from;
    ev.to = lastUrl;
    SEND(ev);
  }
  ["pushState", "replaceState"].forEach(function (fn) {
    var orig = history[fn];
    if (typeof orig !== "function") return;
    history[fn] = function () {
      var ret = orig.apply(this, arguments);
      nav(fn === "pushState" ? "spa_push" : "spa_replace", location.href);
      return ret;
    };
  });
  window.addEventListener("popstate", function () { nav("history", location.href); });
  window.addEventListener("hashchange", function () { nav("hashchange", location.href); });

  // ---- page_ready: emitted once per document, marks an observation point ---
  function pageReady() {
    lastUrl = location.href;
    SEND(Object.assign(base("page_ready"), { nav_kind: "load" }));
  }
  if (document.readyState === "complete" || document.readyState === "interactive") {
    pageReady();
  } else {
    document.addEventListener("DOMContentLoaded", pageReady, { once: true });
  }

  window.__dgInstrumentation = { viewId: VIEW_ID };
})();
