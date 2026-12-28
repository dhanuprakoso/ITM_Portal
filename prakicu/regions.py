"""Fast in-memory Indonesia administrative region lookup (ADM1 -> ADM4)."""

from __future__ import annotations

import csv
import gzip
from functools import lru_cache
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
WILAYAH_GZ_PATH = ASSETS_DIR / "wilayah_adm.csv.gz"


@lru_cache(maxsize=1)
def _load_region_index() -> dict[str, object]:
    provinces: list[dict[str, str]] = []
    children: dict[str, list[dict[str, str]]] = {}
    villages: list[dict[str, str]] = []
    names_by_code: dict[str, str] = {}

    if not WILAYAH_GZ_PATH.exists():
        return {
            "provinces": [{"code": "36", "name": "BANTEN"}],
            "children": {
                "36": [{"code": "36.71", "name": "KOTA TANGERANG"}],
                "36.71": [{"code": "36.71.01", "name": "Tangerang"}],
                "36.71.01": [{"code": "36.71.01.1003", "name": "Tanah Tinggi"}],
            },
            "villages": [{"code": "36.71.01.1003", "name": "Tanah Tinggi", "label": "Tanah Tinggi, Tangerang, KOTA TANGERANG, BANTEN"}],
        }

    with gzip.open(WILAYAH_GZ_PATH, "rt", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        for row in reader:
            if len(row) < 2:
                continue
            code = row[0].strip()
            name = row[1].strip()
            if not code or not name:
                continue
            names_by_code[code] = name
            dots = code.count(".")
            entry = {"code": code, "name": name}
            if dots == 0:
                provinces.append(entry)
            else:
                parent = code.rsplit(".", 1)[0]
                children.setdefault(parent, []).append(entry)
                if dots == 3:
                    parts = code.split(".")
                    kec = names_by_code.get(".".join(parts[:3]), "")
                    kab = names_by_code.get(".".join(parts[:2]), "")
                    prov = names_by_code.get(parts[0], "")
                    villages.append(
                        {
                            "code": code,
                            "name": name,
                            "label": ", ".join(p for p in (name, kec, kab, prov) if p),
                        }
                    )

    return {"provinces": provinces, "children": children, "villages": villages}


def get_provinces() -> list[dict[str, str]]:
    idx = _load_region_index()
    return idx["provinces"]  # type: ignore[return-value]


def get_children(parent_code: str) -> list[dict[str, str]]:
    idx = _load_region_index()
    children: dict[str, list[dict[str, str]]] = idx["children"]  # type: ignore[assignment]
    return children.get((parent_code or "").strip(), [])


def search_villages(query: str, limit: int = 20) -> list[dict[str, str]]:
    q = (query or "").strip().lower()
    if len(q) < 2:
        return []
    idx = _load_region_index()
    villages: list[dict[str, str]] = idx["villages"]  # type: ignore[assignment]
    matches: list[dict[str, str]] = []
    # Prioritize exact/prefix village name matches first
    for v in villages:
        if v["name"].lower().startswith(q):
            matches.append(v)
            if len(matches) >= limit:
                return matches
    for v in villages:
        if q in v["label"].lower() and not v["name"].lower().startswith(q):
            matches.append(v)
            if len(matches) >= limit:
                return matches
    return matches
