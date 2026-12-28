"""Fetch BMKG Maritim open-data JSON endpoints (server-side to bypass browser CORS)."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

MARITIM_BASE = "https://dataweb.bmkg.go.id/maritim/fisp"
ENDPOINTS = {
    "ports_catalog": f"{MARITIM_BASE}/multi-api/port_id-en.json",
    "waters_catalog": f"{MARITIM_BASE}/multi-api/wipro_id-en.json",
    "wave_warning": f"{MARITIM_BASE}/multi-api/wave-warning.json",
    "rob_warning": f"{MARITIM_BASE}/api/warning/banjirrob/banjirrob_combine.json",
}

CODE_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class MaritimFetchError(RuntimeError):
    """Raised when BMKG Maritim API retrieval or parsing fails."""


def _get_json(url: str, timeout: int = 15) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "STMKG-Prakicu/2.0 (+https://github.com)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status >= 400:
                raise MaritimFetchError(f"BMKG Maritim API returned HTTP {status}")
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise MaritimFetchError(f"BMKG Maritim HTTP error {exc.code}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise MaritimFetchError(f"Failed to reach BMKG Maritim API: {exc.reason}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise MaritimFetchError(f"Invalid JSON from BMKG Maritim API: {exc}") from exc


def fetch_maritim_catalog(kind: str = "perairan") -> dict[str, list[dict[str, str]]]:
    """Return province-grouped catalog of waters ('perairan') or ports ('pelabuhan')."""
    url = ENDPOINTS["waters_catalog"] if kind == "perairan" else ENDPOINTS["ports_catalog"]
    raw = _get_json(url)
    if not isinstance(raw, dict):
        raise MaritimFetchError("Unexpected catalog structure from BMKG Maritim API")

    grouped: dict[str, list[dict[str, str]]] = {}
    for group_name, entries in raw.items():
        if not isinstance(entries, dict):
            continue
        items: list[dict[str, str]] = []
        for code, names in entries.items():
            if isinstance(names, dict):
                items.append(
                    {
                        "code": str(code),
                        "id": str(names.get("id") or code),
                        "en": str(names.get("en") or code),
                    }
                )
        if items:
            grouped[str(group_name)] = items
    return grouped


def fetch_maritim_forecast(kind: str, code: str) -> dict[str, Any]:
    """Fetch forecast JSON for a specific water area ('perairan') or port ('pelabuhan')."""
    clean_code = code.strip()
    if not clean_code or not CODE_RE.match(clean_code):
        raise MaritimFetchError("Kode wilayah/pelabuhan maritim tidak valid")

    segment = "perairan" if kind == "perairan" else "pelabuhan"
    url = f"{MARITIM_BASE}/multi-api/{segment}/{clean_code}.json"
    data = _get_json(url)
    if not isinstance(data, dict):
        raise MaritimFetchError("Unexpected forecast structure from BMKG Maritim API")
    return data


def fetch_maritim_warning(kind: str = "wave") -> Any:
    """Fetch BMKG maritime wave-warning or banjir-rob warning JSON."""
    url = ENDPOINTS["wave_warning"] if kind == "wave" else ENDPOINTS["rob_warning"]
    return _get_json(url)
