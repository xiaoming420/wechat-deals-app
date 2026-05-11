"""Command-line interface for ``chrome_ext_clicker``.

Invocation::

    python -m chrome_ext_clicker --name "MetaMask"
    python -m chrome_ext_clicker --list
    python -m chrome_ext_clicker --search "block" --profile "Profile 1"
    python -m chrome_ext_clicker --name "uBlock" --icon icon.png --debug \\
        --screenshot popup.png

Exit codes:

* ``0`` — success
* ``2`` — user-error (bad args / extension not installed)
* ``3`` — click succeeded but popup did not open within timeout
* ``4`` — Chrome not running / could not be activated
* ``5`` — icon could not be located
* ``1`` — any other unexpected error
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional, Sequence

from .clicker import ChromeExtensionClicker
from .config import Config, HumanizationConfig
from .exceptions import (
    ChromeExtClickerError,
    ChromeNotFoundError,
    ChromeWindowNotActiveError,
    ExtensionIconNotFoundError,
    ExtensionNotInstalledError,
    PopupNotOpenedError,
)


EXIT_OK = 0
EXIT_USER_ERROR = 2
EXIT_POPUP_TIMEOUT = 3
EXIT_CHROME_MISSING = 4
EXIT_ICON_NOT_FOUND = 5
EXIT_UNEXPECTED = 1


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chrome_ext_clicker",
        description=(
            "Locate and click Chrome extension icons by name, with anti-"
            "detection humanized input.  Also supports listing / searching "
            "installed extensions."
        ),
    )

    # Action group — mutually exclusive
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "-n", "--name",
        help="Display name of the extension to click (fuzzy-matched).",
    )
    action.add_argument(
        "-l", "--list", action="store_true",
        help="List every installed extension for the active profile and exit.",
    )
    action.add_argument(
        "-s", "--search", metavar="QUERY",
        help="Search installed extensions matching QUERY and exit.",
    )

    # Common options
    parser.add_argument(
        "-p", "--profile", default="Default",
        help="Chrome profile directory name (default: %(default)s).",
    )
    parser.add_argument(
        "--user-data-dir", metavar="PATH", type=Path, default=None,
        help="Override Chrome User Data directory (respects "
             "CHROME_USER_DATA_DIR env var otherwise).",
    )
    parser.add_argument(
        "--icon", metavar="PATH", type=Path, default=None,
        help="Optional icon screenshot to assist toolbar matching "
             "(used alongside the extension's packaged icons).",
    )
    parser.add_argument(
        "--timeout", type=float, default=None,
        help="Override default timeout (seconds) for activation / popup.",
    )
    parser.add_argument(
        "--no-wait-popup", action="store_true",
        help="Click the icon but do not block waiting for a popup.",
    )
    parser.add_argument(
        "--screenshot", metavar="PATH", type=Path, default=None,
        help="After popup opens, save a screenshot of it to PATH.",
    )

    # Humanization knobs
    parser.add_argument(
        "--human-factor", type=float, default=None,
        help="Humanization slider 0.0 (bot) – 1.0 (very human), "
             "default 0.5. Affects timings, jitter, typing rhythm.",
    )
    parser.add_argument(
        "--no-humanize", action="store_true",
        help="Disable all humanization (equivalent to --human-factor 0).",
    )

    # Debug / logging
    parser.add_argument(
        "-v", "--verbose", action="count", default=0,
        help="Increase log verbosity (-v INFO, -vv DEBUG).",
    )
    parser.add_argument(
        "--debug", action="store_true",
        help="Enable debug mode: DEBUG logging + step-by-step screenshots "
             "in .ext_clicker_debug/.",
    )
    return parser


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_config(args: argparse.Namespace) -> Config:
    humanization = HumanizationConfig()
    if args.no_humanize:
        humanization.human_factor = 0.0
    elif args.human_factor is not None:
        humanization.human_factor = max(0.0, min(1.0, args.human_factor))

    cfg = Config(
        profile=args.profile,
        chrome_user_data_dir=args.user_data_dir,
        humanization=humanization,
        debug=args.debug,
    )
    if args.timeout is not None:
        cfg.default_timeout = args.timeout

    # -v / -vv override verbose but --debug wins.
    if not args.debug and args.verbose >= 1:
        # Bump root logger to INFO/DEBUG via the same helper the Facade uses.
        cfg.debug = args.verbose >= 2
    return cfg


def _cmd_list(clicker: ChromeExtensionClicker) -> int:
    extensions = sorted(
        clicker.list_extensions(), key=lambda e: e.name.lower()
    )
    if not extensions:
        print("(no extensions found for profile "
              f"{clicker.config.profile!r} — is Chrome installed?)")
        return EXIT_OK
    name_w = max(len(e.name) for e in extensions)
    for ext in extensions:
        print(
            f"{ext.name.ljust(name_w)}  {ext.extension_id}  "
            f"v{ext.version}"
        )
    return EXIT_OK


def _cmd_search(clicker: ChromeExtensionClicker, query: str) -> int:
    hits = clicker.search(query)
    if not hits:
        print(f"No extension matches {query!r}.")
        return EXIT_OK
    for ext in hits:
        print(f"{ext.name}  [{ext.extension_id}]  v{ext.version}")
    return EXIT_OK


def _cmd_click(
    clicker: ChromeExtensionClicker, args: argparse.Namespace
) -> int:
    popup = clicker.open_extension(
        args.name,
        icon_image=str(args.icon) if args.icon else None,
        wait_for_popup=not args.no_wait_popup,
        popup_timeout=args.timeout,
    )
    if args.no_wait_popup:
        print(f"Clicked extension {args.name!r}; popup wait skipped.")
        return EXIT_OK
    geom = popup.geometry
    print(
        f"Popup opened at {geom.bbox} "
        f"({geom.width}x{geom.height})."
    )
    if args.screenshot is not None:
        popup.screenshot_popup(args.screenshot)
        print(f"Popup screenshot saved to {args.screenshot}.")
    return EXIT_OK


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    config = _build_config(args)
    try:
        with ChromeExtensionClicker(config=config) as clicker:
            if args.list:
                return _cmd_list(clicker)
            if args.search is not None:
                return _cmd_search(clicker, args.search)
            return _cmd_click(clicker, args)
    except ExtensionNotInstalledError as exc:
        logging.getLogger(config.logger_name).error("%s", exc)
        return EXIT_USER_ERROR
    except ExtensionIconNotFoundError as exc:
        logging.getLogger(config.logger_name).error("%s", exc)
        return EXIT_ICON_NOT_FOUND
    except (ChromeNotFoundError, ChromeWindowNotActiveError) as exc:
        logging.getLogger(config.logger_name).error("%s", exc)
        return EXIT_CHROME_MISSING
    except PopupNotOpenedError as exc:
        logging.getLogger(config.logger_name).error("%s", exc)
        return EXIT_POPUP_TIMEOUT
    except ChromeExtClickerError as exc:  # any other package error
        logging.getLogger(config.logger_name).error("%s", exc)
        return EXIT_UNEXPECTED
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return EXIT_UNEXPECTED


if __name__ == "__main__":  # pragma: no cover - direct invocation
    sys.exit(main())


__all__ = ["main", "build_parser"]
