"""Runtime configuration for ``chrome_ext_clicker``.

All tunable knobs live here, exposed through two frozen-by-default
``dataclass`` objects:

* :class:`HumanizationConfig` — anti-detection / human-like behavior.
* :class:`Config` — everything else (timeouts, retries, OCR/image thresholds,
  debug output, logging).

Users typically construct a single :class:`Config` and pass it to the main
:class:`~chrome_ext_clicker.clicker.ChromeExtensionClicker` Facade.  Every
internal module reads its settings from the injected ``Config`` rather than
from module-level constants, so behavior is reproducible and testable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Humanization / anti-detection
# ---------------------------------------------------------------------------


@dataclass
class HumanizationConfig:
    """Settings that control how closely actions mimic a real human.

    The single most-used knob is :attr:`human_factor` (0.0 – 1.0):

    * ``0.0`` — behave like a bot: instant moves, zero jitter, fixed delays.
    * ``0.5`` — recommended default: smooth bezier moves, mild jitter,
      per-action random delays in the 80–250 ms range, typing speed
      ~180 cpm with occasional micro-pauses.
    * ``1.0`` — very conservative: long delays, slow curved moves, frequent
      micro-idles.  Useful when operating against aggressive detectors.

    The individual boolean flags below let advanced users override specific
    aspects regardless of ``human_factor`` (e.g. keep fast delays but still
    use bezier curves).
    """

    #: Master slider, 0.0 (bot) – 1.0 (very human).  All other defaults are
    #: *derived* from this value when they are left at their ``None``
    #: sentinel, so flipping this single knob is enough for most users.
    human_factor: float = 0.5

    # --- Mouse movement ----------------------------------------------------
    #: If True, move the cursor along a bezier curve instead of teleporting.
    use_bezier_move: bool = True
    #: Base duration (seconds) of a cursor move; actual duration is scaled
    #: by ``human_factor`` and slightly randomized.
    move_duration_base: float = 0.35
    #: Pixel radius of random offset applied to the final click coordinate
    #: so the cursor does not always land on the exact geometric center.
    click_position_jitter_px: int = 3

    # --- Click / keyboard timing ------------------------------------------
    #: Minimum random delay (seconds) inserted before every click / keypress.
    pre_action_delay_min: float = 0.05
    #: Maximum random delay (seconds) inserted before every click / keypress.
    pre_action_delay_max: float = 0.22
    #: Minimum random delay (seconds) inserted after every click / keypress.
    post_action_delay_min: float = 0.08
    #: Maximum random delay (seconds) inserted after every click / keypress.
    post_action_delay_max: float = 0.35

    # --- Typing rhythm -----------------------------------------------------
    #: Mean interval (seconds) between keystrokes — corresponds to ~180 cpm.
    typing_interval_mean: float = 0.075
    #: Jitter (seconds, symmetric) around ``typing_interval_mean``.
    typing_interval_jitter: float = 0.045
    #: Probability in ``[0, 1]`` that a "thinking" micro-pause is inserted
    #: between two characters while typing.
    typing_micropause_probability: float = 0.04
    #: Duration (seconds) range of a typing micro-pause.
    typing_micropause_range: tuple[float, float] = (0.25, 0.8)

    # --- Warm-up behavior --------------------------------------------------
    #: If True, before the *first* click in a session the cursor performs a
    #: small "warm-up" wander inside the active window to mimic a user
    #: visually scanning the UI.
    enable_warmup_wander: bool = True
    #: Number of intermediate waypoints during warm-up wander.
    warmup_wander_waypoints: int = 3

    # --- Low-level input backend ------------------------------------------
    #: On Windows, prefer the ``SendInput`` API (pynput / ctypes wrapper)
    #: over ``pyautogui``'s default ``mouse_event`` path — harder to detect
    #: as synthetic.  Ignored on other platforms.
    prefer_low_level_input: bool = True


# ---------------------------------------------------------------------------
# Global configuration
# ---------------------------------------------------------------------------


@dataclass
class Config:
    """Top-level configuration object.

    All fields have sensible defaults; construct with keyword overrides::

        cfg = Config(debug=True, default_timeout=8.0)
        cfg.humanization.human_factor = 0.7
    """

    # --- Identity ----------------------------------------------------------
    #: Chrome profile directory name under ``User Data`` (``"Default"``,
    #: ``"Profile 1"``, ...).
    profile: str = "Default"
    #: Optional override for Chrome's ``User Data`` directory.  Falls back
    #: to platform default when ``None``.  Also respects the
    #: ``CHROME_USER_DATA_DIR`` environment variable.
    chrome_user_data_dir: Optional[Path] = None

    # --- Timing / retries --------------------------------------------------
    #: Default timeout (seconds) for any blocking wait (window activation,
    #: popup appearance, etc.).
    default_timeout: float = 5.0
    #: How many times to retry a transient operation before giving up.
    default_retries: int = 2
    #: Polling interval (seconds) for ``wait_for_*`` helpers.
    poll_interval: float = 0.15

    # --- Recognition thresholds -------------------------------------------
    #: Minimum OpenCV template-match confidence accepted on the first pass.
    image_match_confidence_primary: float = 0.85
    #: Relaxed confidence for a fallback pass when the primary pass fails.
    image_match_confidence_fallback: float = 0.72
    #: Minimum OCR word confidence (0-100, pytesseract scale) considered
    #: acceptable when matching extension names.
    ocr_min_confidence: int = 55
    #: Tesseract language pack(s).  Multi-language users can set e.g.
    #: ``"eng+chi_sim"``.
    ocr_languages: str = "eng"

    # --- Debug / logging ---------------------------------------------------
    #: When True, each step writes annotated screenshots to
    #: :attr:`debug_dir` and log level drops to DEBUG.
    debug: bool = False
    #: Directory to store debug screenshots.  Created on demand.
    debug_dir: Path = field(default_factory=lambda: Path(".ext_clicker_debug"))
    #: Logger name used by every module in the package.
    logger_name: str = "chrome_ext_clicker"

    # --- Humanization ------------------------------------------------------
    humanization: HumanizationConfig = field(default_factory=HumanizationConfig)

    # --- Validation / helpers ---------------------------------------------
    def __post_init__(self) -> None:
        if self.default_timeout <= 0:
            raise ValueError("default_timeout must be positive")
        if self.default_retries < 0:
            raise ValueError("default_retries must be >= 0")
        if not (0.0 <= self.humanization.human_factor <= 1.0):
            raise ValueError("humanization.human_factor must be in [0.0, 1.0]")
        if not (0.0 < self.image_match_confidence_fallback
                <= self.image_match_confidence_primary <= 1.0):
            raise ValueError(
                "image_match_confidence_{fallback,primary} must satisfy "
                "0 < fallback <= primary <= 1"
            )
        # Coerce Path-like
        if self.chrome_user_data_dir is not None and not isinstance(
            self.chrome_user_data_dir, Path
        ):
            self.chrome_user_data_dir = Path(self.chrome_user_data_dir)
        if not isinstance(self.debug_dir, Path):
            self.debug_dir = Path(self.debug_dir)

    def ensure_debug_dir(self) -> Path:
        """Create (if needed) and return :attr:`debug_dir`."""
        self.debug_dir.mkdir(parents=True, exist_ok=True)
        return self.debug_dir


__all__ = ["Config", "HumanizationConfig"]
