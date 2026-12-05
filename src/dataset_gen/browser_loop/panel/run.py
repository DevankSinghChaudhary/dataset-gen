"""Open Chromium with the dataset panel injected into every page.

Setup:  pip install playwright && python -m playwright install chromium
Run:    python run_panel.py [start_url]

Panel events are printed to stdout as one JSON object per line.
"""

import json
import sys
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

PANEL_DIR = Path(__file__).parent
START_URL = sys.argv[1] if len(sys.argv) > 1 else "https://github.com"

# Runs at the start of every new document, after panel.js itself.
BOOTSTRAP = """
;(() => {
  if (window !== window.top) return;   // top frame only, not iframes
  const panel = BrowserPanel.create({ css: __CSS__ });
  panel.on("*", (e) => window.panelEvent(JSON.stringify(e)));
  panel.setStatus("recording");
  panel.mount();
})();
"""

panel_js = (PANEL_DIR / "panel.js").read_text(encoding="utf-8")
css_json = json.dumps((PANEL_DIR / "style.css").read_text(encoding="utf-8"))
INIT_SCRIPT = panel_js + BOOTSTRAP.replace("__CSS__", css_json)


def on_event(payload: str) -> None:
    """Receives every panel event. Replace with collector.record(...) later."""
    print(json.dumps(json.loads(payload)), flush=True)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(no_viewport=True)
        context.expose_function("panelEvent", on_event)  # Python end of the bridge
        context.add_init_script(INIT_SCRIPT)  # every page, tab and navigation

        context.new_page().goto(START_URL)
        print("Browse freely. Close the browser window to stop.", file=sys.stderr)

        # Playwright only delivers panel events while it is being called, so wait in
        # short steps instead of blocking on input().
        while browser.is_connected() and context.pages:
            try:
                context.pages[0].wait_for_timeout(250)
            except PlaywrightError:
                pass  # that tab was just closed; the next pass uses another one

        if browser.is_connected():
            browser.close()


if __name__ == "__main__":
    main()
