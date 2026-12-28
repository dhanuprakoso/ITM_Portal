"""Vercel Python Serverless Function: GET /api/regions -> ADM1..ADM4 dropdowns & search."""

from __future__ import annotations

import json
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from prakicu.regions import get_children, get_provinces, search_villages


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        q = (params.get("q", [""])[0] or "").strip()
        level = (params.get("level", ["provinces"])[0] or "provinces").strip().lower()
        parent = (params.get("parent", [""])[0] or "").strip()

        if q:
            items = search_villages(q, limit=20)
            payload = {"query": q, "items": items}
        elif level == "provinces" or not parent:
            payload = {"level": "provinces", "items": get_provinces()}
        else:
            payload = {"level": level, "parent": parent, "items": get_children(parent)}

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, s-maxage=86400")
        self.end_headers()
        self.wfile.write(body)
