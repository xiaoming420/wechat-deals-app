"""OCR wrapper around :mod:`pytesseract`.

The package can operate **without** OCR (by relying on user-supplied icon
images), so this module is entirely optional.  Every public helper falls
back to an empty result and logs a debug message when Tesseract is not
installed, keeping the dependency *soft*.

Design goals
------------

* Never scan the full screen; always operate on a cropped region.
* Return structured ``TextMatch`` objects with word + absolute bbox in
  screen coordinates so callers can click directly at the hit.
* Support fuzzy/substring/normalized name matching (``"uBlock Origin"``
  should match an OCR'd ``"uBlock Origin (Dev)"`` row).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

from .config import Config

logger = logging.getLogger("chrome_ext_clicker.ocr")

Bbox = Tuple[int, int, int, int]  # (left, top, width, height)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TextMatch:
    """A single OCR hit in absolute screen coordinates.

    Attributes
    ----------
    text:
        The recognized text (word or phrase, depending on
        :attr:`group` strategy).
    confidence:
        Tesseract's confidence score on the 0-100 scale.
    bbox:
        Absolute ``(left, top, width, height)`` in screen pixels.
    """

    text: str
    confidence: int
    bbox: Bbox

    @property
    def center(self) -> Tuple[int, int]:
        left, top, width, height = self.bbox
        return (left + width // 2, top + height // 2)


# ---------------------------------------------------------------------------
# Availability detection
# ---------------------------------------------------------------------------

_availability_cache: Optional[bool] = None


def is_available() -> bool:
    """Return True iff ``pytesseract`` *and* a Tesseract binary are usable."""
    global _availability_cache
    if _availability_cache is not None:
        return _availability_cache
    try:
        import pytesseract  # noqa: F401

        # Probing get_tesseract_version raises if the binary is missing.
        version = pytesseract.get_tesseract_version()
        logger.debug("Tesseract version detected: %s", version)
        _availability_cache = True
    except Exception as exc:
        logger.debug("Tesseract is not available: %s", exc)
        _availability_cache = False
    return _availability_cache


def reset_availability_cache() -> None:
    """Clear the memoized availability flag (mostly for tests)."""
    global _availability_cache
    _availability_cache = None


# ---------------------------------------------------------------------------
# Core OCR
# ---------------------------------------------------------------------------


def _normalize(text: str) -> str:
    """Lowercase + strip non-alphanumerics (keeping CJK)."""
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", text.lower())


def _screenshot_region(region: Bbox):
    """Grab a PIL.Image for ``region``.  Raises on failure."""
    import pyautogui

    return pyautogui.screenshot(region=region)


def ocr_region(
    region: Bbox,
    *,
    config: Optional[Config] = None,
    languages: Optional[str] = None,
    min_confidence: Optional[int] = None,
    psm: int = 6,
) -> List[TextMatch]:
    """Run Tesseract on a cropped region of the screen.

    Parameters
    ----------
    region:
        Absolute screen ``(left, top, width, height)`` to scan.
    languages:
        Override :attr:`Config.ocr_languages` (e.g. ``"eng+chi_sim"``).
    min_confidence:
        Drop words below this confidence (0-100).
    psm:
        Tesseract page-segmentation mode.  ``6`` (uniform block of text)
        works well for Chrome's puzzle menu.

    Returns
    -------
    list[TextMatch]
        One entry per detected word, sorted top-to-bottom then
        left-to-right.  Empty list if OCR is unavailable.
    """
    cfg = config or Config()
    if languages is None:
        languages = cfg.ocr_languages
    if min_confidence is None:
        min_confidence = cfg.ocr_min_confidence

    if not is_available():
        logger.debug("ocr_region(): Tesseract unavailable, returning [].")
        return []

    try:
        import pytesseract
        from pytesseract import Output
    except Exception as exc:  # pragma: no cover - should not happen after is_available
        logger.debug("pytesseract import failed post-probe: %s", exc)
        return []

    try:
        img = _screenshot_region(region)
    except Exception as exc:
        logger.warning("Screenshot for OCR region %s failed: %s", region, exc)
        return []

    tess_config = f"--psm {psm}"
    try:
        data = pytesseract.image_to_data(
            img,
            lang=languages,
            config=tess_config,
            output_type=Output.DICT,
        )
    except Exception as exc:
        logger.warning("pytesseract.image_to_data failed: %s", exc)
        return []

    region_left, region_top = region[0], region[1]
    matches: List[TextMatch] = []
    n = len(data.get("text", []))
    for i in range(n):
        raw_text = (data["text"][i] or "").strip()
        if not raw_text:
            continue
        try:
            conf = int(float(data["conf"][i]))
        except (TypeError, ValueError):
            conf = -1
        if conf < 0 or conf < min_confidence:
            continue
        try:
            left = int(data["left"][i]) + region_left
            top = int(data["top"][i]) + region_top
            width = int(data["width"][i])
            height = int(data["height"][i])
        except (TypeError, ValueError, KeyError):
            continue
        matches.append(
            TextMatch(
                text=raw_text,
                confidence=conf,
                bbox=(left, top, width, height),
            )
        )
    # Sort top-to-bottom, left-to-right — matches reading order.
    matches.sort(key=lambda m: (m.bbox[1], m.bbox[0]))
    logger.debug(
        "OCR on %s produced %d matches (min_conf=%d, lang=%s)",
        region,
        len(matches),
        min_confidence,
        languages,
    )
    return matches


# ---------------------------------------------------------------------------
# Line grouping + fuzzy text matching
# ---------------------------------------------------------------------------


def group_into_lines(
    matches: Sequence[TextMatch], *, y_tolerance: int = 8
) -> List[List[TextMatch]]:
    """Group word-level matches into lines by vertical proximity."""
    lines: List[List[TextMatch]] = []
    for m in sorted(matches, key=lambda x: (x.bbox[1], x.bbox[0])):
        placed = False
        for line in lines:
            ref = line[0]
            if abs(m.bbox[1] - ref.bbox[1]) <= y_tolerance:
                line.append(m)
                placed = True
                break
        if not placed:
            lines.append([m])
    for line in lines:
        line.sort(key=lambda x: x.bbox[0])
    return lines


def _line_bbox(line: Sequence[TextMatch]) -> Bbox:
    left = min(m.bbox[0] for m in line)
    top = min(m.bbox[1] for m in line)
    right = max(m.bbox[0] + m.bbox[2] for m in line)
    bottom = max(m.bbox[1] + m.bbox[3] for m in line)
    return (left, top, right - left, bottom - top)


def find_text(
    region: Bbox,
    target: str,
    *,
    config: Optional[Config] = None,
    fuzzy: bool = True,
    languages: Optional[str] = None,
) -> Optional[TextMatch]:
    """Find ``target`` inside ``region`` and return its center as a TextMatch.

    The function first runs OCR, groups words into lines, and compares the
    normalized line text to the normalized target.  With ``fuzzy=True``,
    a substring hit (target contained in the line, or vice versa) is
    accepted.  Returns ``None`` if nothing matches.
    """
    words = ocr_region(region, config=config, languages=languages)
    if not words:
        return None
    target_norm = _normalize(target)
    if not target_norm:
        return None

    best: Optional[TextMatch] = None
    best_score: float = 0.0
    for line in group_into_lines(words):
        line_text = " ".join(m.text for m in line)
        line_norm = _normalize(line_text)
        if not line_norm:
            continue
        score = 0.0
        if target_norm == line_norm:
            score = 1.0
        elif fuzzy and target_norm in line_norm:
            # Longer lines get a mild penalty, so exact lines still win.
            score = 0.9 * (len(target_norm) / len(line_norm))
        elif fuzzy and line_norm in target_norm:
            score = 0.8 * (len(line_norm) / len(target_norm))
        if score > best_score:
            # Build a composite TextMatch covering the whole line.
            best_score = score
            best = TextMatch(
                text=line_text,
                confidence=min(m.confidence for m in line),
                bbox=_line_bbox(line),
            )
    if best is not None:
        logger.debug(
            "find_text(target=%r) -> %r @ %s (score=%.2f)",
            target,
            best.text,
            best.bbox,
            best_score,
        )
    return best


def find_all_texts(
    region: Bbox,
    targets: Iterable[str],
    *,
    config: Optional[Config] = None,
    fuzzy: bool = True,
    languages: Optional[str] = None,
) -> dict:
    """Batch variant of :func:`find_text`.

    Runs OCR once and resolves each of the ``targets`` against the same
    result set — much cheaper than N independent calls.
    """
    words = ocr_region(region, config=config, languages=languages)
    if not words:
        return {t: None for t in targets}
    lines = group_into_lines(words)
    output: dict = {}
    for target in targets:
        target_norm = _normalize(target)
        chosen: Optional[TextMatch] = None
        best_score = 0.0
        for line in lines:
            line_text = " ".join(m.text for m in line)
            line_norm = _normalize(line_text)
            score = 0.0
            if target_norm and target_norm == line_norm:
                score = 1.0
            elif fuzzy and target_norm and target_norm in line_norm:
                score = 0.9 * (len(target_norm) / max(1, len(line_norm)))
            if score > best_score:
                best_score = score
                chosen = TextMatch(
                    text=line_text,
                    confidence=min(m.confidence for m in line),
                    bbox=_line_bbox(line),
                )
        output[target] = chosen
    return output


__all__ = [
    "TextMatch",
    "is_available",
    "reset_availability_cache",
    "ocr_region",
    "group_into_lines",
    "find_text",
    "find_all_texts",
]
