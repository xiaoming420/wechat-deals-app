"""Detect and interact with a Chrome extension popup window.

After the toolbar click fires, Chrome opens a frameless child window right
below the clicked icon.  Because the popup renders inside a separate
process and is *not* reachable via the DevTools protocol, we treat it as
an image: detect its bounding box via screen diff, then perform all
follow-up interactions (click, type, find text/image, screenshot) in
absolute screen coordinates.

The public surface is :class:`PopupController`, which receives:

* the :class:`~chrome_ext_clicker.toolbar.ClickTarget` produced by the
  toolbar click (so we know where to look first),
* the active :class:`~chrome_ext_clicker.browser.WindowGeometry` (to
  constrain popup search),
* the shared :class:`~chrome_ext_clicker.config.Config`.

All coordinate-producing helpers return **screen-absolute** points so
callers never have to translate between popup-local and global frames.
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple, Union

from . import humanize, image_match, ocr
from .browser import WindowGeometry
from .config import Config
from .exceptions import PopupInteractionError, PopupNotOpenedError

logger = logging.getLogger("chrome_ext_clicker.popup")

Bbox = Tuple[int, int, int, int]  # (left, top, width, height)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PopupGeometry:
    """Resolved popup bounding box in screen coordinates."""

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
    def bbox(self) -> Bbox:
        return (self.left, self.top, self.width, self.height)

    @property
    def center(self) -> Tuple[int, int]:
        return (self.left + self.width // 2, self.top + self.height // 2)

    def contains(self, x: int, y: int) -> bool:
        return (
            self.left <= x < self.right and self.top <= y < self.bottom
        )

    def local_to_screen(
        self, x: int, y: int
    ) -> Tuple[int, int]:  # pragma: no cover - trivial
        return (self.left + x, self.top + y)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _grab(region: Optional[Bbox] = None):
    """Wrapper around ``pyautogui.screenshot`` that returns a PIL image."""
    import pyautogui

    if region is None:
        return pyautogui.screenshot()
    return pyautogui.screenshot(region=region)


def _diff_bbox(
    before,
    after,
    region: Bbox,
    threshold: int = 18,
) -> Optional[Bbox]:
    """Return the bounding box of pixels that changed between ``before``
    and ``after`` (both expected to be the same region).

    ``region`` is the absolute screen origin of the two images so the
    returned bbox is in absolute coordinates.
    """
    try:
        import numpy as np

        a = np.asarray(before.convert("L"), dtype=np.int16)
        b = np.asarray(after.convert("L"), dtype=np.int16)
        if a.shape != b.shape:
            return None
        mask = np.abs(a - b) >= threshold
        if not mask.any():
            return None
        ys, xs = np.where(mask)
        left = int(xs.min())
        top = int(ys.min())
        right = int(xs.max()) + 1
        bottom = int(ys.max()) + 1
        # Require a minimum area so single-pixel cursor blinks are ignored.
        if (right - left) * (bottom - top) < 80 * 80:
            return None
        return (
            region[0] + left,
            region[1] + top,
            right - left,
            bottom - top,
        )
    except Exception as exc:  # pragma: no cover - numpy absent edge case
        logger.debug("_diff_bbox failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# PopupController
# ---------------------------------------------------------------------------


#: Default minimum plausible popup size — Chrome caps popups at 800×600 by
#: spec and most extensions use 300-480 wide.  We use the lower bound as a
#: sanity check when validating a detected diff region.
_MIN_POPUP_WIDTH = 200
_MIN_POPUP_HEIGHT = 180
#: Hard upper bound from Chrome's implementation.
_MAX_POPUP_WIDTH = 820
_MAX_POPUP_HEIGHT = 640


class PopupController:
    """Detect and interact with the popup opened by a toolbar click.

    Instances are normally produced by
    :meth:`ChromeExtensionClicker.open_extension`.  The first operation
    performed **must** be :meth:`wait_for_popup` or any of the interact
    methods (which call it implicitly); until the popup is resolved, most
    queries will fail with :class:`PopupNotOpenedError`.
    """

    def __init__(
        self,
        *,
        click_point: Tuple[int, int],
        browser_geometry: WindowGeometry,
        pre_click_screenshot,
        config: Optional[Config] = None,
        source: str = "toolbar",
        search_region: Optional[Bbox] = None,
    ) -> None:
        """
        Parameters
        ----------
        click_point:
            Absolute screen ``(x, y)`` of the click that (should) have
            opened the popup.
        browser_geometry:
            The Chrome window bbox that bounds the search area.
        pre_click_screenshot:
            PIL image captured **before** the click, covering exactly
            ``search_region``. Used for diffing.
        source:
            ``"toolbar"`` or ``"puzzle_menu"`` — narrows the search region
            for the puzzle_menu case where popups are anchored near the
            click rather than spanning the full window width.
        search_region:
            Pre-computed ``(left, top, width, height)`` matching the
            ``pre_click_screenshot``.  When ``None`` it is derived from
            :attr:`browser_geometry` / :attr:`click_point`; callers that
            capture the pre-shot themselves **must** pass the same region
            they used, otherwise the diff's shape mismatch will prevent
            detection.
        """
        self._config = config or Config()
        self._click_point = click_point
        self._browser_geom = browser_geometry
        self._pre_shot = pre_click_screenshot
        self._source = source
        self._rng = random.Random()
        self._geom: Optional[PopupGeometry] = None
        self._search_region_cache: Optional[Bbox] = search_region

    # ------------------------------------------------------------------ API
    @property
    def geometry(self) -> PopupGeometry:
        """Return the resolved popup geometry (must call :meth:`wait_for_popup` first)."""
        if self._geom is None:
            raise PopupNotOpenedError(
                "Popup geometry not resolved yet. Call wait_for_popup() first."
            )
        return self._geom

    @property
    def bbox(self) -> Bbox:
        return self.geometry.bbox

    def wait_for_popup(
        self,
        *,
        timeout: Optional[float] = None,
    ) -> PopupGeometry:
        """Block until the popup appears, then return its geometry.

        Detection strategy
        ------------------
        1. Capture an "after" screenshot of a generous search region below
           the click point.
        2. Diff it against ``pre_click_screenshot`` (grayscale, threshold
           ≈ 18/255) and take the bounding box of changed pixels.
        3. Require the box to be a plausible popup size (200-820 × 180-640)
           and rooted reasonably close to the click point.
        4. Retry every :attr:`Config.poll_interval` seconds until
           ``timeout`` elapses.
        """
        timeout = timeout if timeout is not None else self._config.default_timeout
        search_region = self._search_region()
        deadline = time.monotonic() + timeout
        last_reason = "no change detected"

        while time.monotonic() < deadline:
            try:
                after = _grab(search_region)
            except Exception as exc:
                last_reason = f"screenshot failed: {exc}"
                time.sleep(self._config.poll_interval)
                continue

            diff = _diff_bbox(self._pre_shot, after, search_region)
            if diff is not None:
                plausible, reason = self._validate_popup_bbox(diff)
                if plausible:
                    self._geom = PopupGeometry(*diff)
                    logger.info(
                        "Popup detected at %s (source=%s)",
                        self._geom.bbox,
                        self._source,
                    )
                    self._debug_snapshot("popup_detected")
                    return self._geom
                last_reason = reason

            time.sleep(self._config.poll_interval)

        raise PopupNotOpenedError(
            f"Extension popup did not appear within {timeout}s "
            f"(last_reason={last_reason}). Ensure Chrome has focus and the "
            "extension actually defines a popup."
        )

    # --- Interaction helpers ---------------------------------------------
    def click_in_popup(
        self,
        locator: Union[str, Path, Tuple[int, int]],
        *,
        confidence: Optional[float] = None,
        button: str = "left",
    ) -> Tuple[int, int]:
        """Click inside the popup.

        ``locator`` can be:

        * a ``(x, y)`` tuple relative to the popup's top-left, or
        * a path to an image template that will be located inside the
          popup via :func:`chrome_ext_clicker.image_match.locate_template`.

        Returns the absolute screen coordinates of the click.
        """
        geom = self.geometry
        point = self._resolve_locator(locator, confidence=confidence)
        if point is None:
            raise PopupInteractionError(
                f"Could not locate {locator!r} inside the popup region."
            )
        if not geom.contains(*point):
            raise PopupInteractionError(
                f"Resolved click point {point} is outside popup bounds "
                f"{geom.bbox}."
            )
        humanize.human_click(
            point[0],
            point[1],
            self._config.humanization,
            button=button,
            rng=self._rng,
        )
        logger.debug("Clicked inside popup at %s (button=%s)", point, button)
        return point

    def type_in_popup(
        self,
        text: str,
        *,
        click_first: Optional[Union[str, Path, Tuple[int, int]]] = None,
    ) -> None:
        """Type ``text`` into the currently focused popup field.

        When ``click_first`` is provided, that target is clicked first to
        guarantee focus (otherwise the caller is responsible for focus).
        """
        # Accessing .geometry validates popup is open.
        _ = self.geometry
        if click_first is not None:
            self.click_in_popup(click_first)
            time.sleep(max(0.05, self._config.poll_interval))
        humanize.human_type(text, self._config.humanization, rng=self._rng)
        logger.debug("Typed %d chars into popup", len(text))

    def find_text_in_popup(
        self,
        text: str,
        *,
        fuzzy: bool = True,
    ) -> Optional[Tuple[int, int]]:
        """Return absolute screen coordinates of ``text`` within the popup,
        or ``None`` if not found.  Requires OCR to be available."""
        geom = self.geometry
        if not ocr.is_available():
            logger.debug("find_text_in_popup: OCR not available.")
            return None
        match = ocr.find_text(
            geom.bbox, text, config=self._config, fuzzy=fuzzy
        )
        if match is None:
            return None
        return match.center

    def find_image_in_popup(
        self,
        template: Union[str, Path],
        *,
        confidence: Optional[float] = None,
    ) -> Optional[Tuple[int, int]]:
        """Return the center of ``template`` inside the popup, or None."""
        geom = self.geometry
        hit = image_match.locate_template(
            template,
            region=geom.bbox,
            config=self._config,
            confidence=confidence,
        )
        return hit.center if hit is not None else None

    def screenshot_popup(
        self, save_path: Optional[Union[str, Path]] = None
    ):
        """Screenshot only the popup region and optionally save it."""
        geom = self.geometry
        img = _grab(geom.bbox)
        if save_path is not None:
            out = Path(save_path).expanduser()
            out.parent.mkdir(parents=True, exist_ok=True)
            img.save(out)
            logger.debug("Saved popup screenshot: %s", out)
        return img

    def close_popup(self) -> None:
        """Dismiss the popup by pressing ESC."""
        try:
            import pyautogui

            pyautogui.press("esc")
            # Clear cached geometry; caller must re-open if needed.
            self._geom = None
            logger.debug("Popup closed via ESC.")
        except Exception as exc:
            raise PopupInteractionError(
                f"Failed to dispatch ESC to close popup: {exc}", cause=exc
            )

    # --------------------------------------------------------------- Helpers
    @staticmethod
    def compute_search_region(
        click_point: Tuple[int, int],
        browser_geom: WindowGeometry,
        *,
        source: str = "toolbar",
    ) -> Bbox:
        """Return the absolute screen region that may contain the popup.

        Exposed as a static method so the Facade can call it **before**
        the click to capture the pre-shot with identical coordinates,
        guaranteeing the diff's two operands have the same shape.

        ``source`` tweaks horizontal extent:

        * ``"toolbar"`` — assume popup spans the whole window width
          (it can attach anywhere along the toolbar).
        * ``"puzzle_menu"`` — restrict to a narrower strip centered on
          the click_x so the puzzle flyout's closing animation does not
          register as a popup.
        """
        cx, _cy = click_point
        top = browser_geom.top + 30
        # Popup extends at most ~640 px downward; cap at window bottom.
        bottom = min(
            browser_geom.bottom,
            top + _MAX_POPUP_HEIGHT + 80,
        )
        if source == "puzzle_menu":
            # Narrow strip around the click point.
            half = _MAX_POPUP_WIDTH // 2 + 40
            left = max(browser_geom.left, cx - half)
            right = min(browser_geom.right, cx + half)
        else:
            left = browser_geom.left
            right = browser_geom.right
        width = max(1, right - left)
        height = max(1, bottom - top)
        return (left, top, width, height)

    def _search_region(self) -> Bbox:
        """Return the cached search region (fallback: derive on the fly).

        When the Facade pre-computes the region and passes it via the
        constructor, that exact bbox is used so the diff between
        ``pre_click_screenshot`` and the current screenshot operates on
        identically-shaped arrays.
        """
        if self._search_region_cache is not None:
            return self._search_region_cache
        region = self.compute_search_region(
            self._click_point, self._browser_geom, source=self._source
        )
        self._search_region_cache = region
        return region

    def _validate_popup_bbox(self, diff: Bbox) -> Tuple[bool, str]:
        """Decide whether a diff bbox is a plausible popup."""
        _, _, w, h = diff
        if w < _MIN_POPUP_WIDTH or h < _MIN_POPUP_HEIGHT:
            return False, f"diff too small ({w}x{h})"
        if w > _MAX_POPUP_WIDTH + 60 or h > _MAX_POPUP_HEIGHT + 80:
            return False, f"diff too large ({w}x{h}); likely content repaint"
        # Popup is usually near the click point horizontally.
        click_x, _ = self._click_point
        if click_x < diff[0] - 40 or click_x > diff[0] + w + 40:
            return False, "diff not aligned with click x-coordinate"
        return True, "ok"

    def _resolve_locator(
        self,
        locator: Union[str, Path, Tuple[int, int]],
        *,
        confidence: Optional[float],
    ) -> Optional[Tuple[int, int]]:
        geom = self.geometry
        if isinstance(locator, tuple):
            # Relative coordinates — translate to absolute.
            lx, ly = locator
            return (geom.left + int(lx), geom.top + int(ly))
        path = Path(locator).expanduser()
        if path.is_file():
            hit = image_match.locate_template(
                path,
                region=geom.bbox,
                config=self._config,
                confidence=confidence,
            )
            return hit.center if hit is not None else None
        # Treat string locator as OCR text.
        if ocr.is_available():
            match = ocr.find_text(
                geom.bbox, str(locator), config=self._config, fuzzy=True
            )
            if match is not None:
                return match.center
        return None

    def _debug_snapshot(self, label: str) -> None:
        if not self._config.debug or self._geom is None:
            return
        try:
            debug_dir = self._config.ensure_debug_dir()
            stamp = int(time.time() * 1000)
            out = debug_dir / f"{stamp}_{label}.png"
            _grab(self._geom.bbox).save(out)
            logger.debug("Saved popup debug snapshot: %s", out)
        except Exception as exc:  # pragma: no cover - best effort
            logger.debug("Popup debug snapshot failed: %s", exc)


__all__ = [
    "PopupGeometry",
    "PopupController",
]
