"""Allow ``python -m chrome_ext_clicker`` to dispatch the CLI."""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
