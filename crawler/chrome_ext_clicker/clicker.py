"""Top-level Facade that wires the package modules together.

Usage
-----

Simple (recommended)::

    from chrome_ext_clicker import ChromeExtensionClicker

    with ChromeExtensionClicker() as clicker:
        popup = clicker.open_extension("MetaMask")
        popup.click_in_popup("Unlock")  # OCR target
        popup.type_in_popup("hunter2")

Advanced::

    from chrome_ext_clicker import ChromeExtensionClicker, Config

    cfg = Config(debug=True, profile="Profile 1")
    cfg.humanization.human_factor = 0.7

    with ChromeExtensionClicker(config=cfg) as clicker:
        popup = clicker.open_extension("uBlock Origin")
        popup.screenshot_popup("ublock.png")

The Facade owns:

* the :class:`~chrome_ext_clicker.browser.BrowserLocator`,
* a lazily-loaded :class:`~chrome_ext_clicker.extensions.ExtensionRegistry`,
* the :class:`~chrome_ext_clicker.toolbar.ToolbarClicker`,
* session-level bookkeeping (debug dir, logging, pre-click screenshot).

It also provides helpers to list and search extensions without actually
clicking, which is handy for diagnostics.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from types import TracebackType
from typing import List, Optional, Type

from .browser import BrowserLocator
from .config import Config
from .exceptions import (
    ChromeExtClickerError,
    PopupNotOpenedError,
)
from .extensions import ExtensionInfo, ExtensionRegistry
from .popup import PopupController
from .toolbar import ToolbarClicker

logger = logging.getLogger("chrome_ext_clicker.clicker")


# ---------------------------------------------------------------------------
# Logging setup helper (idempotent)
# ---------------------------------------------------------------------------


_LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s - %(message)s"


def _configure_logging(config: Config) -> None:
    """Attach a single StreamHandler to the package logger.

    Safe to call many times; it won't duplicate handlers.  Honors
    :attr:`Config.debug` for the level.
    """
    root = logging.getLogger(config.logger_name)
    root.setLevel(logging.DEBUG if config.debug else logging.INFO)
    already = any(
        getattr(h, "_ext_clicker_handler", False) for h in root.handlers
    )
    if not already:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        handler._ext_clicker_handler = True  # type: ignore[attr-defined]
        root.addHandler(handler)
        root.propagate = False
    if config.debug:
        config.ensure_debug_dir()


# ---------------------------------------------------------------------------
# Facade
# ---------------------------------------------------------------------------


class ChromeExtensionClicker:
    """High-level entry point combining all sub-modules.

    A single instance represents a single automation session against a
    single Chrome profile.  It is safe to call :meth:`open_extension`
    multiple times on the same instance — the browser window is
    re-activated and the extension registry is cached.
    """

    def __init__(
        self,
        profile: Optional[str] = None,
        *,
        config: Optional[Config] = None,
    ) -> None:
        """
        Parameters
        ----------
        profile:
            Chrome profile name (overrides ``config.profile`` for
            convenience).
        config:
            Full configuration object; one is created if omitted.
        """
        self._config = config or Config()
        if profile is not None:
            self._config.profile = profile
        _configure_logging(self._config)

        self._browser = BrowserLocator(self._config)
        self._registry = ExtensionRegistry(self._config)
        self._toolbar = ToolbarClicker(
            config=self._config, browser=self._browser
        )
        self._closed = False
        self._last_popup: Optional[PopupController] = None

    # ------------------------------------------------------------------ API
    @property
    def config(self) -> Config:
        return self._config

    @property
    def registry(self) -> ExtensionRegistry:
        """Lazy-loaded extension registry (call ``.load()`` to refresh)."""
        return self._registry

    def list_extensions(self) -> List[ExtensionInfo]:
        """Return every extension discovered for the active profile."""
        return self._registry.extensions

    def search(self, query: str, *, limit: int = 10) -> List[ExtensionInfo]:
        """Return up to ``limit`` extensions matching ``query``."""
        return self._registry.search(query, limit=limit)

    def open_extension(
        self,
        name: str,
        *,
        icon_image: Optional[str] = None,
        wait_for_popup: bool = True,
        popup_timeout: Optional[float] = None,
    ) -> PopupController:
        """Activate Chrome, find ``name``, click its icon, return a popup
        controller.

        Parameters
        ----------
        name:
            Extension display name (fuzzy-matched).
        icon_image:
            Optional user-supplied icon screenshot, tried first during
            template matching.
        wait_for_popup:
            When True (default), blocks until the popup appears before
            returning; raises :class:`PopupNotOpenedError` on timeout.
            Set False to get back a controller you can interact with
            later (useful when the extension does not open a popup, e.g.
            a direct action).
        popup_timeout:
            Override for :attr:`Config.default_timeout` when waiting.
        """
        self._ensure_open()
        logger.info("Opening extension %r (profile=%r)", name, self._config.profile)

        info = self._registry.find_by_name(name)
        logger.debug(
            "Resolved %r -> id=%s name=%r version=%s",
            name, info.extension_id, info.name, info.version,
        )

        geom = self._browser.ensure_foreground()

        # Capture a "before" screenshot of the exact same region the
        # PopupController will diff against later.  The click has not
        # happened yet so we don't know source=toolbar vs puzzle_menu;
        # use the wider "toolbar" search region which is a strict
        # superset of the puzzle_menu region, then pass the very same
        # bbox to the controller so both diff operands share a shape.
        pre_shot_region = PopupController.compute_search_region(
            click_point=(geom.left + geom.width // 2, geom.top),
            browser_geom=geom,
            source="toolbar",
        )
        pre_shot = self._grab(pre_shot_region)

        # Click via the two-level fallback.
        target = self._toolbar.click_extension(
            info, icon_image=icon_image, geometry=geom
        )
        logger.info(
            "Click succeeded via %s backend=%s conf=%.2f at %s",
            target.source, target.backend, target.confidence, target.point,
        )

        controller = PopupController(
            click_point=target.point,
            browser_geometry=geom,
            pre_click_screenshot=pre_shot,
            config=self._config,
            source=target.source,
            search_region=pre_shot_region,
        )
        self._last_popup = controller

        if wait_for_popup:
            try:
                controller.wait_for_popup(timeout=popup_timeout)
            except PopupNotOpenedError:
                # Save a debug screenshot on failure to aid diagnosis.
                self._debug_snapshot("popup_missing", pre_shot_region)
                raise
        return controller

    def close(self) -> None:
        """Dismiss any open popup and release state.

        Safe to call multiple times; subsequent calls are no-ops.  This
        method is best-effort: any error raised while dismissing the
        popup is logged at DEBUG level and swallowed so it cannot mask
        the user's original exception inside a ``with`` block.
        """
        if self._closed:
            return
        self._closed = True
        popup = self._last_popup
        self._last_popup = None
        if popup is None:
            return
        try:
            popup.close_popup()
        except Exception as exc:  # noqa: BLE001 - best-effort cleanup
            logger.debug("close_popup suppressed during shutdown: %s", exc)

    # ------------------------------------------------------ Context manager
    def __enter__(self) -> "ChromeExtensionClicker":
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc: Optional[BaseException],
        tb: Optional[TracebackType],
    ) -> None:
        self.close()

    # ---------------------------------------------------------- Internals
    def _ensure_open(self) -> None:
        if self._closed:
            raise ChromeExtClickerError(
                "ChromeExtensionClicker has been closed; create a new instance."
            )

    def _build_pre_shot_region(self, geom) -> tuple:
        """Deprecated: kept as a thin wrapper for backward compatibility.

        Prefer :meth:`PopupController.compute_search_region` directly.
        """
        return PopupController.compute_search_region(
            click_point=(geom.left + geom.width // 2, geom.top),
            browser_geom=geom,
            source="toolbar",
        )

    @staticmethod
    def _grab(region: tuple):
        import pyautogui

        return pyautogui.screenshot(region=region)

    def _debug_snapshot(self, label: str, region: tuple) -> None:
        if not self._config.debug:
            return
        try:
            debug_dir = self._config.ensure_debug_dir()
            stamp = int(time.time() * 1000)
            path: Path = debug_dir / f"{stamp}_{label}.png"
            self._grab(region).save(path)
            logger.debug("Saved facade debug snapshot: %s", path)
        except Exception as exc:  # pragma: no cover
            logger.debug("Facade debug snapshot failed: %s", exc)


__all__ = ["ChromeExtensionClicker"]
