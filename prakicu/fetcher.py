"""Fetch, parse, and store BMKG public weather forecast data."""

from __future__ import annotations

import csv
import json
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_ADM4 = "36.71.01.1003"
BMKG_API_URL = "https://api.bmkg.go.id/publik/prakiraan-cuaca?adm4={adm4}"

CSV_HEADERS = [
    "Tanggal",
    "Jam",
    "Cuaca",
    "Suhu (°C)",
    "Kelembapan (%)",
    "Kecepatan Angin (km/j)",
    "Kecepatan Angin (knots)",
    "Arah Angin (°)",
    "File Ikon",
]

MONTH_NAMES_ID = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "Mei",
    6: "Jun",
    7: "Jul",
    8: "Agu",
    9: "Sep",
    10: "Okt",
    11: "Nov",
    12: "Des",
}

COMPASS_DIRECTIONS_ID = ["U", "TL", "T", "TG", "S", "BD", "B", "BL"]


class ForecastFetchError(RuntimeError):
    """Raised when BMKG forecast retrieval or parsing fails."""


def kmh_to_knots(kmh: Any) -> str:
    """Convert wind speed from km/h to knots formatted with 1 decimal place."""
    try:
        knots = float(kmh) * 0.539957
        return f"{knots:.1f}"
    except (TypeError, ValueError):
        return ""


