"""Example: collect a human-controlled browser session with dataset_gen.

Two ways to run:

1) Unattended sample (drives a self-driving fixture page headlessly so it
   produces a dataset without a real human)::

       cd <project root>
       PYTHONPATH=. python examples/collect_demo.py

   This writes ``sample_session/events.jsonl`` plus per-observation JPEGs.

2) Real human use (a visible browser you control; the panel ends the run)::

       PYTHONPATH=. python examples/collect_demo.py \\
           --url https://example.com --out ./my_session --headless false
"""

from __future__ import annotations

import argparse
import http.server
import socketserver
import threading
from pathlib import Path

from dataset_gen.browser import BrowserConfig, JsonlRecorder, browser_loop

FIXTURES = (
    Path(__file__).resolve().parent.parent / "dataset_gen" / "browser" / "fixtures"
)


def _serve(directory: Path):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(directory), **k)

        def log_message(self, *a):
            pass

    httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/"


def main() -> int:
    ap = argparse.ArgumentParser(description="Collect a dataset_gen browser session.")
    ap.add_argument(
        "--url", default=None, help="Start URL. Defaults to the self-driving fixture."
    )
    ap.add_argument(
        "--out", default=str(Path(__file__).resolve().parent.parent / "sample_session")
    )
    ap.add_argument("--headless", default="true", choices=["true", "false"])
    ap.add_argument(
        "--max-duration", type=float, default=30.0, help="Absolute cap in seconds."
    )
    ap.add_argument(
        "--profile-dir",
        default=None,
        help="Persistent Chromium profile directory. Defaults to data/browser-profile/. "
        "Reused across runs so cookies/local storage survive.",
    )
    ap.add_argument(
        "--no-persistent",
        action="store_true",
        help="Disable the persistent profile (legacy ephemeral context).",
    )
    ap.add_argument(
        "--reset-profile",
        action="store_true",
        help="Wipe the profile directory before launch. Use for clean-room collection.",
    )
    args = ap.parse_args()

    config = BrowserConfig(
        persistent=not args.no_persistent,
        profile_dir=args.profile_dir or BrowserConfig().profile_dir,
        reset_profile=args.reset_profile,
    )

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    httpd = None
    url = args.url
    if url is None:
        httpd, base = _serve(FIXTURES)
        url = base + "app_robot.html"
        print(f"[demo] serving fixture site at {base}")
        print(f"[demo] collecting self-driving sample -> {out}")
    else:
        print(f"[demo] collecting human session from {url} -> {out}")

    with JsonlRecorder(out) as rec:
        result = browser_loop(
            url,
            recorder=rec,
            headless=(args.headless == "true"),
            max_duration_s=args.max_duration,
            config=config,
        )

    print(f"[demo] done: status={result.status} reason={result.reason}")
    print(f"[demo] events={result.event_count} duration_ms={result.duration_ms}")
    print(f"[demo] trace: {out / 'events.jsonl'}")
    shots = sorted(out.glob("*.jpg"))
    print(f"[demo] screenshots: {len(shots)} file(s)")

    if httpd is not None:
        httpd.shutdown()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
