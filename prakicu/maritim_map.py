"""Render regional Indonesian maritime boundary maps from cached BMKG GeoJSON."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
MARITIM_GEO_PATH = ASSETS_DIR / "maritim_geo.json"
INDONESIA_LAND_PATH = ASSETS_DIR / "indonesia_land.json"

WAVE_CATEGORY_RANGES = {
    "tenang": "0.1 – 0.5 m",
    "rendah": "0.5 – 1.25 m",
    "sedang": "1.25 – 2.5 m",
    "tinggi": "2.5 – 4.0 m",
    "sangat tinggi": "4.0 – 6.0 m",
    "ekstrem": "6.0 – 9.0 m",
    "sangat ekstrem": "> 9.0 m",
}


def extract_bilingual_name(val: Any, fallback: str = "") -> str:
    """Safely extract Indonesian display name from BMKG bilingual dict or string."""
    if isinstance(val, dict):
        return str(val.get("id") or val.get("en") or fallback).strip()
    if isinstance(val, str):
        text = val.strip()
        if text.startswith("{") and "'id':" in text:
            # Defensive cleanup if stringified dict was passed
            import ast

            try:
                parsed = ast.literal_eval(text)
                if isinstance(parsed, dict):
                    return str(parsed.get("id") or parsed.get("en") or fallback).strip()
            except (ValueError, SyntaxError):
                pass
        return text or fallback
    return fallback


@lru_cache(maxsize=1)
def load_maritim_geo() -> list[dict[str, Any]]:
    if not MARITIM_GEO_PATH.exists():
        return []
    data = json.loads(MARITIM_GEO_PATH.read_text(encoding="utf-8"))
    return data.get("features", [])


@lru_cache(maxsize=1)
def load_indonesia_land() -> list[dict[str, Any]]:
    if not INDONESIA_LAND_PATH.exists():
        return []
    data = json.loads(INDONESIA_LAND_PATH.read_text(encoding="utf-8"))
    return data.get("features", [])


def find_maritim_feature(code: str, kind: str | None = None) -> dict[str, Any] | None:
    target = (code or "").strip().upper()
    if not target:
        return None
    for feat in load_maritim_geo():
        props = feat.get("properties") or {}
        fcode = str(props.get("code") or "").strip().upper()
        fkind = props.get("kind")
        if fcode == target and (kind is None or fkind == kind):
            return feat
    return None


def _iter_rings(geometry: dict[str, Any]):
    gtype = geometry.get("type")
    coords = geometry.get("coordinates") or []
    if gtype == "Polygon":
        for ring in coords:
            yield ring
    elif gtype == "MultiPolygon":
        for poly in coords:
            for ring in poly:
                yield ring


def _geometry_bbox(geometry: dict[str, Any]) -> tuple[float, float, float, float]:
    gtype = geometry.get("type")
    if gtype == "Point":
        lon, lat = geometry["coordinates"][:2]
        return lon - 0.6, lat - 0.45, lon + 0.6, lat + 0.45

    lons: list[float] = []
    lats: list[float] = []
    for ring in _iter_rings(geometry):
        for pt in ring:
            lons.append(float(pt[0]))
            lats.append(float(pt[1]))
    if not lons:
        return 95.0, -11.0, 141.0, 6.0
    return min(lons), min(lats), max(lons), max(lats)


def _project(lon: float, lat: float, bbox: tuple[float, float, float, float], width: int, height: int) -> tuple[float, float]:
    min_lon, min_lat, max_lon, max_lat = bbox
    x = (lon - min_lon) / max(1e-6, (max_lon - min_lon)) * width
    y = (max_lat - lat) / max(1e-6, (max_lat - min_lat)) * height
    return x, y


def _draw_geom_polygons(
    draw: ImageDraw.ImageDraw,
    geometry: dict[str, Any],
    bbox: tuple[float, float, float, float],
    width: int,
    height: int,
    fill: tuple[int, int, int, int] | None,
    outline: tuple[int, int, int, int] | None,
    line_width: int = 1,
) -> None:
    gtype = geometry.get("type")
    polys = [geometry["coordinates"]] if gtype == "Polygon" else (geometry.get("coordinates") or [] if gtype == "MultiPolygon" else [])
    for poly in polys:
        if not poly:
            continue
        outer = poly[0]
        pts = [_project(float(p[0]), float(p[1]), bbox, width, height) for p in outer]
        if len(pts) >= 3:
            if fill is not None:
                draw.polygon(pts, fill=fill)
            if outline is not None:
                draw.line(pts + [pts[0]], fill=outline, width=line_width)


def render_maritim_region_map(
    code: str,
    kind: str = "perairan",
    width: int = 620,
    height: int = 246,
    font_path: Path | None = None,
) -> Image.Image:
    """Render a dark Liquid-Glass-ready map highlighting the selected maritime zone/port."""
    img = Image.new("RGBA", (width, height), (5, 32, 58, 235))
    draw = ImageDraw.Draw(img)

    target_feat = find_maritim_feature(code, kind=kind) or find_maritim_feature(code)
    if target_feat:
        min_lon, min_lat, max_lon, max_lat = _geometry_bbox(target_feat["geometry"])
        span_lon = max(1.8, (max_lon - min_lon) * 2.6)
        span_lat = max(1.1, (max_lat - min_lat) * 2.4)
        # Match aspect ratio of map box
        target_aspect = width / height
        if span_lon / span_lat < target_aspect:
            span_lon = span_lat * target_aspect
        else:
            span_lat = span_lon / target_aspect
        cx = (min_lon + max_lon) / 2
        cy = (min_lat + max_lat) / 2
        bbox = (cx - span_lon / 2, cy - span_lat / 2, cx + span_lon / 2, cy + span_lat / 2)
    else:
        # Fallback: Western Java / Sunda Strait
        bbox = (103.5, -8.5, 111.5, -4.5)

    # Subtle lat/lon grid lines
    for frac in (0.25, 0.5, 0.75):
        gx = int(width * frac)
        gy = int(height * frac)
        draw.line([(gx, 0), (gx, height)], fill=(120, 195, 240, 24), width=1)
        draw.line([(0, gy), (width, gy)], fill=(120, 195, 240, 24), width=1)

    # 1) Draw surrounding BMKG maritime polygons lightly
    for feat in load_maritim_geo():
        geom = feat.get("geometry") or {}
        if geom.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        fb = _geometry_bbox(geom)
        if fb[2] < bbox[0] or fb[0] > bbox[2] or fb[3] < bbox[1] or fb[1] > bbox[3]:
            continue
        _draw_geom_polygons(
            draw,
            geom,
            bbox,
            width,
            height,
            fill=(16, 82, 130, 55),
            outline=(90, 175, 220, 85),
            line_width=1,
        )

    # 2) Draw Indonesian land polygons over water boundaries
    for land_feat in load_indonesia_land():
        geom = land_feat.get("geometry") or {}
        if geom.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        _draw_geom_polygons(
            draw,
            geom,
            bbox,
            width,
            height,
            fill=(24, 52, 78, 255),
            outline=(118, 178, 214, 155),
            line_width=1,
        )

    # 3) Highlight target feature prominently
    if target_feat:
        geom = target_feat["geometry"]
        if geom.get("type") in ("Polygon", "MultiPolygon"):
            _draw_geom_polygons(
                draw,
                geom,
                bbox,
                width,
                height,
                fill=(14, 185, 233, 125),
                outline=(125, 240, 255, 255),
                line_width=3,
            )
        elif geom.get("type") == "Point":
            px, py = _project(float(geom["coordinates"][0]), float(geom["coordinates"][1]), bbox, width, height)
            draw.ellipse([px - 18, py - 18, px + 18, py + 18], fill=(56, 189, 248, 80), outline=(125, 240, 255, 210), width=2)
            draw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=(250, 204, 21, 255), outline=(255, 255, 255, 255), width=2)

    # 4) Indonesia mini-locator inset at bottom-right
    inset_w, inset_h = 156, 66
    ix, iy = width - inset_w - 10, height - inset_h - 10
    draw.rounded_rectangle([ix, iy, ix + inset_w, iy + inset_h], radius=10, fill=(3, 20, 40, 225), outline=(145, 215, 255, 130), width=1)
    id_bbox = (94.5, -11.5, 141.5, 6.5)
    inset_img = Image.new("RGBA", (inset_w, inset_h), (0, 0, 0, 0))
    idraw = ImageDraw.Draw(inset_img)
    for land_feat in load_indonesia_land():
        geom = land_feat.get("geometry") or {}
        if geom.get("type") in ("Polygon", "MultiPolygon"):
            _draw_geom_polygons(idraw, geom, id_bbox, inset_w, inset_h, fill=(84, 155, 205, 200), outline=None)
    # Draw locator box for active region
    rx1, ry1 = _project(bbox[0], bbox[3], id_bbox, inset_w, inset_h)
    rx2, ry2 = _project(bbox[2], bbox[1], id_bbox, inset_w, inset_h)
    rx1, rx2 = max(2, min(inset_w - 8, rx1)), max(rx1 + 6, min(inset_w - 2, rx2))
    ry1, ry2 = max(2, min(inset_h - 8, ry1)), max(ry1 + 6, min(inset_h - 2, ry2))
    idraw.rectangle([rx1, ry1, rx2, ry2], outline=(250, 204, 21, 255), width=2)
    img.paste(inset_img, (ix, iy), inset_img)

    # Coordinate / code label badge top-left
    label_font = ImageFont.truetype(str(font_path), 14) if font_path and font_path.exists() else ImageFont.load_default()
    badge_txt = f"Zona: {code.upper()}"
    tb = draw.textbbox((0, 0), badge_txt, font=label_font)
    bw = tb[2] - tb[0] + 18
    draw.rounded_rectangle([10, 10, 10 + bw, 34], radius=10, fill=(3, 24, 48, 220), outline=(125, 224, 255, 160), width=1)
    draw.text((19, 22), badge_txt, font=label_font, fill=(225, 248, 255, 255), anchor="lm")

    return img
