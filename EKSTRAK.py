#====================================================================================================================#
#                                               Script Created By Penelitian ITMK 2022 K                             #
#====================================================================================================================#

"""CLI script to fetch latest BMKG forecast data and save prakiraan_cuaca.csv."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from prakicu.fetcher import (
    DEFAULT_ADM4,
    ForecastFetchError,
    download_missing_icons,
    fetch_forecast,
    save_forecast_csv,
)

BASE_DIR = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Ambil data prakiraan cuaca BMKG ke CSV.")
    parser.add_argument("--adm4", default=DEFAULT_ADM4, help=f"Kode wilayah ADM4 BMKG (default: {DEFAULT_ADM4})")
    parser.add_argument("--output", default=str(BASE_DIR / "prakiraan_cuaca.csv"), help="Path output CSV")
    parser.add_argument("--download-icons", action="store_true", help="Unduh ikon SVG yang belum ada ke ikon_cuaca/")
    args = parser.parse_args()

    try:
        slots, lokasi = fetch_forecast(adm4=args.adm4)
    except ForecastFetchError as exc:
        print(f"Gagal mengambil data BMKG: {exc}", file=sys.stderr)
        return 1

    if args.download_icons:
        downloaded = download_missing_icons(slots, BASE_DIR / "ikon_cuaca")
        for path in downloaded:
            print(f"Ikon diunduh: {path}")

    csv_path = save_forecast_csv(slots, Path(args.output))
    wilayah = ", ".join(p for p in (lokasi.get("desa"), lokasi.get("kecamatan"), lokasi.get("kotkab")) if p)
    print(f"Berhasil menyimpan {len(slots)} slot ({wilayah or args.adm4}) ke: {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
