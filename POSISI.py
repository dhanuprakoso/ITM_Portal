"""CLI script to render Prakiraan.png from prakiraan_cuaca.csv (or live BMKG API)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from prakicu.fetcher import DEFAULT_ADM4, ForecastFetchError, fetch_forecast, load_forecast_csv
from prakicu.renderer import render_poster

BASE_DIR = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Render poster Prakiraan Cuaca STMKG (1080x1920).")
    parser.add_argument("--csv", default=str(BASE_DIR / "prakiraan_cuaca.csv"), help="Path input CSV prakiraan cuaca")
    parser.add_argument("--live", action="store_true", help="Ambil data langsung dari API BMKG tanpa membaca CSV")
    parser.add_argument("--adm4", default=DEFAULT_ADM4, help=f"Kode wilayah ADM4 untuk mode --live (default: {DEFAULT_ADM4})")
    parser.add_argument("--output", default=str(BASE_DIR / "Prakiraan.png"), help="Path output gambar PNG")
    parser.add_argument("--template", default=None, help="Path opsional template gambar kustom")
    args = parser.parse_args()

    lokasi = None
    if args.live:
        try:
            slots, lokasi = fetch_forecast(adm4=args.adm4)
        except ForecastFetchError as exc:
            print(f"Gagal mengambil data live BMKG: {exc}", file=sys.stderr)
            return 1
    else:
        try:
            slots = load_forecast_csv(Path(args.csv))
        except (FileNotFoundError, ValueError) as exc:
            print(f"Gagal membaca CSV: {exc}", file=sys.stderr)
            return 1

    output_path = Path(args.output)
    template_path = Path(args.template) if args.template else None
    render_poster(slots, lokasi=lokasi, output_path=output_path, template_path=template_path)
    print(f"Gambar prakiraan selesai dibuat: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
