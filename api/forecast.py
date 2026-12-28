"""Vercel Python Serverless Function: GET /api/forecast -> JSON or CSV forecast."""

from __future__ import annotations

import csv
import io
import json
import sys
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from prakicu.fetcher import (
    CSV_HEADERS,
    DEFAULT_ADM4,
    ForecastFetchError,
    build_instagram_caption,
    fetch_forecast,
)


def _slots_to_csv_bytes(slots: list[dict]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_HEADERS)
    for s in slots:
        writer.writerow(
            [
                s.get("tanggal", ""),
                s.get("jam", ""),
                s.get("cuaca", ""),
                s.get("suhu", ""),
                s.get("kelembapan", ""),
                s.get("angin_kmh", ""),
                s.get("angin_knots", ""),
                s.get("arah_angin_deg", ""),
                s.get("file_ikon", ""),
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        adm4 = (params.get("adm4", [DEFAULT_ADM4])[0] or DEFAULT_ADM4).strip()
        fresh = params.get("fresh", ["0"])[0] == "1"
        out_format = (params.get("format", ["json"])[0] or "json").strip().lower()

        try:
            slots, lokasi = fetch_forecast(adm4=adm4)
        except ForecastFetchError as exc:
            body = json.dumps({"error": str(exc)}).encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if out_format == "csv":
            csv_bytes = _slots_to_csv_bytes(slots)
            date_tag = slots[0].get("tanggal") or "terbaru"
            filename = f"prakiraan_cuaca_{adm4}_{date_tag}.csv"
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Length", str(len(csv_bytes)))
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Cache-Control", "no-store" if fresh else "public, s-maxage=900")
            self.end_headers()
            self.wfile.write(csv_bytes)
            return

        displayed = slots[:8]
        end_slot = slots[8] if len(slots) > 8 else displayed[-1]
        payload = {
            "lokasi": lokasi,
            "period": {
                "from": f"{displayed[0]['tanggal']} {displayed[0]['jam']}",
                "to": f"{end_slot['tanggal']} {end_slot['jam']}",
            },
            "slots": displayed,
            "caption": build_instagram_caption(slots, lokasi=lokasi),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        cache_header = "no-store" if fresh else "public, s-maxage=900, stale-while-revalidate=1800"
        self.send_header("Cache-Control", cache_header)
        self.end_headers()
        self.wfile.write(body)
