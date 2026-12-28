# ITM STMKG — Portal Data Meteorologi BMKG & Story Generator

Portal web dan generator poster Instagram Story (`1080×1920`, tema *Liquid Glass*) berbasis data resmi API publik **BMKG**, siap dijalankan secara lokal maupun di-deploy ke **GitHub + Vercel**.

## Fitur Utama
- **Cuaca Umum (Default: STMKG Tanah Tinggi `36.71.01.1003`)**: Pilihan wilayah berjenjang Provinsi → Kab/Kota → Kecamatan → Kelurahan/Desa di seluruh Indonesia, tabel prakiraan 24 jam, opsi **Generate IG Story**, dan unduh **CSV**.
- **Cuaca Maritim**: Prakiraan Perairan & Pelabuhan, Peringatan Gelombang Tinggi, Peringatan Banjir Rob, peta batas wilayah perairan/pelabuhan Indonesia, opsi **Generate IG Story**, dan unduh **CSV**.
- **Kualitas Udara (PM2.5) & Peringatan Dini (CAP)**: Antarmuka view data, ekspor CSV, dan template poster Story bertema khusus (siap disambungkan ke feed live `infoBMKG/data-pm25` & `infoBMKG/data-cap`).

## Struktur Proyek
- `public/index.html`, `public/itm-logo.png` — Frontend web portal (top navbar 4 menu).
- `api/forecast.py`, `api/maritim.py`, `api/poster.py`, `api/regions.py` — Vercel Python Serverless Functions.
- `prakicu/` — Modul inti (`fetcher.py`, `maritim.py`, `maritim_map.py`, `regions.py`, `renderer.py`).
- `assets/` — Base template poster (`template_*.png`), font (`DejaVuSans`), ikon transparan, peta daratan/perairan GeoJSON, dan indeks wilayah `wilayah_adm.csv.gz`.
- `dev_server.py`, `EKSTRAK.py`, `POSISI.py`, `PRAKICU.bat` — Utilitas server & CLI lokal.

## Menjalankan Secara Lokal
1. Instal dependensi:
   ```bash
   pip install -r requirements.txt
   ```
2. Jalankan portal web + API lokal:
   ```bash
   python dev_server.py
   ```
   Buka `http://127.0.0.1:8000` di browser.
3. Atau jalankan mode CLI lokal (menghasilkan `prakiraan_cuaca.csv` & `Prakiraan.png`):
   ```bash
   python EKSTRAK.py
   python POSISI.py
   ```
   *(atau `python POSISI.py --live` untuk langsung merender dari API BMKG).*

## Deploy ke GitHub & Vercel
1. Push repositori ini ke GitHub.
2. Masuk ke [Vercel](https://vercel.com) → **Add New Project** → pilih repositori GitHub Anda → klik **Deploy**.
3. Pengaturan build otomatis membaca `vercel.json`, `requirements.txt`, `public/`, dan `api/`.

> Opsional: ubah kode wilayah default dengan mengatur Environment Variable `BMKG_ADM4` di Vercel (default: `36.71.01.1003`).
