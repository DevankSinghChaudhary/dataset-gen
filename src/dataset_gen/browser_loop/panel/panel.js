/*
 * panel.js - floating annotation panel for human-in-the-loop dataset collection.
 * Vanilla JS + Shadow DOM, no dependencies. The only global is window.BrowserPanel.
 *
 *   const panel = BrowserPanel.create();   // or create({ css: "<style.css text>" }) when injected
 *   panel.on("annotation", (e) => ...);    // "annotation" | "decision" | "navigation" | "panel"
 *   panel.on("*", (e) => ...);             // every event
 *   panel.mount();
 *
 * Every event looks like: { type, value, timestamp, url }
 */
(function () {
  "use strict";
  if (window.BrowserPanel) return; // already loaded in this document

  // Used to find style.css next to this file. Empty when injected through CDP.
  const scriptSrc = document.currentScript && document.currentScript.src;

  const HOST_ID = "browser-panel-host";
  const STATUSES = { idle: "Idle", recording: "Recording", paused: "Paused" };

  // Group name = event type. Option = [value, label, tone].
  const GROUPS = {
    annotation: { label: "Page relevance", options: [["useful", "Useful", "good"], ["not_useful", "Not useful", "bad"], ["uncertain", "Uncertain", "warn"]] },
    decision:   { label: "Decision",       options: [["continue", "Continue"], ["skip", "Skip"], ["save", "Save"]] },
    navigation: { label: "Task status",    options: [["done", "Done", "good"], ["blocked", "Blocked", "bad"]] },
  };

  // Stopped at the host element so the page's own bubbling handlers never see panel input.
  const ISOLATED_EVENTS = ["click", "dblclick", "contextmenu", "mousedown", "mouseup", "pointerdown",
                           "pointerup", "touchstart", "touchend", "keydown", "keyup", "keypress", "focusin"];

  // Tiny element builder. Avoids innerHTML, which pages with Trusted Types would reject.
  function h(tag, attrs, ...children) {
    const el = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs || {})) {
      if (value != null) el.setAttribute(key, value);
    }
    el.append(...children);
    return el;
  }

  function buildPanel() {
    const groups = Object.entries(GROUPS).map(([name, group]) =>
      h("div", { class: "group" },
        h("div", { class: "label" }, group.label),
        h("div", { class: "row", role: "group", "aria-label": group.label },
          ...group.options.map(([value, text, tone]) =>
            h("button", { type: "button", class: "opt", "data-group": name, "data-value": value, "data-tone": tone, "aria-pressed": "false" }, text)))));

    return h("div", { class: "panel" },
      h("div", { class: "header" },
        h("span", { class: "dot" }),
        h("span", { class: "status-text", role: "status" }),
        h("button", { type: "button", class: "icon", "data-action": "collapse" }),
        h("button", { type: "button", class: "icon", "data-action": "close", "aria-label": "Close panel" }, "\u00d7")),
      h("div", { class: "body" }, h("div", { class: "url" }), ...groups));
  }

  // "https://example.com/a/b?x=1" -> "example.com/a/b?x=1"
  function compactUrl(href) {
    try {
      const u = new URL(href);
      const path = u.pathname + u.search + u.hash;
      return (u.host + (path === "/" ? "" : path)) || href;
    } catch (err) {
      return href;
    }
  }

  function create(options = {}) {
    const listeners = new Map(); // event type (or "*") -> Set of callbacks
    const state = { annotation: null, decision: null, navigation: null, collapsed: false, status: "idle" };
    let host = null, shadow = null, root = null, timer = null, lastUrl = location.href;

    // ---- events -------------------------------------------------------------

    function on(type, callback) {
      if (typeof callback !== "function") throw new TypeError("callback must be a function");
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type).add(callback);
      return () => off(type, callback); // call the return value to unsubscribe
    }

    function off(type, callback) {
      const set = listeners.get(type);
      if (set) set.delete(callback);
    }

    function emit(type, value) {
      const event = Object.freeze({ type, value, timestamp: Date.now(), url: location.href });
      for (const key of [type, "*"]) {
        for (const callback of listeners.get(key) || []) {
          try { callback(event); } catch (err) { console.error("[BrowserPanel] listener threw:", err); }
        }
      }
      return event;
    }

    // ---- rendering ----------------------------------------------------------

    function render() {
      if (!shadow) return;
      const $ = (selector) => shadow.querySelector(selector);

      root.dataset.status = state.status;
      root.dataset.collapsed = String(state.collapsed);
      $(".status-text").textContent = STATUSES[state.status];

      const url = $(".url");
      url.textContent = compactUrl(location.href);
      url.title = location.href;

      const toggle = $('[data-action="collapse"]');
      toggle.textContent = state.collapsed ? "+" : "\u2212";
      toggle.setAttribute("aria-label", state.collapsed ? "Expand panel" : "Collapse panel");
      toggle.setAttribute("aria-expanded", String(!state.collapsed));

      for (const button of shadow.querySelectorAll(".opt")) {
        button.setAttribute("aria-pressed", String(state[button.dataset.group] === button.dataset.value));
      }
    }

    function loadStyles() {
      if (options.css) {
        // Constructed stylesheets are not blocked by a page's style-src CSP.
        const sheet = new CSSStyleSheet();
        sheet.replaceSync(options.css);
        shadow.adoptedStyleSheets = [sheet];
      } else if (scriptSrc) {
        const link = h("link", { rel: "stylesheet", href: new URL("style.css", scriptSrc).href });
        root.style.visibility = "hidden"; // avoid a flash of unstyled buttons
        link.onload = link.onerror = () => { root.style.visibility = ""; };
        shadow.prepend(link);
      } else {
        console.warn("[BrowserPanel] No styles loaded. Pass { css } to create() when injecting.");
      }
    }

    // ---- behaviour ----------------------------------------------------------

    function onClick(e) {
      const button = e.target.closest("button");
      if (!button) return;
      const { group, value, action } = button.dataset;

      if (group) {                       // selecting only records the choice; it never navigates
        state[group] = value;
        render();
        emit(group, value);
      } else if (action === "collapse") {
        state.collapsed = !state.collapsed;
        render();
        emit("panel", state.collapsed ? "collapsed" : "expanded");
      } else if (action === "close") {
        emit("panel", "closed");
        unmount();
      }
    }

    // Covers full URL changes seen by SPAs (pushState fires no event, so we also poll).
    function checkUrl() {
      if (location.href === lastUrl) return;
      lastUrl = location.href;
      state.annotation = state.decision = state.navigation = null; // selections belong to one page
      render();
      emit("panel", "url_changed");
    }

    function mount() {
      if (host) return api;
      if (!document.documentElement) { // injected before the document exists
        document.addEventListener("DOMContentLoaded", mount, { once: true });
        return api;
      }

      host = h("div", { id: HOST_ID, "data-browser-panel": "" });
      // Inline !important so host-page CSS cannot move, hide or restyle the panel.
      for (const [prop, value] of [["all", "initial"], ["display", "block"], ["position", "fixed"],
                                   ["right", "16px"], ["bottom", "16px"], ["z-index", "2147483647"]]) {
        host.style.setProperty(prop, value, "important");
      }
      const stop = (e) => e.stopPropagation();
      for (const type of ISOLATED_EVENTS) host.addEventListener(type, stop);

      shadow = host.attachShadow({ mode: "open" });
      root = buildPanel();
      shadow.append(root);
      loadStyles();
      shadow.addEventListener("click", onClick);

      lastUrl = location.href;
      timer = setInterval(checkUrl, 500);
      window.addEventListener("popstate", checkUrl);
      window.addEventListener("hashchange", checkUrl);

      render();
      document.documentElement.append(host);
      return api;
    }

    function unmount() {
      if (!host) return api;
      clearInterval(timer);
      window.removeEventListener("popstate", checkUrl);
      window.removeEventListener("hashchange", checkUrl);
      host.remove();
      host = shadow = root = null;
      return api;
    }

    // The panel can't know whether anything is being recorded; the host code tells it.
    function setStatus(status) {
      if (!Object.hasOwn(STATUSES, status)) throw new Error("status must be one of: " + Object.keys(STATUSES).join(", "));
      state.status = status;
      render();
    }

    function getState() {
      return { ...state, url: location.href };
    }

    const api = { on, off, mount, unmount, setStatus, getState, get host() { return host; } };
    return api;
  }

  window.BrowserPanel = {
    create,
    // True if a DOM event came from the panel. For use by future page-interaction recorders.
    isPanelEvent: (e) => e.composedPath().some((n) => n.nodeType === 1 && n.hasAttribute("data-browser-panel")),
  };
})();
