"""Python side of the browser instrumentation.

Responsibilities:
  * Load the JS assets bundled with the package (panel.js, style.css,
    snapshot.js, instrumentation.js).
  * Compose the single init script that Playwright injects into every new
    document. Order matters: ``panel.js`` defines ``window.BrowserPanel``,
    then a bootstrap mounts it and routes its events to the Python bridge,
    then ``instrumentation.js`` attaches the human-interaction listeners
    (it relies on ``BrowserPanel.isPanelEvent`` and the ``__dgRecord`` binding).
  * Parse the raw JSON payloads that arrive from the browser bridge into
    plain Python dicts.

The panel's public API (``create``/``on``/``mount``/``setStatus``/...) is used
as-is and is NOT modified. We only change *how Python receives* its events:
everything flows through one ``expose_binding`` (``__dgRecord``) so that each
event carries its originating page, which lets us support multiple tabs.
"""

from __future__ import annotations

import json
from importlib import resources
from typing import Any, Dict

_ASSETS = resources.files("dataset_gen.browser.assets")


def _read(name: str) -> str:
    return (_ASSETS / name).read_text(encoding="utf-8")


# Cache asset text; it never changes during a run.
_PANEL_JS: str | None = None
_STYLE_CSS: str | None = None
_SNAPSHOT_JS: str | None = None
_INSTRUMENTATION_JS: str | None = None


def panel_js() -> str:
    global _PANEL_JS
    if _PANEL_JS is None:
        _PANEL_JS = _read("panel.js")
    return _PANEL_JS


def style_css() -> str:
    global _STYLE_CSS
    if _STYLE_CSS is None:
        _STYLE_CSS = _read("style.css")
    return _STYLE_CSS


def snapshot_js() -> str:
    """Jev's DOM observation script (reused verbatim)."""
    global _SNAPSHOT_JS
    if _SNAPSHOT_JS is None:
        _SNAPSHOT_JS = _read("snapshot.js")
    return _SNAPSHOT_JS


def instrumentation_js() -> str:
    global _INSTRUMENTATION_JS
    if _INSTRUMENTATION_JS is None:
        _INSTRUMENTATION_JS = _read("instrumentation.js")
    return _INSTRUMENTATION_JS


# Mounts the panel and forwards every panel event to the Python bridge. The
# bridge name (__dgRecord) is exposed via Playwright ``expose_binding``.
_PANEL_BOOTSTRAP = """
;(function () {
  if (window !== window.top) return;
  try {
    var panel = BrowserPanel.create({ css: __PANEL_CSS__ });
    panel.on("*", function (e) {
      window.__dgRecord(JSON.stringify({
        source: "panel",
        panel_type: e.type,          // annotation | decision | navigation | panel
        value: e.value,
        ts: e.timestamp,
        url: e.url
      }));
    });
    panel.setStatus("recording");
    window.__dgPanel = panel;
    panel.mount();
  } catch (err) {
    console.error("[dataset_gen] BrowserPanel mount failed:", err);
  }
})();
"""


def build_init_script() -> str:
    """Compose the full init script injected into every new document."""
    css_json = json.dumps(style_css())
    return (
        panel_js()
        + "\n"
        + _PANEL_BOOTSTRAP.replace("__PANEL_CSS__", css_json)
        + "\n"
        + instrumentation_js()
    )


def parse_raw(payload: str) -> Dict[str, Any]:
    """Parse a JSON payload received from the browser bridge."""
    return json.loads(payload)


__all__ = [
    "build_init_script",
    "parse_raw",
    "panel_js",
    "style_css",
    "snapshot_js",
    "instrumentation_js",
]
