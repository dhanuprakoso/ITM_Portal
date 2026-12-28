"""Vercel Python Serverless Function: GET /api/poster -> 1080x1920 PNG for cuaca, maritim, pm25, cap."""

from __future__ import annotations

import json
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from prakicu.fetcher import DEFAULT_ADM4, ForecastFetchError, fetch_forecast
from prakicu.maritim import MaritimFetchError, fetch_maritim_forecast
from prakicu.renderer import (
    render_cap_poster,
    render_maritim_poster,
    render_pm25_poster,
    render_poster,
)

PM25_PRESETS = {
    "tangerang": {
        "station": "Tangerang • Area STMKG Tanah Tinggi",
        "updated_at": "Preview Integrasi • Pembaruan Per Jam (WIB)",
        "pm25": 28.4,
        "hourly": [
            {"label": "21:00 WIB", "sub": "Konsentrasi PM2.5 per jam", "pm25": 31.2},
            {"label": "22:00 WIB", "sub": "Konsentrasi PM2.5 per jam", "pm25": 29.8},
            {"label": "23:00 WIB", "sub": "Konsentrasi PM2.5 per jam", "pm25": 28.4},
            {"label": "Kemayoran (DKI)", "sub": "Stasiun Pembanding BMKG", "pm25": 36.1},
        ],
    },
    "kemayoran": {
        "station": "DKI Jakarta • Stasiun BMKG Kemayoran",
        "updated_at": "Preview Integrasi • Pembaruan Per Jam (WIB)",
        "pm25": 42.6,
        "hourly": [
            {"label": "21:00 WIB", "sub": "Konsentrasi PM2.5 per jam", "pm25": 45.0},
            {"label": "22:00 WIB", "sub": "Konsentrasi PM2.5 per jam", "pm25": 44.1},
            {"label": "23:00 WIB", "sub": "Konsentrasi PM2.5 per jam", "pm25": 42.6},
            {"label": "Tangerang", "sub": "Stasiun Pembanding BMKG", "pm25": 28.4},
        ],
    },
    "bandung": {
        "station": "Jawa Barat • Stasiun Bandung",
        "updated_at": "Preview Integrasi • Pembaruan Per Jam (WIB)",
        "pm25": 14.2,
        "hourly": [
            {"label": "21:00 WIB", "sub": "Konsentrasi PM2.5 per jam", "pm25": 15.1},
            {"label": "22:00 WIB", "sub": "Konsentrasi PM2.5 per jam", "pm25": 14.8},
            {"label": "23:00 WIB", "sub": "Konsentrasi PM2.5 per jam", "pm25": 14.2},
            {"label": "Tangerang", "sub": "Stasiun Pembanding BMKG", "pm25": 28.4},
        ],
    },
}

CAP_PRESETS = {
    "banten": {
        "province": "Banten • Area STMKG Tanah Tinggi",
        "effective": "Preview Integrasi • Nowcast 0–3 Jam WIB",
        "severity": "Moderate",
        "headline": "Potensi Hujan Sedang–Lebat Disertai Kilat/Petir & Angin Kencang",
        "description": "Terpantau pertumbuhan awan konvektif signifikan di wilayah Tangerang Raya dan sekitarnya.",
        "areas": "Kota Tangerang (Tangerang, Batuceper, Benda, Cipondoh, Karawaci, Neglasari), Kota Tangerang Selatan, Kab. Tangerang bagian timur.",
        "instruction": "Waspadai genangan air, jarak pandang berkurang, dan potensi pohon tumbang saat hembusan angin kencang. Pantau pembaruan nowcast resmi BMKG.",
    },
    "jabar": {
        "province": "Jawa Barat",
        "effective": "Preview Integrasi • Nowcast 0–3 Jam WIB",
        "severity": "Severe",
        "headline": "Peringatan Dini Cuaca Ekstrem Jawa Barat",
        "description": "Berpotensi terjadi hujan sedang hingga lebat disertai kilat/petir dan angin kencang.",
        "areas": "Kab. Bogor, Kota Bogor, Kota Depok, Kab. Bekasi, Kota Bekasi, Kab. Bandung, Kota Bandung.",
        "instruction": "Siaga terhadap potensi banjir lokal, longsor di lereng curam, dan gangguan jarak pandang di jalan raya.",
    },
    "dki": {
        "province": "DKI Jakarta",
        "effective": "Preview Integrasi • Nowcast 0–3 Jam WIB",
        "severity": "Moderate",
        "headline": "Waspada Hujan Lebat & Angin Kencang DKI Jakarta",
        "description": "Awan hujan bergerak dari wilayah barat menuju Jakarta Barat, Pusat, dan Selatan.",
        "areas": "Jakarta Barat, Jakarta Pusat, Jakarta Selatan, Jakarta Timur, Kepulauan Seribu.",
        "instruction": "Waspadai genangan pada titik rawan serta hindari berteduh di bawah pohon besar atau baliho.",
    },
}


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        poster_type = (params.get("type", ["cuaca"])[0] or "cuaca").strip().lower()
        download = params.get("download", ["0"])[0] == "1"
        fresh = params.get("fresh", ["0"])[0] == "1"

        try:
            if poster_type == "maritim":
                kind = (params.get("kind", ["perairan"])[0] or "perairan").strip()
                code = (params.get("code", ["M.01"])[0] or "M.01").strip()
                data = fetch_maritim_forecast(kind=kind, code=code)
                png_bytes = render_maritim_poster(data, kind=kind)
                filename = f"Prakiraan_Maritim_{code}.png"
            elif poster_type == "pm25":
                station_key = (params.get("station", ["tangerang"])[0] or "tangerang").strip().lower()
                data = PM25_PRESETS.get(station_key, PM25_PRESETS["tangerang"])
                png_bytes = render_pm25_poster(data)
                filename = f"Kualitas_Udara_PM25_{station_key}.png"
            elif poster_type == "cap":
                prov_key = (params.get("province", ["banten"])[0] or "banten").strip().lower()
                data = CAP_PRESETS.get(prov_key, CAP_PRESETS["banten"])
                png_bytes = render_cap_poster(data)
                filename = f"Peringatan_Dini_CAP_{prov_key}.png"
            else:
                adm4 = (params.get("adm4", [DEFAULT_ADM4])[0] or DEFAULT_ADM4).strip()
                slots, lokasi = fetch_forecast(adm4=adm4)
                png_bytes = render_poster(slots, lokasi=lokasi)
                date_tag = slots[0].get("tanggal") or "terbaru"
                filename = f"Prakiraan_Cuaca_STMKG_{date_tag}.png"
        except (ForecastFetchError, MaritimFetchError) as exc:
            body = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        except Exception as exc:  # pragma: no cover
            body = json.dumps({"error": f"Render failed: {exc}"}, ensure_ascii=False).encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(png_bytes)))
        disp = "attachment" if download else "inline"
        self.send_header("Content-Disposition", f'{disp}; filename="{filename}"')
        cache_header = "no-store" if fresh else "public, s-maxage=900, stale-while-revalidate=1800"
        self.send_header("Cache-Control", cache_header)
        self.end_headers()
        self.wfile.write(png_bytes)
