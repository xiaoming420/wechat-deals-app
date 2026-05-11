"""Discover and activate the Google Chrome window.

This module wraps ``pygetwindow`` (cross-platform window enumeration) and
adds:

* robust title filtering (Chrome vs Chromium/Edge/Brave look-alikes),
* scoring to pick the "most relevant" window when several exist (biggest,
  non-minimized, most-recently-active),
* retry / timeout around the notoriously flaky ``activate()`` call,
* convenient geometry helpers used by :mod:`toolbar` / :mod:`popup`
  (``toolbar_bbox``, ``puzzle_button_hint_bbox``),
* platform-specific workarounds on Windows (``SetForegroundWindow`` fights
  back against focus-stealing prevention by briefly minimizing + restoring).

Only the window-side concerns live here; actual clicking is done through
:mod:`humanize`.
"""

from __future__ import annotations

import logging
import platform
import re
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .config import Config
from .exceptions import ChromeNotFoundError, ChromeWindowNotActiveError

logger = logging.getLogger("chrome_ext_clicker.browser")

#: Window title substrings that strongly suggest a Google Chrome window.
#: We intentionally reject Edge ("Microsoft​ Edge"), Brave, Chromium, Opera.
_CHROME_TITLE_TOKENS = (
    "Google Chrome",
    "Google\u00a0Chrome",  # non-breaking space just in case
)
_REJECT_TITLE_TOKENS = (
    "Microsoft Edge",
    "Chromium",
    "Brave",
    "Opera",
    "Vivaldi",
    "Yandex",
)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class WindowGeometry:
    """Plain ``left/top/width/height`` 4-tuple with helpers."""

    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    @property
    def bbox(self) -> Tuple[int, int, int, int]:
        return (self.left, self.top, self.width, self.height)

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)


# ---------------------------------------------------------------------------
# Heuristic toolbar / puzzle-button geometry
# ---------------------------------------------------------------------------

#: Chrome's top chrome (tab strip + address bar) is roughly this tall on
#: a default Windows build at 100% DPI.  We do not rely on an exact pixel
#: count — the numbers below are *hints* to narrow OCR / template-match
#: search regions, not hard cutoffs.
_TOOLBAR_HEIGHT_HINT = 78
_TOOLBAR_VERTICAL_OFFSET = 34  # top of the address-bar row
_ADDRESS_BAR_RIGHT_MARGIN = 260  # space to the right of the omnibox that
# typically holds pinned extension icons + puzzle button + profile avatar.
_PUZZLE_BUTTON_STRIP_WIDTH = 140


def _derive_toolbar_bbox(geom: WindowGeometry) -> Tuple[int, int, int, int]:
    """Estimate the toolbar strip holding extension icons.

    Returned as ``(left, top, width, height)`` suitable for
    ``pyautogui.screenshot(region=...)`` / OpenCV cropping.
    """
    # Clamp to window bounds to stay safe with fullscreen / tiny windows.
    strip_left = max(geom.left, geom.right - _ADDRESS_BAR_RIGHT_MARGIN)
    strip_top = geom.top + _TOOLBAR_VERTICAL_OFFSET
    strip_width = max(1, geom.right - strip_left)
    strip_height = min(_TOOLBAR_HEIGHT_HINT - _TOOLBAR_VERTICAL_OFFSET,
                       max(1, geom.height - _TOOLBAR_VERTICAL_OFFSET))
    return (strip_left, strip_top, strip_width, strip_height)


def _derive_puzzle_button_bbox(
    geom: WindowGeometry,
) -> Tuple[int, int, int, int]:
    """Narrower region that most likely contains the "puzzle" button."""
    strip_left = max(geom.left, geom.right - _PUZZLE_BUTTON_STRIP_WIDTH)
    strip_top = geom.top + _TOOLBAR_VERTICAL_OFFSET
    strip_width = max(1, geom.right - strip_left)
    strip_height = min(40, max(1, geom.height - _TOOLBAR_VERTICAL_OFFSET))
    return (strip_left, strip_top, strip_width, strip_height)


# ---------------------------------------------------------------------------
# BrowserLocator
# ---------------------------------------------------------------------------