def degrees_to_compass(deg: Any) -> str:
    """Convert meteorological wind origin degrees into 8-point Indonesian compass."""
    try:
        val = float(deg) % 360.0
    except (TypeError, ValueError):
        return ""
    idx = int((val + 22.5) // 45) % 8
    return COMPASS_DIRECTIONS_ID[idx]


def format_date_id(date_str: str) -> str:
    """Format 'YYYY-MM-DD' into short Indonesian date like '27 Des 2026'."""
    try:
        dt = datetime.strptime(date_str.strip(), "%Y-%m-%d")
        return f"{dt.day} {MONTH_NAMES_ID[dt.month]} {dt.year}"
    except (ValueError, KeyError):
        return date_str


def format_short_date_id(date_str: str) -> str:
    """Format 'YYYY-MM-DD' into compact Indonesian date like '27 Des'."""
    try:
        dt = datetime.strptime(date_str.strip(), "%Y-%m-%d")
        return f"{dt.day} {MONTH_NAMES_ID[dt.month]}"
    except (ValueError, KeyError):
        return date_str


def _clean_icon_filename(icon_url: str) -> str:
    if not icon_url:
        return ""
    raw_name = icon_url.rstrip("/").split("/")[-1]
    return urllib.parse.unquote(raw_name).strip()


def fetch_forecast(adm4: str | None = None, timeout: int = 15) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Fetch and normalize forecast slots and location metadata from BMKG API."""
    target_adm4 = (adm4 or os.environ.get("BMKG_ADM4") or DEFAULT_ADM4).strip()
    url = BMKG_API_URL.format(adm4=urllib.parse.quote(target_adm4))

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
                raise ForecastFetchError(f"BMKG API returned HTTP {status}")
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ForecastFetchError(f"BMKG API HTTP error {exc.code}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise ForecastFetchError(f"Failed to reach BMKG API: {exc.reason}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ForecastFetchError(f"Invalid JSON payload from BMKG API: {exc}") from exc

    data_entries = payload.get("data")
    if not isinstance(data_entries, list) or not data_entries:
        raise ForecastFetchError("BMKG API response missing 'data' entries")

    entry = data_entries[0]
    raw_loc = entry.get("lokasi") or payload.get("lokasi") or {}
    lokasi = {
        "adm4": str(raw_loc.get("adm4") or target_adm4),
        "desa": str(raw_loc.get("desa") or "").strip(),
        "kecamatan": str(raw_loc.get("kecamatan") or "").strip(),
        "kotkab": str(raw_loc.get("kotkab") or "").strip(),
        "provinsi": str(raw_loc.get("provinsi") or "").strip(),
    }

    cuaca_groups = entry.get("cuaca")
    if not isinstance(cuaca_groups, list) or not cuaca_groups:
        raise ForecastFetchError("BMKG API response missing 'cuaca' forecast groups")

    slots: list[dict[str, Any]] = []
    for group in cuaca_groups:
        if not isinstance(group, list):
            continue
        for item in group:
            if not isinstance(item, dict):
                continue
            dt_str = str(item.get("local_datetime") or "").strip()
            tanggal = dt_str[:10] if len(dt_str) >= 10 else ""
            jam = dt_str[11:16] if len(dt_str) >= 16 else ""

            angin_kmh = item.get("ws", "")
            arah_deg = item.get("wd_deg", "")
            slots.append(
                {
                    "tanggal": tanggal,
                    "jam": jam,
                    "local_datetime": dt_str,
                    "cuaca": str(item.get("weather_desc") or "").strip(),
                    "suhu": str(item.get("t") if item.get("t") is not None else "").strip(),
                    "kelembapan": str(item.get("hu") if item.get("hu") is not None else "").strip(),
                    "angin_kmh": str(angin_kmh if angin_kmh is not None else "").strip(),
                    "angin_knots": kmh_to_knots(angin_kmh),
                    "arah_angin_deg": str(arah_deg if arah_deg is not None else "").strip(),
                    "arah_angin_cardinal": str(item.get("wd") or degrees_to_compass(arah_deg)).strip(),
                    "file_ikon": _clean_icon_filename(str(item.get("image") or "")),
                    "ikon_url": str(item.get("image") or "").strip(),
                }
            )

    if not slots:
        raise ForecastFetchError("No forecast time slots found in BMKG API response")

    return slots, lokasi


def download_missing_icons(slots: list[dict[str, Any]], icon_dir: Path, timeout: int = 15) -> list[Path]:
    """Download any missing remote SVG/PNG icons into icon_dir for local archival."""
    icon_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[Path] = []
    seen: set[str] = set()
    for slot in slots:
        filename = slot.get("file_ikon", "")
        url = slot.get("ikon_url", "")
        if not filename or not url or filename in seen:
            continue
        seen.add(filename)
        target = icon_dir / filename
        if target.exists():
            continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "STMKG-Prakicu/2.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if getattr(resp, "status", 200) < 400:
                    target.write_bytes(resp.read())
                    downloaded.append(target)
        except (urllib.error.URLError, OSError):
            continue
    return downloaded


def save_forecast_csv(slots: list[dict[str, Any]], csv_path: Path) -> Path:
    """Atomically write forecast slots to CSV using the legacy column schema."""
    if not slots:
        raise ValueError("Cannot write empty forecast slots to CSV")

    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(prefix=".prakiraan_", suffix=".tmp", dir=str(csv_path.parent))
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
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
        os.replace(tmp_name, csv_path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    return csv_path


def load_forecast_csv(csv_path: Path) -> list[dict[str, Any]]:
    """Load normalized forecast slots from prakiraan_cuaca.csv without pandas."""
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Forecast CSV not found: {csv_path}")

    slots: list[dict[str, Any]] = []
    with csv_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            arah_deg = (row.get("Arah Angin (°)") or "").strip()
            slots.append(
                {
                    "tanggal": (row.get("Tanggal") or "").strip(),
                    "jam": (row.get("Jam") or "").strip(),
                    "cuaca": (row.get("Cuaca") or "").strip(),
                    "suhu": (row.get("Suhu (°C)") or "").strip(),
                    "kelembapan": (row.get("Kelembapan (%)") or "").strip(),
                    "angin_kmh": (row.get("Kecepatan Angin (km/j)") or "").strip(),
                    "angin_knots": (row.get("Kecepatan Angin (knots)") or "").strip(),
                    "arah_angin_deg": arah_deg,
                    "arah_angin_cardinal": degrees_to_compass(arah_deg),
                    "file_ikon": _clean_icon_filename(row.get("File Ikon") or ""),
                }
            )

    if not slots:
        raise ValueError(f"Forecast CSV contains no rows: {csv_path}")

    return slots


def build_instagram_caption(slots: list[dict[str, Any]], lokasi: dict[str, str] | None = None) -> str:
    """Create a ready-to-share Indonesian Instagram Story/Post caption."""
    displayed = slots[:8]
    if not displayed:
        return "Prakiraan Cuaca STMKG — Sumber: BMKG"

    start = displayed[0]
    end = slots[8] if len(slots) > 8 else displayed[-1]

    temps = [float(s["suhu"]) for s in displayed if s.get("suhu")]
    hums = [float(s["kelembapan"]) for s in displayed if s.get("kelembapan")]
    winds = [float(s["angin_knots"]) for s in displayed if s.get("angin_knots")]

    loc_parts = []
    if lokasi:
        for key in ("desa", "kecamatan", "kotkab"):
            if lokasi.get(key):
                loc_parts.append(lokasi[key])
    loc_text = ", ".join(loc_parts) if loc_parts else "Area Kampus STMKG (Tanah Tinggi, Kota Tangerang)"

    lines = [
        "Prakiraan Cuaca STMKG",
        f"Periode: {format_date_id(start['tanggal'])} {start['jam']} WIB s.d. {format_date_id(end['tanggal'])} {end['jam']} WIB",
        f"Lokasi: {loc_text}",
    ]
    if temps:
        lines.append(f"Suhu: {min(temps):g}–{max(temps):g} °C")
    if hums:
        lines.append(f"Kelembapan: {min(hums):g}–{max(hums):g} %")
    if winds:
        lines.append(f"Angin: hingga {max(winds):.1f} Kt")

    lines.append("")
    lines.append("Sumber: BMKG | @itm_stmkg")
    lines.append("#PrakiraanCuaca #STMKG #BMKG #ITMSTMKG #CuacaHariIni")
    return "\n".join(lines)
