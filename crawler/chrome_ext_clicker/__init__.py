"""chrome_ext_clicker
=====================

A cross-platform Python toolkit for locating and clicking Chrome extension
icons in the browser toolbar by **extension name**, opening the extension's
popup, and interacting with elements inside it.

The package is organized into focused modules:

* :mod:`chrome_ext_clicker.exceptions`   - custom exception hierarchy
* :mod:`chrome_ext_clicker.config`       - runtime configuration dataclasses
* :mod:`chrome_ext_clicker.platform_paths` - cross-platform Chrome paths
* :mod:`chrome_ext_clicker.extensions`   - manifest.json parsing + i18n
* :mod:`chrome_ext_clicker.browser`      - Chrome window discovery / activation
* :mod:`chrome_ext_clicker.ocr`          - pytesseract wrapper
* :mod:`chrome_ext_clicker.image_match`  - opencv / pyautogui template match
* :mod:`chrome_ext_clicker.humanize`     - anti-detection / human-like I/O
* :mod:`chrome_ext_clicker.toolbar`      - toolbar + puzzle menu clicker
* :mod:`chrome_ext_clicker.popup`        - popup detection + interaction
* :mod:`chrome_ext_clicker.clicker`      - high-level Facade
* :mod:`chrome_ext_clicker.cli`          - command-line entry point

The top-level public API is intentionally small; import what you need:

    from chrome_ext_clicker import ChromeExtensionClicker, Config
    from chrome_ext_clicker import (
        ChromeExtClickerError,
        ChromeNotFoundError,
        ExtensionNotInstalledError,
    )
"""

from __future__ import annotations

__version__ = "0.1.0"

# Re-export exceptions (always safe — no heavy deps).
from .exceptions import (
    ChromeExtClickerError,
    ChromeNotFoundError,
    ChromeWindowNotActiveError,
    ExtensionNotInstalledError,
    ExtensionIconNotFoundError,
    PopupNotOpenedError,
    PopupInteractionError,
    UnsupportedPlatformError,
)

# Re-export config dataclasses.
from .config import Config, HumanizationConfig

# NOTE: ChromeExtensionClicker is deliberately *not* imported here to keep
# `import chrome_ext_clicker` lightweight (it pulls in pyautogui/opencv).
# Users should do: `from chrome_ext_clicker.clicker import ChromeExtensionClicker`
# or `from chrome_ext_clicker import ChromeExtensionClicker` which will lazy
# import below.


def __getattr__(name: str):  # pragma: no cover - trivial lazy loader
    """Lazy-load heavy symbols to keep package import cheap."""
    if name == "ChromeExtensionClicker":
        from .clicker import ChromeExtensionClicker

        return ChromeExtensionClicker
    raise AttributeError(f"module 'chrome_ext_clicker' has no attribute {name!r}")


__all__ = [
    "__version__",
    # Facade (lazy)
    "ChromeExtensionClicker",
    # Config
    "Config",
    "HumanizationConfig",
    # Exceptions
    "ChromeExtClickerError",
    "ChromeNotFoundError",
    "ChromeWindowNotActiveError",
    "ExtensionNotInstalledError",
    "ExtensionIconNotFoundError",
    "PopupNotOpenedError",
    "PopupInteractionError",
    "UnsupportedPlatformError",
]
