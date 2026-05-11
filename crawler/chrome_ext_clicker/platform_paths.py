"""Cross-platform resolution of Chrome's ``User Data`` directory.

The ``User Data`` directory is where Chrome stores per-profile state
including installed extensions under ``<Profile>/Extensions/<ext_id>/<ver>``.

This module:

* returns the platform-default location,
* honors the ``CHROME_USER_DATA_DIR`` environment variable (for users with
  a custom ``--user-data-dir``),
* lets tests monkeypatch :func:`platform.system` and :data:`os.environ`
  without touching the filesystem,
* exposes helpers to resolve a profile's ``Extensions`` subdirectory.

No I/O is performed by the resolver functions themselves — they just build
paths; callers decide whether the path must exist.
"""

from __future__ import annotations

import os
import platform
from pathlib import Path
from typing import Optional

from .exceptions import UnsupportedPlatformError

ENV_VAR = "CHROME_USER_DATA_DIR"


# ---------------------------------------------------------------------------
# Platform-default locations
# ---------------------------------------------------------------------------


def _windows_default() -> Path:
    """``%LOCALAPPDATA%\\Google\\Chrome\\User Data``."""
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        base = Path(local_appdata)
    else:  # Fallback: derive from USERPROFILE.
        base = Path(os.environ.get("USERPROFILE", Path.home())) / "AppData" / "Local"
    return base / "Google" / "Chrome" / "User Data"


def _macos_default() -> Path:
    """``~/Library/Application Support/Google/Chrome``."""
    return Path.home() / "Library" / "Application Support" / "Google" / "Chrome"


def _linux_default() -> Path:
    """``~/.config/google-chrome`` (most distros)."""
    # Respect XDG_CONFIG_HOME if present.
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "google-chrome"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_chrome_user_data_dir(override: Optional[Path] = None) -> Path:
    """Return the Chrome ``User Data`` directory to use.

    Resolution order:

    1. ``override`` argument (if provided).
    2. ``CHROME_USER_DATA_DIR`` environment variable.
    3. Platform default.

    The returned path is **not** guaranteed to exist — callers that need
    existence should check explicitly and raise an appropriate
    :class:`chrome_ext_clicker.exceptions.ExtensionNotInstalledError`.

    Raises
    ------
    UnsupportedPlatformError
        If the host OS is not recognized.
    """
    if override is not None:
        return Path(override).expanduser()

    env_value = os.environ.get(ENV_VAR)
    if env_value:
        return Path(env_value).expanduser()

    system = platform.system()
    if system == "Windows":
        return _windows_default()
    if system == "Darwin":
        return _macos_default()
    if system == "Linux":
        return _linux_default()
    raise UnsupportedPlatformError(
        f"Unsupported OS {system!r}; set {ENV_VAR} to the Chrome "
        "User Data directory manually."
    )


def get_profile_dir(
    profile: str = "Default",
    *,
    user_data_dir: Optional[Path] = None,
) -> Path:
    """Return ``<user_data_dir>/<profile>`` for the given profile name."""
    root = get_chrome_user_data_dir(user_data_dir)
    return root / profile


def get_extensions_dir(
    profile: str = "Default",
    *,
    user_data_dir: Optional[Path] = None,
) -> Path:
    """Return ``<user_data_dir>/<profile>/Extensions``."""
    return get_profile_dir(profile, user_data_dir=user_data_dir) / "Extensions"


def profile_exists(
    profile: str = "Default",
    *,
    user_data_dir: Optional[Path] = None,
) -> bool:
    """Return True iff the profile directory exists on disk."""
    return get_profile_dir(profile, user_data_dir=user_data_dir).is_dir()


__all__ = [
    "ENV_VAR",
    "get_chrome_user_data_dir",
    "get_profile_dir",
    "get_extensions_dir",
    "profile_exists",
]
