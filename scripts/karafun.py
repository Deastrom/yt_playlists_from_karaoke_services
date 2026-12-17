#!/usr/bin/env python3
"""Search KaraFun's downloadable song catalog locally."""

import csv
from io import StringIO

import requests
from rapidfuzz import fuzz, process

if __package__:
    from .match import _normalize
else:
    from match import _normalize

CATALOG_URL = "https://www.karafun.com/cl/3107312/bf198d81f1153cad9e8b9ec7bce8b9b9/"


def _search_key(title: str, artist: str = "") -> str:
    words = _normalize(title).split() + _normalize(artist).split()
    return " ".join(sorted(words))


class KaraFunClient:
    def __init__(self):
        response = requests.get(CATALOG_URL, timeout=30)
        response.raise_for_status()

        reader = csv.DictReader(StringIO(response.content.decode("utf-8-sig")), delimiter=";")
        if not {"Id", "Title", "Artist"}.issubset(reader.fieldnames or ()):
            raise ValueError("KaraFun returned an unexpected catalog format.")

        self._songs = [
            {"id": row["Id"], "name": row["Title"], "artists": [{"name": row["Artist"]}]}
            for row in reader
            if row["Id"] and row["Title"] and row["Artist"]
        ]
        if not self._songs:
            raise ValueError("KaraFun returned an empty catalog.")

        self._search_keys = [
            _search_key(song["name"], song["artists"][0]["name"])
            for song in self._songs
        ]

    def search_songs(
        self,
        query: str,
        page_size: int = 25,
        page: int = 1,
        market: str = "US",
        *,
        artist: str = "",
    ) -> list[dict]:
        """Return the strongest title-and-artist candidates for the shared matcher."""
        key = _search_key(query, artist)
        if not key:
            return []

        results = process.extract(
            key,
            self._search_keys,
            scorer=fuzz.ratio,
            score_cutoff=50,
            limit=page * page_size,
        )
        offset = (page - 1) * page_size
        return [self._songs[index] for _, _, index in results[offset:]]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass
