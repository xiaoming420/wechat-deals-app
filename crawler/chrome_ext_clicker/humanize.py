"""Humanization / anti-detection primitives.

This module provides the public *interface* used by the rest of the package
to perform "human-like" mouse and keyboard actions.  Concrete
implementations (bezier-curve mouse moves, variable-rhythm typing,
low-level ``SendInput`` backend on Windows) are finished in later tasks.

The skeleton below is fully importable, type-complete and callable — the
implementations degrade gracefully to straight pyautogui calls so that
upstream modules can already depend on this API during early development.

All functions read behavior from a :class:`~chrome_ext_clicker.config.HumanizationConfig`
and accept a ``rng`` for deterministic testing.
"""

from __future__ import annotations

import logging
import random
import time
from typing import Optional, Tuple

from .config import HumanizationConfig

logger = logging.getLogger("chrome_ext_clicker.humanize")

# pyautogui is imported lazily inside functions so that merely importing
# this module does not require a display server (useful in tests / CI).


# ---------------------------------------------------------------------------
# Timing primitives
# ---------------------------------------------------------------------------


def _scaled(value: float, human_factor: float) -> float:
    """Linearly scale a base duration by the human_factor.

    At factor=0 the returned value is 0 (instant).  At factor=1 it is the
    nominal value.  In between it is proportional.
    """
    return max(0.0, value * human_factor)


def random_delay(
    cfg: HumanizationConfig,
    *,
    phase: str = "pre",
    rng: Optional[random.Random] = None,
) -> None:
    """Sleep for a random interval appropriate for the configured factor.

    Parameters
    ----------
    phase:
        ``"pre"`` uses :attr:`HumanizationConfig.pre_action_delay_min/max`,
        ``"post"`` uses the post-action counterparts.
    """
    r = rng or random
    if phase == "pre":
        lo, hi = cfg.pre_action_delay_min, cfg.pre_action_delay_max
    elif phase == "post":
        lo, hi = cfg.post_action_delay_min, cfg.post_action_delay_max
    else:
        raise ValueError(f"unknown phase {phase!r}")
    lo = _scaled(lo, cfg.human_factor)
    hi = _scaled(hi, cfg.human_factor)
    if hi <= 0:
        return
    time.sleep(r.uniform(lo, hi))


# ---------------------------------------------------------------------------
# Mouse
# ---------------------------------------------------------------------------


def jittered_point(
    x: int,
    y: int,
    cfg: HumanizationConfig,
    *,
    rng: Optional[random.Random] = None,
) -> Tuple[int, int]:
    """Return ``(x, y)`` nudged by a uniform jitter within the configured radius."""
    r = rng or random
    radius = max(0, int(cfg.click_position_jitter_px * cfg.human_factor))
    if radius == 0:
        return x, y
    return x + r.randint(-radius, radius), y + r.randint(-radius, radius)


def human_move(
    x: int,
    y: int,
    cfg: HumanizationConfig,
    *,
    rng: Optional[random.Random] = None,
) -> None:
    """Move the cursor to ``(x, y)`` with a human-like trajectory.

    Current skeleton: uses ``pyautogui.moveTo`` with the scaled duration
    and ``pytweening.easeInOutQuad`` as the default tween.  A full bezier /
    control-point implementation lands in the humanize task of the plan.
    """
    import pyautogui  # lazy

    duration = _scaled(cfg.move_duration_base, cfg.human_factor)
    tween = None
    if cfg.use_bezier_move:
        try:
            import pytweening

            tween = pytweening.easeInOutQuad
        except Exception:  # pragma: no cover - optional dep
            tween = None
    pyautogui.moveTo(x, y, duration=duration, tween=tween)


def human_click(
    x: int,
    y: int,
    cfg: HumanizationConfig,
    *,
    button: str = "left",
    rng: Optional[random.Random] = None,
) -> None:
    """High-level humanized click at ``(x, y)``."""
    import pyautogui  # lazy

    tx, ty = jittered_point(x, y, cfg, rng=rng)
    human_move(tx, ty, cfg, rng=rng)
    random_delay(cfg, phase="pre", rng=rng)
    pyautogui.click(tx, ty, button=button)
    random_delay(cfg, phase="post", rng=rng)


# ---------------------------------------------------------------------------
# Keyboard
# ---------------------------------------------------------------------------


def human_type(
    text: str,
    cfg: HumanizationConfig,
    *,
    rng: Optional[random.Random] = None,
) -> None:
    """Type ``text`` with a variable rhythm and optional micro-pauses."""
    import pyautogui  # lazy

    r = rng or random
    mean = _scaled(cfg.typing_interval_mean, cfg.human_factor)
    jitter = _scaled(cfg.typing_interval_jitter, cfg.human_factor)
    for ch in text:
        pyautogui.write(ch, interval=0)
        interval = max(0.0, r.gauss(mean, max(1e-4, jitter / 2)))
        time.sleep(interval)
        if (
            cfg.typing_micropause_probability > 0
            and r.random() < cfg.typing_micropause_probability * cfg.human_factor
        ):
            pause = r.uniform(*cfg.typing_micropause_range)
            time.sleep(_scaled(pause, cfg.human_factor))


# ---------------------------------------------------------------------------
# Warm-up wander
# ---------------------------------------------------------------------------


def warmup_wander(
    bbox: Tuple[int, int, int, int],
    cfg: HumanizationConfig,
    *,
    rng: Optional[random.Random] = None,
) -> None:
    """Move the cursor through a few random points inside ``bbox``.

    Intended to be called once per session before the first real click so
    that the input stream does not start with a suspicious "cursor teleports
    straight to the target icon" pattern.
    """
    if not cfg.enable_warmup_wander or cfg.human_factor <= 0:
        return
    r = rng or random
    left, top, width, height = bbox
    for _ in range(max(1, cfg.warmup_wander_waypoints)):
        wx = r.randint(left + 20, left + max(21, width - 20))
        wy = r.randint(top + 20, top + max(21, height - 20))
        human_move(wx, wy, cfg, rng=rng)
        random_delay(cfg, phase="post", rng=rng)


__all__ = [
    "random_delay",
    "jittered_point",
    "human_move",
    "human_click",
    "human_type",
    "warmup_wander",
]
