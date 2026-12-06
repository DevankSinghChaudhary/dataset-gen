"""Configuration for the browser session.

The default mode is *persistent*: a dedicated Chromium profile directory
(default ``data/browser-profile/``) is reused across collection tasks and
across collector restarts, so cookies, local storage, and site preferences
survive.

This is *session continuity*, not fingerprint spoofing or anti-detection.
A single dedicated profile is used; no proxy rotation, stealth patches, or
automatic verification solving is performed. If a site presents a
verification challenge, the human handles it normally.

Public surface::

    from dataset_gen.browser import BrowserConfig

    cfg = BrowserConfig()                          # persistent, data/browser-profile
    cfg = BrowserConfig(profile_dir="~/dg-profile")# custom path
    cfg = BrowserConfig(persistent=False)          # fresh ephemeral context (legacy)
    cfg = BrowserConfig(reset_profile=True)        # wipe profile before launch
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Union

# Default profile location, relative to the collector's working directory.
DEFAULT_PROFILE_DIR: Path = Path("data") / "browser-profile"


@dataclass
class BrowserConfig:
    """Browser launch / profile configuration.

    Attributes
    ----------
    persistent
        When ``True`` (default), launch via
        ``chromium.launch_persistent_context(profile_dir, ...)`` so the profile
        is reused across runs. When ``False``, fall back to the legacy
        ``launch()`` + ``new_context()`` ephemeral behaviour.
    profile_dir
        Profile directory. Only used when ``persistent`` is ``True``. Created
        automatically if missing. Must NOT point at your personal everyday
        browser profile.
    reset_profile
        One-shot: if ``True``, the profile directory is wiped before launch.
        Useful for clean-room collection. The wipe is guarded (see
        :func:`reset_profile_dir`) so unrelated data is not touched.
    """

    persistent: bool = True
    profile_dir: Path = field(default_factory=lambda: DEFAULT_PROFILE_DIR)
    reset_profile: bool = False

    def __post_init__(self) -> None:
        # Normalise to an absolute Path so the same value works regardless of
        # later cwd changes (the persistent context locks the directory).
        self.profile_dir = Path(self.profile_dir).expanduser().resolve()


def reset_profile_dir(profile: Union[str, Path]) -> None:
    """Wipe *profile* safely.

    Refuses to delete paths that are obviously not a dedicated collection
    profile: the filesystem root, the user's home directory, the current
    working directory, or a path whose name is empty. This is a guardrail
    against misconfiguration (e.g. ``profile_dir="/"`` or ``~``); it is not a
    substitute for pointing ``profile_dir`` at a dedicated directory.
    """
    resolved = Path(profile).expanduser().resolve()
    home = Path.home().resolve()
    cwd = Path.cwd().resolve()
    root = Path("/").resolve()

    unsafe = {home, cwd, root}
    if resolved in unsafe:
        raise ValueError(
            f"Refusing to reset profile at unsafe path: {resolved} "
            f"(matches home/cwd/root). Point profile_dir at a dedicated "
            f"collection directory instead."
        )
    # Reject the case where the path is a bare drive or has no final component.
    if resolved.name == "":
        raise ValueError(f"Refusing to reset profile with empty name: {resolved}")

    if resolved.exists():
        shutil.rmtree(resolved)


__all__ = ["BrowserConfig", "reset_profile_dir", "DEFAULT_PROFILE_DIR"]
