#!/usr/bin/env python3
"""
match.py — Fuzzy matching between YouTube Music and karaoke records.

Compares a YTMusic liked song against karaoke search results and returns
the best match above a confidence threshold.
"""

import re
from dataclasses import dataclass
from typing import Any, Optional

from thefuzz import fuzz


def _normalize(s: str) -> str:
    """Lowercase, strip featuring/remix noise, collapse whitespace."""
    s = s.lower()
    # Remove feat./ft./featuring
    s = re.sub(r"\bfeat\.?\b.*$", "", s)
    s = re.sub(r"\bft\.?\b.*$", "", s)
    s = re.sub(r"\bfeaturing\b.*$", "", s)
    # Remove parenthetical suffixes like (Live), (Acoustic), (Karaoke Version)
    s = re.sub(r"\(.*?\)", "", s)
    # Remove trailing punctuation
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class MatchResult:
    service_id: Any
    service_title: str
    service_artists: list[str]
    score: int          # 0–100
    title_score: int
    artist_score: int


def best_match(
    ytm_title: str,
    ytm_artists: list[str],
    service_results: list[dict],
    threshold: int = 70,
) -> Optional[MatchResult]:
    """
    Find the best karaoke match for a YTMusic song.

    Args:
        ytm_title: Song title from YouTube Music
        ytm_artists: List of artist names from YouTube Music
        service_results: List of song dicts from the karaoke search API
        threshold: Minimum combined score (0–100) to accept a match

    Returns:
        MatchResult if a good match is found, None otherwise
    """
    norm_title = _normalize(ytm_title)
    norm_artists = [_normalize(a) for a in ytm_artists]
    norm_artist_str = " ".join(norm_artists)

    best: Optional[MatchResult] = None

    for song in service_results:
        service_title = song.get("name", "") or song.get("original_name", "")
        service_artist_names = [
            a.get("name", "") for a in song.get("artists", [])
        ]

        s_norm_title = _normalize(service_title)
        s_norm_artist_str = _normalize(" ".join(service_artist_names))

        title_score = fuzz.token_sort_ratio(norm_title, s_norm_title)
        artist_score = fuzz.token_sort_ratio(norm_artist_str, s_norm_artist_str)

        # Weighted: title matters more than artist
        combined = int(title_score * 0.65 + artist_score * 0.35)

        if combined >= threshold:
            if best is None or combined > best.score:
                best = MatchResult(
                    service_id=song.get("id", ""),
                    service_title=service_title,
                    service_artists=service_artist_names,
                    score=combined,
                    title_score=title_score,
                    artist_score=artist_score,
                )

    return best
