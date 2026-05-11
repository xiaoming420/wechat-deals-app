"""Parse Chrome's on-disk extension manifests and look them up by name.

Chrome stores installed extensions at::

    <User Data>/<Profile>/Extensions/<extension_id>/<version>/manifest.json

and, for internationalized extensions, under::

    <extension_id>/<version>/_locales/<locale>/messages.json

An extension's ``manifest.json["name"]`` can be:

* a plain string, e.g. ``"uBlock Origin"``; or
* an i18n placeholder of the form ``"__MSG_extensionName__"`` which must be
  resolved against the ``_locales/<default_locale>/messages.json`` file
  (falling back to ``en`` / any available locale if the default is missing).

Tooltip / short-name / description fields are resolved the same way and
all are indexed so a user can match by any of them.

This module is **read-only**: it never mutates any Chrome state.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .config import Config
from .exceptions import ExtensionNotInstalledError
from .platform_paths import get_extensions_dir

logger = logging.getLogger("chrome_ext_clicker.extensions")

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

#: Pattern for ``__MSG_key__`` placeholders used by manifest i18n.
_I18N_PATTERN = re.compile(r"^__MSG_([A-Za-z0-9_@]+)__$")

#: Fields in manifest.json that may carry an i18n placeholder and which we
#: want to resolve into human-readable strings for name-based matching.
_LOCALIZABLE_FIELDS: Tuple[str, ...] = ("name", "short_name", "description")


@dataclass(frozen=True)
class ExtensionInfo:
    """A single installed extension, fully resolved.

    Attributes
    ----------
    extension_id:
        The 32-char lowercase a–p identifier Chrome uses internally.
    name:
        Human-readable name after i18n resolution.
    short_name:
        Optional shorter label (used when the toolbar is narrow).
    description:
        Manifest description, resolved.
    version:
        Version string selected (the highest available under the extension
        directory).
    manifest_path:
        Absolute path to the selected ``manifest.json``.
    version_dir:
        Absolute path to the selected ``<version>/`` directory.
    icons:
        Mapping ``{size_in_px: absolute_icon_path}`` resolved from the
        manifest's ``icons`` block (paths that do not exist on disk are
        filtered out).
    manifest:
        Raw manifest dict (after JSON parsing, before i18n resolution) —
        kept for advanced callers that need extra fields.
    """

    extension_id: str
    name: str
    short_name: Optional[str]
    description: Optional[str]
    version: str
    manifest_path: Path
    version_dir: Path
    icons: Dict[int, Path] = field(default_factory=dict)
    manifest: Dict[str, Any] = field(default_factory=dict)

    # --- Convenience -------------------------------------------------------
    @property
    def display_name(self) -> str:
        """Return ``short_name`` if set, else ``name``."""
        return self.short_name or self.name

    @property
    def largest_icon(self) -> Optional[Path]:
        """Return the path of the highest-resolution icon, if any."""
        if not self.icons:
            return None
        return self.icons[max(self.icons)]

    def icon_at_least(self, min_px: int) -> Optional[Path]:
        """Return the smallest icon that is >= ``min_px`` pixels, else the
        largest available."""
        candidates = sorted(s for s in self.icons if s >= min_px)
        if candidates:
            return self.icons[candidates[0]]
        return self.largest_icon


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _safe_read_json(path: Path) -> Optional[Dict[str, Any]]:
    """Read and JSON-parse ``path``. Return None and log on failure."""
    try:
        # Chrome manifests are usually UTF-8; some old ones include a BOM.
        with path.open("r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        logger.debug("Failed to read JSON at %s: %s", path, exc)
        return None


def _parse_version_tuple(raw: str) -> Tuple[int, ...]:
    """Return a tuple of ints for robust version comparison.

    Chrome extension version dirs look like ``1.2.3_0`` (the ``_N`` suffix
    is a Chrome-internal reinstall counter).  We split on both ``.`` and
    ``_`` and coerce each chunk to ``int`` when possible, falling back to
    ``0`` for non-numeric chunks.
    """
    chunks: List[int] = []
    for part in re.split(r"[._]", raw):
        try:
            chunks.append(int(part))
        except ValueError:
            chunks.append(0)
    return tuple(chunks) if chunks else (0,)


def _pick_latest_version_dir(ext_dir: Path) -> Optional[Path]:
    """Return the subdirectory with the highest version, or None if empty."""
    try:
        candidates = [p for p in ext_dir.iterdir() if p.is_dir()]
    except (OSError, PermissionError) as exc:
        logger.debug("Cannot list %s: %s", ext_dir, exc)
        return None
    if not candidates:
        return None
    candidates.sort(key=lambda p: _parse_version_tuple(p.name))
    return candidates[-1]


def _load_locale_messages(
    version_dir: Path, locale: str
) -> Optional[Dict[str, Any]]:
    """Load ``_locales/<locale>/messages.json`` if present."""
    msg_path = version_dir / "_locales" / locale / "messages.json"
    if not msg_path.is_file():
        return None
    return _safe_read_json(msg_path)


def _resolve_locales_chain(
    version_dir: Path, default_locale: Optional[str]
) -> List[Dict[str, Any]]:
    """Return a list of message dicts to consult, in priority order.

    Priority: ``default_locale`` → ``en`` → ``en_US`` → any other locale
    available on disk (deterministic alphabetical order).
    """
    chain: List[Dict[str, Any]] = []
    tried: set[str] = set()

    def _try(locale: Optional[str]) -> None:
        if not locale or locale in tried:
            return
        tried.add(locale)
        msgs = _load_locale_messages(version_dir, locale)
        if msgs:
            chain.append(msgs)

    _try(default_locale)
    _try("en")
    _try("en_US")
    locales_root = version_dir / "_locales"
    if locales_root.is_dir():
        for sub in sorted(locales_root.iterdir()):
            if sub.is_dir():
                _try(sub.name)
    return chain


def _resolve_i18n_string(
    value: Any, message_chain: List[Dict[str, Any]]
) -> Any:
    """Resolve ``__MSG_key__`` against the chain; non-strings are returned
    unchanged."""
    if not isinstance(value, str):
        return value
    match = _I18N_PATTERN.match(value)
    if not match:
        return value
    key = match.group(1)
    # Chrome i18n keys are case-insensitive.
    lowered = key.lower()
    for messages in message_chain:
        # Fast path: exact match.
        entry = messages.get(key)
        if entry is None:
            # Case-insensitive fallback.
            for k, v in messages.items():
                if k.lower() == lowered:
                    entry = v
                    break
        if isinstance(entry, dict) and "message" in entry:
            return entry["message"]
    # Unresolved — return the original placeholder so callers can see it.
    return value


def _extract_icons(
    manifest: Dict[str, Any], version_dir: Path
) -> Dict[int, Path]:
    """Resolve the ``icons`` block to absolute on-disk paths.

    Both Manifest V2 and V3 use the same top-level ``icons`` object
    (``{"16": "...", "48": "...", "128": "..."}``).  V3 extensions also
    surface icons via ``action.default_icon``; we merge both.
    """
    raw_icons: Dict[str, Any] = {}
    if isinstance(manifest.get("icons"), dict):
        raw_icons.update(manifest["icons"])
    # Merge action icons (browser_action for MV2, action for MV3).
    for action_key in ("action", "browser_action", "page_action"):
        action = manifest.get(action_key)
        if isinstance(action, dict):
            default_icon = action.get("default_icon")
            if isinstance(default_icon, dict):
                for k, v in default_icon.items():
                    raw_icons.setdefault(str(k), v)
            elif isinstance(default_icon, str):
                # Single icon path — treat as size 0 "unknown".
                raw_icons.setdefault("0", default_icon)

    resolved: Dict[int, Path] = {}
    for size_key, rel_path in raw_icons.items():
        try:
            size = int(size_key)
        except (TypeError, ValueError):
            continue
        if not isinstance(rel_path, str):
            continue
        icon_path = (version_dir / rel_path).resolve()
        # Guard against path-traversal out of the extension dir.
        try:
            icon_path.relative_to(version_dir.resolve())
        except ValueError:
            logger.debug(
                "Ignoring icon %s: escapes %s", icon_path, version_dir
            )
            continue
        if icon_path.is_file():
            resolved[size] = icon_path
    return resolved


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------


def _normalize(text: str) -> str:
    """Lowercase and strip non-alphanumeric characters for robust matching."""
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", text.lower())


def _similarity(a: str, b: str) -> float:
    """Return a ``[0, 1]`` similarity between two pre-normalized strings."""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


# ---------------------------------------------------------------------------
# ExtensionRegistry
# ---------------------------------------------------------------------------


class ExtensionRegistry:
    """Read-only index of every extension installed in a Chrome profile.

    Typical usage::

        reg = ExtensionRegistry(config)
        reg.load()
        info = reg.find_by_name("MetaMask")
        print(info.extension_id, info.largest_icon)

    The registry is built lazily the first time a lookup method is called,
    so constructing it is cheap.
    """

    #: Minimum similarity score accepted by the fuzzy matcher.
    FUZZY_THRESHOLD: float = 0.72

    def __init__(self, config: Optional[Config] = None) -> None:
        self._config = config or Config()
        self._loaded: bool = False
        self._extensions: List[ExtensionInfo] = []
        # Index from normalized label -> list of (score_prior, info).
        # The prior biases exact ``name`` matches over ``description`` hits.
        self._by_label: Dict[str, List[Tuple[float, ExtensionInfo]]] = {}

    # --- Properties -------------------------------------------------------
    @property
    def extensions(self) -> List[ExtensionInfo]:
        """Return all discovered extensions (loads lazily on first access)."""
        if not self._loaded:
            self.load()
        return list(self._extensions)

    @property
    def extensions_dir(self) -> Path:
        """The ``<Profile>/Extensions`` directory this registry scans."""
        return get_extensions_dir(
            self._config.profile,
            user_data_dir=self._config.chrome_user_data_dir,
        )

    # --- Loading ----------------------------------------------------------
    def load(self) -> "ExtensionRegistry":
        """(Re)scan the Extensions directory and rebuild the index."""
        self._extensions = []
        self._by_label = {}

        ext_root = self.extensions_dir
        if not ext_root.is_dir():
            logger.info(
                "Extensions directory does not exist: %s (profile=%r)",
                ext_root,
                self._config.profile,
            )
            self._loaded = True
            return self

        logger.debug("Scanning extensions in %s", ext_root)
        for ext_dir in sorted(ext_root.iterdir()):
            if not ext_dir.is_dir():
                continue
            info = self._load_extension(ext_dir)
            if info is not None:
                self._extensions.append(info)
                self._index_extension(info)
        logger.info(
            "Loaded %d extension(s) from %s", len(self._extensions), ext_root
        )
        self._loaded = True
        return self

    def _load_extension(self, ext_dir: Path) -> Optional[ExtensionInfo]:
        ext_id = ext_dir.name
        # Chrome extension IDs are 32 chars, a-p.  Reject anything else to
        # avoid picking up the ``Temp``/``__MACOSX`` style garbage.
        if not re.fullmatch(r"[a-p]{32}", ext_id):
            logger.debug("Skipping non-extension dir: %s", ext_dir)
            return None

        version_dir = _pick_latest_version_dir(ext_dir)
        if version_dir is None:
            return None

        manifest_path = version_dir / "manifest.json"
        manifest = _safe_read_json(manifest_path)
        if manifest is None:
            logger.debug("No readable manifest in %s", version_dir)
            return None

        default_locale = manifest.get("default_locale")
        message_chain = _resolve_locales_chain(version_dir, default_locale)

        # Resolve localizable fields.
        resolved = {
            field_name: _resolve_i18n_string(
                manifest.get(field_name), message_chain
            )
            for field_name in _LOCALIZABLE_FIELDS
        }
        name_value = resolved.get("name") or ext_id  # name is required by the
        # spec but be defensive: fall back to the ID so the extension is still
        # discoverable.

        icons = _extract_icons(manifest, version_dir)

        try:
            info = ExtensionInfo(
                extension_id=ext_id,
                name=str(name_value),
                short_name=(
                    str(resolved["short_name"])
                    if resolved.get("short_name")
                    else None
                ),
                description=(
                    str(resolved["description"])
                    if resolved.get("description")
                    else None
                ),
                version=str(manifest.get("version", version_dir.name)),
                manifest_path=manifest_path,
                version_dir=version_dir,
                icons=icons,
                manifest=manifest,
            )
        except Exception as exc:  # pragma: no cover - extremely defensive
            logger.debug("Failed to build ExtensionInfo for %s: %s", ext_id, exc)
            return None
        logger.debug(
            "Indexed extension: id=%s name=%r version=%s icons=%s",
            ext_id,
            info.name,
            info.version,
            sorted(icons),
        )
        return info

    def _index_extension(self, info: ExtensionInfo) -> None:
        # Name has the highest prior (1.0), short_name slightly lower (0.95),
        # description much lower (0.4) — description hits should only win
        # when nothing better is available.
        labels: List[Tuple[str, float]] = [(info.name, 1.0)]
        if info.short_name:
            labels.append((info.short_name, 0.95))
        if info.description:
            labels.append((info.description, 0.40))
        for label, prior in labels:
            norm = _normalize(label)
            if not norm:
                continue
            self._by_label.setdefault(norm, []).append((prior, info))

    # --- Lookup -----------------------------------------------------------
    def find_by_id(self, extension_id: str) -> Optional[ExtensionInfo]:
        """Return the extension with the given ID, or None."""
        for info in self.extensions:
            if info.extension_id == extension_id:
                return info
        return None

    def find_by_name(
        self,
        name: str,
        *,
        fuzzy: bool = True,
        threshold: Optional[float] = None,
    ) -> ExtensionInfo:
        """Return the single best match for ``name``.

        The lookup is case-insensitive and punctuation-insensitive.  With
        ``fuzzy=True`` (default) a similarity ratio >= ``threshold`` is
        accepted; otherwise only exact normalized matches succeed.

        Raises
        ------
        ExtensionNotInstalledError
            If no extension meets the threshold.
        """
        ranked = self.rank_by_name(name, fuzzy=fuzzy, threshold=threshold)
        if not ranked:
            available = ", ".join(sorted({e.name for e in self.extensions})) or "<none>"
            raise ExtensionNotInstalledError(
                f"No Chrome extension matching {name!r} was found in "
                f"profile {self._config.profile!r}. "
                f"Available: {available}"
            )
        return ranked[0][1]

    def rank_by_name(
        self,
        name: str,
        *,
        fuzzy: bool = True,
        threshold: Optional[float] = None,
    ) -> List[Tuple[float, ExtensionInfo]]:
        """Return a list of ``(score, info)`` pairs sorted by score desc.

        ``score`` is a ``[0, 1]`` value combining label prior and string
        similarity.  Callers that need alternatives (e.g. the toolbar
        fallback) can inspect the full ranking.
        """
        if threshold is None:
            threshold = self.FUZZY_THRESHOLD

        target_norm = _normalize(name)
        if not target_norm:
            return []

        # 1) Exact normalized hits — always win.
        exact_hits = self._by_label.get(target_norm, [])
        if exact_hits:
            # Deduplicate by extension_id while preserving best prior.
            best: Dict[str, Tuple[float, ExtensionInfo]] = {}
            for prior, info in exact_hits:
                score = min(1.0, prior)  # exact == 1.0 similarity
                cur = best.get(info.extension_id)
                if cur is None or score > cur[0]:
                    best[info.extension_id] = (score, info)
            return sorted(best.values(), key=lambda x: x[0], reverse=True)

        if not fuzzy:
            return []

        # 2) Fuzzy: compare against every indexed label.
        results: Dict[str, Tuple[float, ExtensionInfo]] = {}
        for label_norm, entries in self._by_label.items():
            sim = _similarity(target_norm, label_norm)
            # Small substring boost for long labels (descriptions).
            if sim < 1.0 and target_norm in label_norm:
                sim = max(sim, 0.85)
            if sim < threshold:
                continue
            for prior, info in entries:
                score = sim * prior
                cur = results.get(info.extension_id)
                if cur is None or score > cur[0]:
                    results[info.extension_id] = (score, info)
        return sorted(results.values(), key=lambda x: x[0], reverse=True)

    def search(self, query: str, *, limit: int = 10) -> List[ExtensionInfo]:
        """Convenience wrapper: return up to ``limit`` ranked ExtensionInfo."""
        return [info for _, info in self.rank_by_name(query)[:limit]]

    # --- Dunder -----------------------------------------------------------
    def __iter__(self) -> Iterable[ExtensionInfo]:
        return iter(self.extensions)

    def __len__(self) -> int:
        return len(self.extensions)

    def __repr__(self) -> str:  # pragma: no cover - trivial
        return (
            f"<ExtensionRegistry profile={self._config.profile!r} "
            f"count={len(self._extensions)} loaded={self._loaded}>"
        )


__all__ = ["ExtensionInfo", "ExtensionRegistry"]
