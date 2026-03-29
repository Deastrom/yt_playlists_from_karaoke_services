#!/usr/bin/env python3
"""
karafun.py — KaraFun search client (unauthenticated web scraper).

Scrapes KaraFun's website search results since they lack a public API.
Returns output identical to SingaClient so it's a drop-in replacement.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any
import requests
from bs4 import BeautifulSoup

CACHE_FILE = Path(__file__).parent.parent / ".cache" / "karafun.db"


class KaraFunClient:
    def __init__(self):
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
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
        page_size: int = 25,  # KaraFun web search doesn't easily paginate parameters, but we just take top N anyway
        page: int = 1,
        market: str = "US",
    ) -> list[dict]:
        """Search for songs on KaraFun web catalog. Returns list of song objects simulating Singa."""
        cache_key = f"{query}"
        cursor = self._db.execute("SELECT results_json FROM cache WHERE query_key = ?", (cache_key,))
        row = cursor.fetchone()
        if row:
            return json.loads(row[0])

        resp = self._session.get(
            f"https://www.karafun.com/search/?query={query}",
            timeout=15,
        )
        resp.raise_for_status()
        
        soup = BeautifulSoup(resp.text, 'html.parser')
        items = []
        
        for song in soup.select('.song'):
            title_el = song.select_one('a.text-label-title')
            artist_el = song.select_one('a.text-label-subtitle')
            
            if title_el and artist_el:
                items.append({
                    "id": title_el.get('href', ''),
                    "name": title_el.get_text(strip=True),
                    "artists": [{"name": artist_el.get_text(strip=True)}]
                })
                if len(items) >= page_size:
                    break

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
