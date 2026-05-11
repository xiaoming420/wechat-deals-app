"""Custom exception hierarchy for ``chrome_ext_clicker``.

All exceptions raised by the package inherit from
:class:`ChromeExtClickerError` so callers can catch a single base class.

Hierarchy
---------

ChromeExtClickerError                     (base)
├── ChromeNotFoundError                   Chrome process / window not running
├── ChromeWindowNotActiveError            Window found but could not be focused
├── ExtensionNotInstalledError            Name not found in local Extensions dir
├── ExtensionIconNotFoundError            Neither toolbar nor puzzle menu hit
├── PopupNotOpenedError                   Click succeeded but popup never appeared
└── PopupInteractionError                 Interaction inside popup failed
"""

from __future__ import annotations

from typing import Optional


class ChromeExtClickerError(Exception):
    """Base class for every error raised by this package.

    Parameters
    ----------
    message:
        Human-readable explanation of the failure.
    cause:
        Optional underlying exception. If provided, it is preserved via
        ``__cause__`` for easy inspection while still letting callers log a
        single flat message.
    """

    def __init__(self, message: str, *, cause: Optional[BaseException] = None) -> None:
        super().__init__(message)
        self.message = message
        if cause is not None:
            self.__cause__ = cause

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.message


class ChromeNotFoundError(ChromeExtClickerError):
    """Raised when no running Google Chrome window can be discovered.

    Typical causes:

    * Chrome is not launched.
    * The user is running a fork (Chromium, Brave, Edge) whose window title
      does not match the expected pattern.
    """


class ChromeWindowNotActiveError(ChromeExtClickerError):
    """Raised when the Chrome window was located but could not be activated.

    On Windows this commonly happens when another process currently owns
    foreground focus and the OS denies ``SetForegroundWindow``.  On macOS it
    usually means Accessibility permission has not been granted.
    """


class ExtensionNotInstalledError(ChromeExtClickerError):
    """Raised when the requested extension name is absent from the local
    Chrome ``Extensions`` directory for the selected profile."""


class ExtensionIconNotFoundError(ChromeExtClickerError):
    """Raised when the extension is installed but its icon / menu entry
    could not be located on screen (both the pinned-toolbar and the puzzle
    menu fallback failed)."""


class PopupNotOpenedError(ChromeExtClickerError):
    """Raised when the extension icon was clicked but no popup window
    appeared within the configured timeout."""


class PopupInteractionError(ChromeExtClickerError):
    """Raised when an operation inside an already-open popup fails (e.g.
    target element not found, click dispatched outside popup bounds)."""


class UnsupportedPlatformError(ChromeExtClickerError):
    """Raised when the host OS is not one of Windows / macOS / Linux.

    Users on unusual platforms can set ``CHROME_USER_DATA_DIR`` manually
    to continue using the package, since only path resolution is
    platform-gated — all other modules work fine via pyautogui.
    """


__all__ = [
    "ChromeExtClickerError",
    "ChromeNotFoundError",
    "ChromeWindowNotActiveError",
    "ExtensionNotInstalledError",
    "ExtensionIconNotFoundError",
    "PopupNotOpenedError",
    "PopupInteractionError",
    "UnsupportedPlatformError",
]
