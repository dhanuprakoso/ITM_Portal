"""Local development server mirroring Vercel routes: /, /api/poster, /api/forecast, /api/maritim."""

from __future__ import annotations

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from api.forecast import handler as ForecastHandler
from api.maritim import handler as MaritimHandler
from api.poster import handler as PosterHandler
from api.regions import handler as RegionsHandler

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


class LocalDevHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC_DIR), **kwargs)

    def end_headers(self) -> None:
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        super().end_headers()

    def do_GET(self) -> None:
        if self.path.startswith("/api/poster"):
            PosterHandler.do_GET(self)
            return
        if self.path.startswith("/api/forecast"):
            ForecastHandler.do_GET(self)
            return
        if self.path.startswith("/api/maritim"):
            MaritimHandler.do_GET(self)
            return
        if self.path.startswith("/api/regions"):
            RegionsHandler.do_GET(self)
            return
        if self.path == "/" or self.path.startswith("/?"):
            self.path = "/index.html"
        super().do_GET()


def main() -> int:
    parser = argparse.ArgumentParser(description="Jalankan server web lokal untuk uji coba UI + API.")
    parser.add_argument("--host", default="127.0.0.1", help="Host bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port server (default: 8000)")
    args = parser.parse_args()

    server = ReusableThreadingHTTPServer((args.host, args.port), LocalDevHandler)
    print(f"Server uji coba berjalan di: http://{args.host}:{args.port}", flush=True)
    print("Tekan Ctrl+C untuk berhenti.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
