"""Locate and click an extension icon in Chrome's toolbar.

The module implements the two-level fallback promised by the plan:

1. **Pinned toolbar path** — if the target extension is pinned to the
   visible toolbar strip, its icon is found directly using either a
   user-supplied icon image (template match) or the extension's own
   packaged icon (read via :class:`ExtensionInfo.icons`).

2. **Puzzle menu path** — if the icon is not on the toolbar (the M99+
   default), the "puzzle" (aka "Extensions") button in the address-bar
   area is clicked to expand the Extensions flyout, and the target entry
   is located inside the flyout by OCR'ing its name.  Template matching
   is still used as a fallback when OCR is unavailable.

Every click is performed through :mod:`humanize` so cursor movement,
delays, and position jitter follow the configured ``HumanizationConfig``.

Debug screenshots (annotated bboxes, puzzle menu captures, pre/post-click
frames) are saved under ``Config.debug_dir`` when ``Config.debug`` is on.
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from . import humanize, image_match, ocr
from .browser import BrowserLocator, WindowGeometry
from .config import Config
from .exceptions import ExtensionIconNotFoundError
from .extensions import ExtensionInfo

logger = logging.getLogger("chrome_ext_clicker.toolbar")

Bbox = Tuple[int, int, int, int]


# ---------------------------------------------------------------------------
# Result / data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClickTarget:
    """Where and how the target extension ended up being clicked.

    Returned by :meth:`ToolbarClicker.click_extension` so the caller
    (popup controller) knows:

    * the exact click coordinates — useful to predict popup position,
    * which path was taken (``"toolbar"`` vs ``"puzzle_menu"``), which
      influences the expected popup anchor,
    * a confidence score for telemetry.
    """

    #: Screen-absolute ``(x, y)`` of the click.
    point: Tuple[int, int]
    #: ``"toolbar"`` or ``"puzzle_menu"``.
    source: str
    #: Detection confidence in ``[0, 1]``.
    confidence: float
    #: Name of the backend that produced the match (``"opencv"``,
    #: ``"pyautogui"``, ``"ocr"``).
    backend: str


# ---------------------------------------------------------------------------
# Visual hints for the puzzle button
# ---------------------------------------------------------------------------

#: Shipped with the package later on; for now we look up whatever icon
#: template the user has configured (via Config) and otherwise rely on OCR
#: of the button's "Extensions" tooltip text inside the narrow right strip.
#: The lack of a built-in template is a conscious choice — Chrome redraws
#: the icon on theme/DPI changes and a bundled PNG would quickly rot.


# ---------------------------------------------------------------------------
# ToolbarClicker
# ---------------------------------------------------------------------------


class ToolbarClicker:
    """Orchestrates the "find → move → click" flow for extension icons."""

    def __init__(
        self,
        *,
        config: Optional[Config] = None,
        browser: Optional[BrowserLocator] = None,
    ) -> None:
        self._config = config or Config()
        self._browser = browser or BrowserLocator(self._config)
        self._rng = random.Random()
        self._warmed_up = False

    # ------------------------------------------------------------------ API
    def click_extension(
        self,
        info: ExtensionInfo,
        *,
        icon_image: Optional[str] = None,
        geometry: Optional[WindowGeometry] = None,
    ) -> ClickTarget:
        """Locate the icon for ``info`` and click it.

        Parameters
        ----------
        info:
            The extension whose icon should be clicked, produced by
            :class:`~chrome_ext_clicker.extensions.ExtensionRegistry`.
        icon_image:
            Optional path to a user-supplied icon screenshot.  When
            provided, it is tried *before* the extension's packaged icon;
            useful when the packaged asset does not quite match Chrome's
            rendered version (DPI, themed border, etc.).
        geometry:
            Pre-resolved window geometry; if ``None`` we call
            :meth:`BrowserLocator.ensure_foreground` ourselves.

        Returns
        -------
        ClickTarget
            Description of where and how the click happened.

        Raises
        ------
        ChromeNotFoundError, ChromeWindowNotActiveError
            Propagated from :class:`BrowserLocator`.
        ExtensionIconNotFoundError
            When neither the toolbar nor the puzzle menu produced a hit.
        """
        geom = geometry or self._browser.ensure_foreground()
        self._maybe_warmup(geom)

        templates = self._gather_templates(info, icon_image)

        # ---- Strategy 1: direct toolbar match ---------------------------
        toolbar_region = self._browser.toolbar_bbox(geom)
        self._debug_snapshot("toolbar_region", toolbar_region, info)

        if templates:
            hit = image_match.locate_any(
                templates, region=toolbar_region, config=self._config
            )
            if hit is not None:
                logger.info(
                    "Pinned toolbar hit for %r via %s (conf=%.2f)",
                    info.name,
                    hit.backend,
                    hit.confidence,
                )
                target = self._click_at(hit.center)
                return ClickTarget(
                    point=target,
                    source="toolbar",
                    confidence=hit.confidence,
                    backend=hit.backend,
                )

        # ---- Strategy 2: puzzle menu ------------------------------------
        logger.debug(
            "Extension %r not pinned to the toolbar; opening puzzle menu.",
            info.name,
        )
        self._open_puzzle_menu(geom)

        menu_region = self._estimate_puzzle_menu_region(geom)
        self._debug_snapshot("puzzle_menu_region", menu_region, info)

        # 2a. OCR by name first.
        point, confidence, backend = self._find_in_menu_via_ocr(menu_region, info)
        if point is None and templates:
            # 2b. Template match against the menu flyout.
            hit = image_match.locate_any(
                templates, region=menu_region, config=self._config
            )
            if hit is not None:
                point = hit.center
                confidence = hit.confidence
                backend = hit.backend
        if point is None:
            self._close_puzzle_menu()
            raise ExtensionIconNotFoundError(
                f"Could not find extension {info.name!r} in the toolbar or "
                "puzzle menu. Try pinning it to the toolbar, or install "
                "Tesseract OCR / supply an icon_image for template matching."
            )

        clicked = self._click_at(point)
        return ClickTarget(
            point=clicked,
            source="puzzle_menu",
            confidence=confidence,
            backend=backend,
        )

    # --------------------------------------------------------------- Helpers
    def _maybe_warmup(self, geom: WindowGeometry) -> None:
        if self._warmed_up:
            return
        try:
            humanize.warmup_wander(
                geom.bbox, self._config.humanization, rng=self._rng
            )
        except Exception as exc:  # pragma: no cover - pyautogui edge cases
            logger.debug("warmup_wander failed: %s", exc)
        self._warmed_up = True

    def _gather_templates(
        self,
        info: ExtensionInfo,
        icon_image: Optional[str],
    ) -> List[Path]:
        """Collect template paths in priority order."""
        templates: List[Path] = []
        if icon_image:
            p = Path(icon_image).expanduser()
            if p.is_file():
                templates.append(p)
            else:
                logger.warning(
                    "Provided icon_image %s does not exist; ignoring.", p
                )
        # Prefer 32px / 24px icons (toolbar scale) then fall back to others.
        for size in (32, 24, 20, 48, 16, 64, 128):
            path = info.icons.get(size)
            if path is not None and path not in templates:
                templates.append(path)
        if not templates:
            largest = info.largest_icon
            if largest is not None:
                templates.append(largest)
        logger.debug(
            "Template priority for %r: %s",
            info.name,
            [t.name for t in templates],
        )
        return templates

    def _click_at(self, point: Tuple[int, int]) -> Tuple[int, int]:
        x, y = point
        humanize.human_click(
            x, y, self._config.humanization, rng=self._rng
        )
        return (x, y)

    # ------------------------------------------------------- Puzzle menu flow
    def _open_puzzle_menu(self, geom: WindowGeometry) -> None:
        """Click the puzzle button to expand the Extensions flyout."""
        hint_region = self._browser.puzzle_button_bbox(geom)
        self._debug_snapshot("puzzle_button_region", hint_region, None)

        center = self._locate_puzzle_button(hint_region)
        logger.debug("Clicking puzzle button at %s", center)
        humanize.human_click(
            center[0], center[1], self._config.humanization, rng=self._rng
        )
        # Chrome animates the flyout briefly; wait for it to settle.
        time.sleep(max(0.15, self._config.poll_interval * 2))

    def _locate_puzzle_button(self, hint_region: Bbox) -> Tuple[int, int]:
        """Best-effort location of the puzzle button center.

        Priority:
        1. If the user supplied ``Config.puzzle_button_template`` (future
           extension), use template match.
        2. Otherwise fall back to OCR — Chrome's puzzle button has the
           aria-label "Extensions"; scanning the hint strip for that word
           usually works at 100% DPI.
        3. As a last resort, click the geometric center of ``hint_region``.
        """
        # 2) OCR for "Extensions" label / tooltip.
        if ocr.is_available():
            for target in ("Extensions", "扩展程序", "扩展", "擴充功能"):
                match = ocr.find_text(
                    hint_region, target, config=self._config, fuzzy=True
                )
                if match is not None:
                    return match.center
        # 3) Geometric fallback: pick a point toward the right end of the
        # hint strip (the puzzle button lives near the right edge).
        left, top, width, height = hint_region
        fx = left + int(width * 0.55)
        fy = top + height // 2
        logger.debug(
            "Falling back to geometric puzzle-button center: (%d, %d)",
            fx,
            fy,
        )
        return (fx, fy)

    def _close_puzzle_menu(self) -> None:
        """Press ESC to dismiss the puzzle flyout if still open."""
        try:
            import pyautogui

            pyautogui.press("esc")
        except Exception as exc:  # pragma: no cover
            logger.debug("Failed to press ESC to close puzzle menu: %s", exc)

    def _estimate_puzzle_menu_region(self, geom: WindowGeometry) -> Bbox:
        """Return a screen region that should fully contain the flyout.

        Chrome's Extensions flyout appears directly below the puzzle
        button; its exact size depends on the number of installed
        extensions but never exceeds ~360×480 px.  We scan the top-right
        of the Chrome window with a generous margin.
        """
        width = 380
        height = min(520, max(220, geom.height - 80))
        left = max(geom.left, geom.right - width - 20)
        top = geom.top + 70  # below the address bar row
        width = geom.right - left
        return (left, top, width, height)

    def _find_in_menu_via_ocr(
        self, menu_region: Bbox, info: ExtensionInfo
    ) -> Tuple[Optional[Tuple[int, int]], float, str]:
        """OCR the flyout and return (click_point, confidence, backend)."""
        if not ocr.is_available():
            return None, 0.0, ""

        # Try progressively more permissive matches: name, short_name, ID.
        candidates = [info.name]
        if info.short_name and info.short_name != info.name:
            candidates.append(info.short_name)
        # Also split words for very long names so partials match.
        first_word = info.name.split(" ", 1)[0] if info.name else ""
        if first_word and first_word not in candidates:
            candidates.append(first_word)

        for candidate in candidates:
            match = ocr.find_text(
                menu_region, candidate, config=self._config, fuzzy=True
            )
            if match is not None:
                # Confidence heuristic: normalize Tesseract's 0-100 score.
                conf = max(0.0, min(1.0, match.confidence / 100.0))
                logger.info(
                    "OCR located %r in puzzle menu as %r (conf=%d)",
                    info.name,
                    match.text,
                    match.confidence,
                )
                return match.center, conf, "ocr"
        logger.debug(
            "OCR could not locate any of %s in puzzle menu.", candidates
        )
        return None, 0.0, ""

    # --------------------------------------------------------------- Debug
    def _debug_snapshot(
        self,
        label: str,
        region: Bbox,
        info: Optional[ExtensionInfo],
    ) -> None:
        """Save an annotated screenshot of ``region`` when debug is on."""
        if not self._config.debug:
            return
        try:
            import pyautogui

            debug_dir = self._config.ensure_debug_dir()
            suffix = info.extension_id if info is not None else "generic"
            stamp = int(time.time() * 1000)
            out_path = debug_dir / f"{stamp}_{label}_{suffix}.png"
            pyautogui.screenshot(region=region).save(out_path)
            logger.debug("Saved debug snapshot: %s", out_path)
        except Exception as exc:  # pragma: no cover - best effort
            logger.debug("Debug snapshot failed: %s", exc)


__all__ = [
    "ClickTarget",
    "ToolbarClicker",
]
