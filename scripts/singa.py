#!/usr/bin/env python3
"""
singa.py — Singa search client (unauthenticated).

Wraps Singa's undocumented search API at https://api.singa.com/v1.4/.
No authentication required for searching the catalog.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any

import requests

BASE_URL = "https://api.singa.com/v1.4"
DEFAULT_MARKET = "US"
CACHE_FILE = Path(__file__).parent.parent / ".cache" / "singa.db"



class SingaClient:
    def __init__(self):
        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/json",
        })
        # Setup SQLite cache
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(CACHE_FILE)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS cache (query_key TEXT PRIMARY KEY, results_json TEXT)"
        )


    def search_songs(
        self,
        query: str,
        page_size: int = 25,
        page: int = 1,
        market: str = DEFAULT_MARKET,
    ) -> list[dict]:
        """Search for songs on Singa. Returns list of song objects."""
        cache_key = f"{query}|{page_size}|{page}|{market}"
        cursor = self._db.execute("SELECT results_json FROM cache WHERE query_key = ?", (cache_key,))
        row = cursor.fetchone()
        if row:
            return json.loads(row[0])

        resp = self._session.get(
            f"{BASE_URL}/search/",
            params={
                "search": query,
                "type": "songs,playlists,artists",
                "page_size": page_size,
                "page": page,
                "market": market,
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        items = (data.get("songs") or {}).get("items", [])

        self._db.execute(
            "INSERT OR REPLACE INTO cache (query_key, results_json) VALUES (?, ?)",
            (cache_key, json.dumps(items)),
        )
        self._db.commit()

        return items

    def close(self):
        self._session.close()
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
