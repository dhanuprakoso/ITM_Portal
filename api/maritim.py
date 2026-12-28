"""Vercel Python Serverless Function: GET /api/maritim -> catalog, forecast (JSON/CSV), warning, or map PNG."""

from __future__ import annotations

import csv
import io
import json
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from prakicu.maritim import (
    MaritimFetchError,
    fetch_maritim_catalog,
    fetch_maritim_forecast,
    fetch_maritim_warning,
)
from prakicu.maritim_map import extract_bilingual_name, render_maritim_region_map


def _maritim_to_csv_bytes(data: dict, code: str) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Kode",
            "Wilayah",
            "Waktu",
            "Cuaca",
            "Kategori Gelombang",
            "Tinggi Gelombang (m)",
            "Kecepatan Angin (Kt)",
            "Arah Angin Dari",
            "Kecepatan Arus (Kt)",
            "Arah Arus Ke",
            "Suhu (°C)",
            "Kelembapan (%)",
            "Visibilitas (km)",
        ]
    )
    area_name = extract_bilingual_name(data.get("name"), fallback=code)
    rows = []
    for key in ("forecast_day1", "forecast_day2-4", "forecast_day4"):
        if isinstance(data.get(key), list):
            rows.extend(data[key])
    for r in rows:
        writer.writerow(
            [
                code,
                area_name,
                r.get("time") or r.get("valid_from") or "",
                extract_bilingual_name(r.get("weather") or r.get("weather_desc")),
                extract_bilingual_name(r.get("wave_cat")),
                r.get("wave_height") if r.get("wave_height") is not None else (r.get("wave_desc") or ""),
                r.get("wind_speed") if r.get("wind_speed") is not None else "",
                extract_bilingual_name(r.get("wind_from")),
                r.get("current_speed") if r.get("current_speed") is not None else "",
                extract_bilingual_name(r.get("current_to")),
                r.get("temp_avg") if r.get("temp_avg") is not None else "",
                r.get("rh_avg") if r.get("rh_avg") is not None else "",
                r.get("visibility") if r.get("visibility") is not None else "",
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        action = (params.get("action", ["catalog"])[0] or "catalog").strip()
        kind = (params.get("kind", ["perairan"])[0] or "perairan").strip()
        code = (params.get("code", [""])[0] or "").strip()
        fresh = params.get("fresh", ["0"])[0] == "1"
        out_format = (params.get("format", ["json"])[0] or "json").strip().lower()

        if action == "map":
            target_code = code or ("P.I.01" if kind == "perairan" else "XI001")
            map_img = render_maritim_region_map(
                code=target_code,
                kind=kind,
                width=780,
                height=340,
                font_path=ROOT_DIR / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
            )
            buf = io.BytesIO()
            map_img.convert("RGB").save(buf, format="PNG", optimize=True)
            png_bytes = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(png_bytes)))
            self.send_header("Cache-Control", "public, s-maxage=86400")
            self.end_headers()
            self.wfile.write(png_bytes)
            return

        try:
            if action == "catalog":
                payload = {"kind": kind, "groups": fetch_maritim_catalog(kind=kind)}
            elif action == "forecast":
                if not code:
                    raise MaritimFetchError("Parameter 'code' wajib diisi untuk action=forecast")
                raw = fetch_maritim_forecast(kind=kind, code=code)
                if out_format == "csv":
                    csv_bytes = _maritim_to_csv_bytes(raw, code)
                    filename = f"prakiraan_maritim_{kind}_{code}.csv"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/csv; charset=utf-8")
                    self.send_header("Content-Length", str(len(csv_bytes)))
                    self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                    self.send_header("Cache-Control", "no-store" if fresh else "public, s-maxage=900")
                    self.end_headers()
                    self.wfile.write(csv_bytes)
                    return
                if isinstance(raw, dict):
                    raw = dict(raw)
                    raw["display_name"] = extract_bilingual_name(raw.get("name"), fallback=code)
                payload = {"kind": kind, "data": raw}
            elif action == "warning":
                warn_kind = kind if kind in ("wave", "rob") else "wave"
                payload = {"kind": warn_kind, "data": fetch_maritim_warning(kind=warn_kind)}
            else:
                raise MaritimFetchError(f"Action tidak dikenal: {action}")
        except MaritimFetchError as exc:
            body = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        cache_header = "no-store" if fresh else "public, s-maxage=900, stale-while-revalidate=1800"
        self.send_header("Cache-Control", cache_header)
        self.end_headers()
        self.wfile.write(body)
