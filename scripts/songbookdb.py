#!/usr/bin/env python3
"""
songbookdb.py — SongbookDB search client.

Wraps SongbookDB's internal PWA API.
"""

import json
import sqlite3
import time
from pathlib import Path

import requests

CACHE_FILE = Path(__file__).parent.parent / ".cache" / "songbookdb.db"


class SongbookDBClient:
    def __init__(self, dj_code: str):
        self.dj_code = dj_code
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": "https://www.songbookdb.com/",
            "Origin": "https://www.songbookdb.com",
            "Accept": "application/json, text/javascript, */*; q=0.01",
        })
        
        # Setup SQLite cache
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(CACHE_FILE)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS cache (query_key TEXT PRIMARY KEY, results_json TEXT)"
        )

        self._rn = None
        self._dj_data = None
        self._init_session()

    def _init_session(self):
        # 1. Get Token
        url_token = f"https://www.songbookdb.com/pwa/getToken.php?={int(time.time()*1000)}"
        resp = self._session.post(url_token, data={})
        resp.raise_for_status()
        self._rn = resp.json().get("RN")

        # 2. Get DJ Data
        url_dj = f"https://www.songbookdb.com/pwa/djSearch.php?={int(time.time()*1000)}"
        resp = self._session.post(url_dj, data={"r": self._rn, "djCode": self.dj_code})
        resp.raise_for_status()
        
        dj_resp = resp.json()
        if "a" in dj_resp and "djData" in dj_resp["a"]:
            self._dj_data = dj_resp["a"]["djData"]
            venues = dj_resp["a"].get("venues", [])
            if venues:
                self._dj_data["rig"] = venues[0].get("rig", self._dj_data.get("rig"))
                self._dj_data["currentVenue"] = venues[0].get("vID", self._dj_data.get("currentVenue"))
        else:
            raise ValueError(f"Failed to find DJ code '{self.dj_code}': {dj_resp}")

    def search_songs(
        self,
        query: str,
        page_size: int = 25,
        page: int = 1,
        market: str = "US",
    ) -> list[dict]:
        """Search for songs on SongbookDB. Returns list of song objects simulating Singa."""
        cache_key = f"{self.dj_code}|{query}"
        cursor = self._db.execute("SELECT results_json FROM cache WHERE query_key = ?", (cache_key,))
        row = cursor.fetchone()
        if row:
            return json.loads(row[0])

        if not self._dj_data:
            return []

        url_search = f"https://www.songbookdb.com/pwa/search.php?={int(time.time()*1000)}"
        payload = {
            "r": self._rn,
            "dj": self._dj_data.get("user_id"),
            "rig": self._dj_data.get("rig"),
            "type": "Keyword",
            "s": "BOTH",
            "p": 0,
            "tags": "[]",
            "kw": query,
            "l": "",
            "ven": self._dj_data.get("currentVenue", -1),
            "pForm": "web",
            "favsVersion": 2,
            "tipTheDJVersion": 2
        }

        resp = self._session.post(url_search, data=payload)
        resp.raise_for_status()
        data = resp.json()
        
        raw_songs = (data.get("a") or {}).get("songs", [])
        items = []
        
        for song in raw_songs:
            items.append({
                "id": song.get("ID", ""),
                "name": song.get("T", ""),
                "artists": [{"name": song.get("A", "")}]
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
