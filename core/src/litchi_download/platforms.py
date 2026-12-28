"""Platform registry, URL-to-platform mapping, and recorded compliance probes."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

_DATA_DIR = Path(__file__).with_name("data")
_REGISTRY = _DATA_DIR / "platforms.json"
_PROBES = _DATA_DIR / "platform_probes.json"


def _load(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def platform_id_for_url(url: str, extractor_key: str | None = None) -> str:
    host = (urlparse(url).hostname or "").lower()
    for item in _load(_REGISTRY)["platforms"]:
        if any(
            host == domain or host.endswith("." + domain) for domain in item["domains"]
        ):
            return item["id"]
    return "generic"


def platforms_payload() -> dict:
    registry = _load(_REGISTRY)
    probes = _load(_PROBES) if _PROBES.exists() else {}
    results = probes.get("results", {})
    items = []
    for item in registry["platforms"]:
        entry = dict(item)
        entry["probe"] = results.get(
            item["id"], {"outcome": "untested", "reason": "no probe recorded"}
        )
        items.append(entry)
    return {
        "schemaVersion": registry["schemaVersion"],
        "probedAt": probes.get("probedAt"),
        "probeMethod": probes.get("method"),
        "platforms": items,
    }