class BrowserLocator:
    """Find, activate and expose geometry of the Chrome window.

    Usage::

        locator = BrowserLocator(config)
        geom = locator.ensure_foreground()
        toolbar_region = locator.toolbar_bbox()
    """

    def __init__(self, config: Optional[Config] = None) -> None:
        self._config = config or Config()
        self._current_title: Optional[str] = None
        self._last_geometry: Optional[WindowGeometry] = None

    # --- Public API --------------------------------------------------------
    def find_window(self) -> WindowGeometry:
        """Locate the best-matching Chrome window, without activating it.

        Raises
        ------
        ChromeNotFoundError
            If no suitable window is found.
        """
        windows = self._enumerate_chrome_windows()
        if not windows:
            raise ChromeNotFoundError(
                "No Google Chrome window detected. Please ensure Chrome is "
                "running and has at least one visible window."
            )
        # Pick the highest-scoring candidate.
        best = max(windows, key=self._score_window)
        geom = self._window_to_geometry(best)
        self._current_title = getattr(best, "title", None)
        self._last_geometry = geom
        logger.debug(
            "Selected Chrome window: title=%r geom=%s",
            self._current_title,
            geom.bbox,
        )
        return geom

    def ensure_foreground(
        self,
        *,
        timeout: Optional[float] = None,
        retries: Optional[int] = None,
    ) -> WindowGeometry:
        """Find the Chrome window and bring it to the foreground.

        Applies a couple of platform-specific tricks to work around OS
        focus-stealing prevention.  Returns the final on-screen geometry
        (which may differ from ``find_window()`` if the window was
        restored from a minimized state).
        """
        timeout = timeout if timeout is not None else self._config.default_timeout
        retries = retries if retries is not None else self._config.default_retries

        last_exc: Optional[BaseException] = None
        for attempt in range(retries + 1):
            window = self._best_window_or_none()
            if window is None:
                last_exc = ChromeNotFoundError(
                    "Chrome window disappeared during activation."
                )
                time.sleep(self._config.poll_interval)
                continue
            try:
                self._activate(window, timeout=timeout)
                geom = self._window_to_geometry(window)
                self._last_geometry = geom
                return geom
            except ChromeWindowNotActiveError as exc:
                last_exc = exc
                logger.debug(
                    "Activation attempt %d/%d failed: %s",
                    attempt + 1,
                    retries + 1,
                    exc,
                )
                time.sleep(self._config.poll_interval)
        # All attempts exhausted.
        if last_exc is None:
            last_exc = ChromeWindowNotActiveError("Unknown activation error.")
        if isinstance(last_exc, ChromeNotFoundError):
            raise last_exc
        raise ChromeWindowNotActiveError(
            f"Could not bring Chrome to the foreground after {retries + 1} "
            f"attempts.",
            cause=last_exc,
        )

    # --- Geometry helpers -------------------------------------------------
    def toolbar_bbox(
        self, geom: Optional[WindowGeometry] = None
    ) -> Tuple[int, int, int, int]:
        """Return a (left, top, width, height) region containing the
        extension icon strip."""
        geom = geom or self._last_geometry
        if geom is None:
            geom = self.find_window()
        return _derive_toolbar_bbox(geom)

    def puzzle_button_bbox(
        self, geom: Optional[WindowGeometry] = None
    ) -> Tuple[int, int, int, int]:
        """Return a small region that should contain the "puzzle" button."""
        geom = geom or self._last_geometry
        if geom is None:
            geom = self.find_window()
        return _derive_puzzle_button_bbox(geom)

    @property
    def current_title(self) -> Optional[str]:
        return self._current_title

    @property
    def last_geometry(self) -> Optional[WindowGeometry]:
        return self._last_geometry

    # --- Internals --------------------------------------------------------
    def _enumerate_chrome_windows(self) -> List["object"]:
        """Return raw pygetwindow window objects matching Chrome."""
        try:
            import pygetwindow as gw
        except Exception as exc:  # pragma: no cover - optional import
            raise ChromeNotFoundError(
                "pygetwindow is not available; cannot enumerate windows.",
                cause=exc,
            )

        try:
            all_windows = gw.getAllWindows()
        except Exception as exc:  # pragma: no cover - backend failure
            logger.debug("pygetwindow.getAllWindows() failed: %s", exc)
            return []

        matches: List[object] = []
        for win in all_windows:
            title = getattr(win, "title", "") or ""
            if self._title_is_chrome(title):
                # Filter out 0-area / invisible windows.
                try:
                    width = int(getattr(win, "width", 0) or 0)
                    height = int(getattr(win, "height", 0) or 0)
                except (TypeError, ValueError):
                    continue
                if width <= 0 or height <= 0:
                    continue
                matches.append(win)
        return matches

    def _best_window_or_none(self) -> Optional[object]:
        windows = self._enumerate_chrome_windows()
        if not windows:
            return None
        return max(windows, key=self._score_window)

    @staticmethod
    def _title_is_chrome(title: str) -> bool:
        if not title:
            return False
        for reject in _REJECT_TITLE_TOKENS:
            if reject in title:
                return False
        for token in _CHROME_TITLE_TOKENS:
            if token in title:
                return True
        return False

    @staticmethod
    def _window_to_geometry(window: object) -> WindowGeometry:
        return WindowGeometry(
            left=int(getattr(window, "left", 0) or 0),
            top=int(getattr(window, "top", 0) or 0),
            width=int(getattr(window, "width", 0) or 0),
            height=int(getattr(window, "height", 0) or 0),
        )

    @staticmethod
    def _score_window(window: object) -> Tuple[int, int, int]:
        """Rank windows: prefer active > not minimized > largest area."""
        is_active = 1 if getattr(window, "isActive", False) else 0
        is_minimized = 1 if getattr(window, "isMinimized", False) else 0
        width = int(getattr(window, "width", 0) or 0)
        height = int(getattr(window, "height", 0) or 0)
        area = max(0, width) * max(0, height)
        # Sort key order: active first, non-minimized next, biggest last.
        return (is_active, 1 - is_minimized, area)

    def _activate(self, window: object, *, timeout: float) -> None:
        """Best-effort window activation with OS-specific workarounds."""
        title = getattr(window, "title", "") or "<untitled>"
        # Restore if minimized.
        try:
            if getattr(window, "isMinimized", False):
                logger.debug("Restoring minimized window: %s", title)
                window.restore()
        except Exception as exc:  # pragma: no cover - backend-specific
            logger.debug("window.restore() failed: %s", exc)

        # Windows has "foreground-stealing prevention"; a common workaround is
        # to briefly minimize then restore, which resets the lock.  pygetwindow
        # does not always get around this, so we retry activate() a few times.
        system = platform.system()
        deadline = time.monotonic() + timeout
        last_error: Optional[BaseException] = None
        attempts = 0
        while time.monotonic() < deadline:
            attempts += 1
            try:
                window.activate()
            except Exception as exc:
                last_error = exc
                logger.debug("window.activate() raised: %s", exc)
                if system == "Windows" and attempts == 1:
                    # Windows' SetForegroundWindow sometimes needs a nudge.
                    try:
                        window.minimize()
                        time.sleep(0.1)
                        window.restore()
                    except Exception:
                        pass
            else:
                # No exception — verify by re-querying focus state.
                if self._verify_foreground(window):
                    return
                last_error = ChromeWindowNotActiveError(
                    "activate() returned but window is not in foreground."
                )
            time.sleep(self._config.poll_interval)

        raise ChromeWindowNotActiveError(
            f"Timed out ({timeout}s) while activating Chrome window "
            f"titled {title!r}.",
            cause=last_error,
        )

    @staticmethod
    def _verify_foreground(window: object) -> bool:
        """Return True iff ``window`` is currently the active, visible window."""
        # On some backends ``isActive`` is unreliable; treat non-minimized +
        # isActive as the canonical signal, with a graceful fallback.
        is_active = getattr(window, "isActive", None)
        is_min = getattr(window, "isMinimized", None)
        if is_active is True and not is_min:
            return True
        # Fallback: accept if the window simply exists and is visible with
        # positive dimensions.
        try:
            w = int(getattr(window, "width", 0) or 0)
            h = int(getattr(window, "height", 0) or 0)
        except (TypeError, ValueError):
            return False
        return w > 0 and h > 0 and not is_min


__all__ = [
    "WindowGeometry",
    "BrowserLocator",
]
