"""Image template matching — find a small icon inside a larger screen region.

Two backends are provided, selected automatically:

1. **OpenCV** (preferred): grayscale + multi-scale template matching with a
   configurable confidence threshold.  Handles DPI / zoom differences.
2. **pyautogui.locateOnScreen** (fallback): pixel-exact match, no multi-scale
   support, but works on any install.

Callers use :func:`locate_template` regardless of backend; the function
returns a :class:`MatchResult` (or ``None``) with the absolute center
coordinates ready for a click.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence, Tuple, Union

from .config import Config

logger = logging.getLogger("chrome_ext_clicker.image_match")

Bbox = Tuple[int, int, int, int]
TemplateSource = Union[str, Path]


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MatchResult:
    """A successful template match, in absolute screen coordinates."""

    #: ``(left, top, width, height)``.
    bbox: Bbox
    #: Confidence score on the 0-1 scale for OpenCV; ``1.0`` for pyautogui.
    confidence: float
    #: Scale factor applied to the template (``1.0`` for pyautogui).
    scale: float
    #: Name of the backend that produced the result (``"opencv"`` / ``"pyautogui"``).
    backend: str

    @property
    def center(self) -> Tuple[int, int]:
        left, top, width, height = self.bbox
        return (left + width // 2, top + height // 2)


# ---------------------------------------------------------------------------
# Backend detection
# ---------------------------------------------------------------------------

_opencv_available: Optional[bool] = None


def opencv_available() -> bool:
    """Return True iff opencv-python (and numpy) are importable."""
    global _opencv_available
    if _opencv_available is not None:
        return _opencv_available
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401

        _opencv_available = True
    except Exception as exc:
        logger.debug("OpenCV not available: %s", exc)
        _opencv_available = False
    return _opencv_available


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _coerce_template_path(template: TemplateSource) -> Path:
    path = Path(template).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Template image not found: {path}")
    return path


def _screenshot_region(region: Optional[Bbox]):
    import pyautogui

    if region is None:
        return pyautogui.screenshot()
    return pyautogui.screenshot(region=region)


def _pil_to_cv_gray(img):
    import cv2
    import numpy as np

    arr = np.asarray(img)
    if arr.ndim == 2:
        return arr
    # PIL's screenshot is RGB; OpenCV expects BGR but for grayscale we don't
    # care about channel order.
    return cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)


# ---------------------------------------------------------------------------
# OpenCV backend
# ---------------------------------------------------------------------------

#: Scales tried in order. Covers 75%–150% window zoom / HiDPI mismatches.
_DEFAULT_SCALES: Tuple[float, ...] = (1.0, 0.9, 1.1, 0.8, 1.25, 0.7, 1.5)


def _locate_with_opencv(
    template_path: Path,
    region: Optional[Bbox],
    confidence: float,
    scales: Sequence[float],
) -> Optional[MatchResult]:
    import cv2
    import numpy as np  # noqa: F401  (used implicitly via cv2)

    screenshot = _screenshot_region(region)
    haystack = _pil_to_cv_gray(screenshot)

    needle_bgr = cv2.imread(str(template_path), cv2.IMREAD_COLOR)
    if needle_bgr is None:
        logger.warning("cv2.imread failed for %s", template_path)
        return None
    needle_gray = cv2.cvtColor(needle_bgr, cv2.COLOR_BGR2GRAY)

    best: Optional[MatchResult] = None
    for scale in scales:
        if scale <= 0:
            continue
        sw = max(1, int(needle_gray.shape[1] * scale))
        sh = max(1, int(needle_gray.shape[0] * scale))
        if sw >= haystack.shape[1] or sh >= haystack.shape[0]:
            continue
        resized = cv2.resize(needle_gray, (sw, sh), interpolation=cv2.INTER_AREA)
        try:
            result = cv2.matchTemplate(haystack, resized, cv2.TM_CCOEFF_NORMED)
        except cv2.error as exc:
            logger.debug(
                "matchTemplate failed at scale %.2f: %s", scale, exc
            )
            continue
        _, max_val, _, max_loc = cv2.minMaxLoc(result)
        if max_val < confidence:
            continue
        # Convert local -> absolute screen coordinates.
        region_left = region[0] if region else 0
        region_top = region[1] if region else 0
        match = MatchResult(
            bbox=(
                region_left + int(max_loc[0]),
                region_top + int(max_loc[1]),
                sw,
                sh,
            ),
            confidence=float(max_val),
            scale=float(scale),
            backend="opencv",
        )
        if best is None or match.confidence > best.confidence:
            best = match
    return best


# ---------------------------------------------------------------------------
# pyautogui backend (fallback)
# ---------------------------------------------------------------------------


def _locate_with_pyautogui(
    template_path: Path,
    region: Optional[Bbox],
    confidence: float,
) -> Optional[MatchResult]:
    import pyautogui

    kwargs = {"grayscale": True}
    if region is not None:
        kwargs["region"] = region
    # ``confidence`` requires opencv under the hood in pyautogui; attempt it
    # and gracefully fall back to exact match.
    try:
        box = pyautogui.locateOnScreen(
            str(template_path), confidence=confidence, **kwargs
        )
    except Exception as exc:
        logger.debug("pyautogui locateOnScreen(confidence) failed: %s", exc)
        try:
            box = pyautogui.locateOnScreen(str(template_path), **kwargs)
        except Exception as exc2:
            logger.debug("pyautogui locateOnScreen(exact) failed: %s", exc2)
            return None
    if box is None:
        return None
    return MatchResult(
        bbox=(int(box.left), int(box.top), int(box.width), int(box.height)),
        confidence=1.0,
        scale=1.0,
        backend="pyautogui",
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def locate_template(
    template: TemplateSource,
    *,
    region: Optional[Bbox] = None,
    config: Optional[Config] = None,
    confidence: Optional[float] = None,
    fallback_confidence: Optional[float] = None,
    scales: Optional[Sequence[float]] = None,
) -> Optional[MatchResult]:
    """Find ``template`` on screen, optionally restricted to ``region``.

    Tries the OpenCV backend first (with multi-scale + the ``confidence``
    threshold), then relaxes to ``fallback_confidence``, and finally falls
    back to :func:`pyautogui.locateOnScreen`.
    """
    cfg = config or Config()
    if confidence is None:
        confidence = cfg.image_match_confidence_primary
    if fallback_confidence is None:
        fallback_confidence = cfg.image_match_confidence_fallback
    if scales is None:
        scales = _DEFAULT_SCALES

    try:
        template_path = _coerce_template_path(template)
    except FileNotFoundError as exc:
        # Missing templates are a common user error; log and return None
        # rather than surfacing a non-package exception to callers.
        logger.warning("Template not found: %s", exc)
        return None

    if opencv_available():
        # Pass 1: primary confidence.
        hit = _locate_with_opencv(template_path, region, confidence, scales)
        if hit is not None:
            logger.debug(
                "Template %s located (opencv): conf=%.3f scale=%.2f bbox=%s",
                template_path.name,
                hit.confidence,
                hit.scale,
                hit.bbox,
            )
            return hit
        # Pass 2: relaxed confidence.
        if fallback_confidence < confidence:
            hit = _locate_with_opencv(
                template_path, region, fallback_confidence, scales
            )
            if hit is not None:
                logger.debug(
                    "Template %s located (opencv, fallback): conf=%.3f",
                    template_path.name,
                    hit.confidence,
                )
                return hit

    # Final fallback: pyautogui.
    hit = _locate_with_pyautogui(template_path, region, fallback_confidence)
    if hit is not None:
        logger.debug(
            "Template %s located (pyautogui fallback): bbox=%s",
            template_path.name,
            hit.bbox,
        )
    else:
        logger.debug("Template %s not located.", template_path.name)
    return hit


def locate_any(
    templates: Sequence[TemplateSource],
    *,
    region: Optional[Bbox] = None,
    config: Optional[Config] = None,
) -> Optional[MatchResult]:
    """Return the first successful match from a list of templates."""
    for tpl in templates:
        try:
            hit = locate_template(tpl, region=region, config=config)
        except FileNotFoundError as exc:
            logger.debug("Skipping missing template %s: %s", tpl, exc)
            continue
        if hit is not None:
            return hit
    return None


__all__ = [
    "MatchResult",
    "opencv_available",
    "locate_template",
    "locate_any",
]
