#!/usr/bin/env python3
"""
sync.py — Find your YTMusic liked songs on Singa and build a playlist.

Flow:
  1. Fetch liked songs from YouTube Music
  2. Search each on Singa's catalog
  3. For exact matches (same artist), add the liked song's videoId
  4. For cover matches (different artist on Singa), search YTMusic for
     that specific cover version and add it too
  5. Create/update a YTMusic playlist with all matched songs

Usage:
    python scripts/sync.py --dry-run --limit 10
    python scripts/sync.py
    python scripts/sync.py --service karafun
"""

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeElapsedColumn
from rich.table import Table
from ytmusicapi import YTMusic

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from match import MatchResult, best_match, _normalize
from singa import SingaClient
from karafun import KaraFunClient
from songbookdb import SongbookDBClient

app = typer.Typer(help="Find YTMusic liked songs available on Singa/KaraFun/SongbookDB")
console = Console()

HEADERS_FILE = ROOT / "headers_auth.json"


@dataclass
class PlaylistEntry:
    """A song to add to the playlist, with context about how it was found."""
    video_id: str
    title: str
    artists: list[str]
    match: MatchResult
    is_cover: bool = False      # True if this is a cover version found via followup search
    original_title: str = ""    # The YTMusic liked song title that led to this match
    original_artists: list[str] = None  # type: ignore


def _load_ytm() -> YTMusic:
    if not HEADERS_FILE.exists():
        console.print(
            "[red]✗[/red] headers_auth.json not found. "
            "Run: [cyan]python scripts/ytmusic_auth.py[/cyan]"
        )
        raise typer.Exit(1)
    return YTMusic(str(HEADERS_FILE))


def _artists_match(ytm_artists: list[str], singa_artists: list[str]) -> bool:
    """Check if the primary artist is roughly the same between YTM and Singa."""
    if not ytm_artists or not singa_artists:
        return False
    return _normalize(ytm_artists[0]) == _normalize(singa_artists[0])


def _search_ytm_for_cover(
    yt: YTMusic,
    singa_title: str,
    singa_artists: list[str],
) -> Optional[dict]:
    """
    Search YTMusic for a specific song+artist from Singa.
    Returns the first matching YTMusic song result, or None.
    """
    primary_artist = singa_artists[0] if singa_artists else ""
    query = f"{singa_title} {primary_artist}".strip()
    try:
        results = yt.search(query, filter="songs", limit=5)
    except Exception:
        return None

    for r in results:
        if r.get("videoId") and r.get("resultType") == "song":
            return r
    return None


def _sync_service(
    service_id: str,
    yt: YTMusic,
    liked: list[dict],
    dry_run: bool,
    threshold: int,
    with_covers: bool = False,
    dj_code: str = None,
):
    if service_id == "songbookdb" and not dj_code:
        console.print("[red]Error: --dj-code must be provided when using the songbookdb service.[/red]")
        raise typer.Exit(1)

    if service_id == "karafun":
        service_name = "KaraFun"
        ServiceClass = KaraFunClient
    elif service_id == "songbookdb":
        service_name = f"SongbookDB ({dj_code})"
        ServiceClass = lambda: SongbookDBClient(dj_code)
    else:
        service_name = "Singa"
        ServiceClass = SingaClient
    
    playlist_name = f"On {service_name} 🎤"

    console.rule(f"[bold cyan]YTMusic liked → {service_name} search → YTMusic playlist[/bold cyan]")

    # 2. Search each on the chosen service
    entries: list[PlaylistEntry] = []
    covers_to_resolve: list[tuple[dict, MatchResult]] = []
    unmatched: list[dict] = []

    with ServiceClass() as search_client, Progress(
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task(f"Searching {service_name}", total=len(liked))

        for track in liked:
            title = track.get("title", "")
            artists = [a["name"] for a in track.get("artists", []) if a.get("name")]
            primary_artist = artists[0] if artists else ""

            if service_id == "karafun":
                results = search_client.search_songs(title, page_size=5, artist=primary_artist)
            else:
                query = f"{title} {primary_artist}".strip() if primary_artist else title
                results = search_client.search_songs(query, page_size=5)
            match = best_match(title, artists, results, threshold=threshold)

            if match:
                if _artists_match(artists, match.service_artists):
                    # Same artist — use the original liked song's videoId
                    if track.get("videoId"):
                        entries.append(PlaylistEntry(
                            video_id=track["videoId"],
                            title=title,
                            artists=artists,
                            match=match,
                        ))
                elif with_covers:
                    # Different artist on service — it's a cover, resolve later
                    covers_to_resolve.append((track, match))
            else:
                unmatched.append(track)

            progress.advance(task)

    # 3. Resolve covers — search YTMusic for the matched artist's version
    if covers_to_resolve and with_covers:
        console.print(f"\n[cyan]→[/cyan] Resolving [bold]{len(covers_to_resolve)}[/bold] "
                      f"cover versions on YTMusic...")

        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Searching YTMusic", total=len(covers_to_resolve))

            for track, match in covers_to_resolve:
                ytm_result = _search_ytm_for_cover(yt, match.service_title, match.service_artists)
                if ytm_result and ytm_result.get("videoId"):
                    cover_artists = [a["name"] for a in ytm_result.get("artists", []) if a.get("name")]
                    entries.append(PlaylistEntry(
                        video_id=ytm_result["videoId"],
                        title=ytm_result.get("title", match.service_title),
                        artists=cover_artists,
                        match=match,
                        is_cover=True,
                        original_title=track.get("title", ""),
                        original_artists=[a["name"] for a in track.get("artists", []) if a.get("name")],
                    ))
                progress.advance(task)

    # 4. Report
    console.print()
    console.rule(f"[bold]{service_name} Results[/bold]")
    direct = [e for e in entries if not e.is_cover]
    covers = [e for e in entries if e.is_cover]
    console.print(f"  [green]Direct matches: {len(direct)}[/green]")
    console.print(f"  [blue]Cover versions:  {len(covers)}[/blue]")
    console.print(f"  [yellow]Not found:       {len(unmatched)}[/yellow]")

    if direct:
        console.print()
        _print_direct_table(direct, service_name)
    if covers:
        console.print()
        _print_cover_table(covers, service_name)

    if dry_run:
        console.print("\n[yellow]Dry run — no playlist created.[/yellow]\n")
        return

    if not entries:
        console.print("[yellow]No matches — nothing to add.[/yellow]\n")
        return

    # Sort entries by artist then title so the resulting playlist is grouped by artist
    entries.sort(key=lambda e: (
        e.artists[0].lower() if e.artists else "",
        e.title.lower()
    ))

    # 5. Create or update YTMusic playlist
    video_ids = [e.video_id for e in entries]
    console.print(f"\n[cyan]→[/cyan] Playlist: [bold]{playlist_name}[/bold]")
    playlists = yt.get_library_playlists(limit=100)
    existing = next((p for p in playlists if p["title"] == playlist_name), None)

    if existing:
        playlist_id = existing["playlistId"]
        console.print(f"  Using existing playlist [dim]{playlist_id}[/dim]")
        
        # Clear existing items so we can enforce the new clean sorted order
        existing_list = yt.get_playlist(playlist_id, limit=5000)
        old_tracks = existing_list.get("tracks", [])
        if old_tracks:
            console.print(f"  Clearing {len(old_tracks)} old tracks to apply fresh sort...")
            yt.remove_playlist_items(playlist_id, old_tracks)
    else:
        playlist_id = yt.create_playlist(
            title=playlist_name,
            description=f"Liked songs available on {service_name} karaoke. Auto-synced.",
        )
        console.print(f"  Created playlist [dim]{playlist_id}[/dim]")

    # Deduplicate video_ids locally (preserves order)
    unique_video_ids = list(dict.fromkeys(video_ids))
    duplicates_count = len(video_ids) - len(unique_video_ids)

    # Add items in chunks to avoid YouTube API limits
    added_count = 0
    chunk_size = 50
    
    with Progress(
        TextColumn("[cyan]→[/cyan] Adding to playlist: [progress.percentage]{task.percentage:>3.0f}%"),
        BarColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Adding", total=len(unique_video_ids))
        for i in range(0, len(unique_video_ids), chunk_size):
            chunk = unique_video_ids[i:i + chunk_size]
            # duplicates=True prevents the API from failing the entire batch with a "Duplicate" confirm dialog
            res = yt.add_playlist_items(playlist_id, chunk, duplicates=True)
            
            if isinstance(res, dict) and res.get("status") == "STATUS_SUCCEEDED":
                added_count += len(chunk)
            else:
                error_msg = res.get("status") if isinstance(res, dict) else "Unknown error"
                console.print(f"\n[yellow]⚠[/yellow] Failed to add chunk starting at {i} ({error_msg})")
            
            progress.advance(task, advance=len(chunk))

    console.rule()
    if duplicates_count > 0:
        console.print(f"  [dim]Filtered {duplicates_count} duplicate matches.[/dim]")
    
    success_msg = (
        f"[green]✓[/green] Successfully added [bold]{added_count}[/bold] "
        f"out of [bold]{len(unique_video_ids)}[/bold] unique songs "
        f"to [bold]{playlist_name}[/bold]"
    )
    if with_covers:
        success_msg += f" ({len(direct)} direct + {len(covers)} covers)"
    else:
        success_msg += f" ({len(direct)} direct matches)"
    
    console.print(success_msg + "\n")


@app.command()
def main(
    service: str = typer.Option(
        "singa,karafun", "--service", help="Which karaoke catalog to search (e.g. singa,karafun,songbookdb)"
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show matches without creating playlist"),
    with_covers: bool = typer.Option(False, "--with-covers", help="Search for and add cover versions when exact artist isn't found"),
    threshold: int = typer.Option(80, "--threshold", help="Minimum match score 0–100"),
    limit: Optional[int] = typer.Option(None, "--limit", help="Max liked songs to process"),
    dj_code: Optional[str] = typer.Option(None, "--dj-code", help="DJ Code for SongbookDB"),
):
    """
    Fetch your YTMusic liked songs, search each on Singa/Karafun/SongbookDB, and create
    a YTMusic playlist of songs that are available on the catalog.

    By default, only exact artist matches are added. Use --with-covers to also 
    search for and add cover versions from other artists.
    """
    # 1. Fetch liked songs ONCE
    console.print("[cyan]→[/cyan] Fetching liked songs from YouTube Music...")
    yt = _load_ytm()
    liked_raw = yt.get_liked_songs(limit=5000)
    liked = liked_raw.get("tracks", [])

    # Apply limit AFTER fetch (ytmusicapi doesn't reliably honor the limit param)
    if limit:
        liked = liked[:limit]

    console.print(f"[green]✓[/green] Processing [bold]{len(liked)}[/bold] liked songs\n")

    # Run for each service
    services = [s.strip().lower() for s in service.split(",")]
    
    for s in services:
        if s not in ["singa", "karafun", "songbookdb"]:
            console.print(f"[red]Unknown service: {s}[/red]")
            continue
            
        _sync_service(
            service_id=s,
            yt=yt,
            liked=liked,
            dry_run=dry_run,
            threshold=threshold,
            with_covers=with_covers,
            dj_code=dj_code
        )


# ── Tables ────────────────────────────────────────────────────────────────────

def _print_direct_table(entries: list[PlaylistEntry], service_name: str):
    table = Table(title="Direct matches", header_style="bold cyan", show_lines=False)
    table.add_column("YTMusic", style="white", max_width=45)
    table.add_column(service_name, style="cyan", max_width=45)
    table.add_column("Score", justify="right", style="green")
    for e in entries:
        ytm_label = e.title
        if e.artists:
            ytm_label += f" — {', '.join(e.artists)}"
        service_label = e.match.service_title
        if e.match.service_artists:
            service_label += f" — {', '.join(e.match.service_artists)}"
        table.add_row(ytm_label, service_label, str(e.match.score))
    console.print(table)


def _print_cover_table(entries: list[PlaylistEntry], service_name: str):
    table = Table(title=f"Cover versions (found via {service_name})", header_style="bold blue", show_lines=False)
    table.add_column("You liked", style="white", max_width=35)
    table.add_column(f"{service_name} has", style="cyan", max_width=35)
    table.add_column("Adding to playlist", style="green", max_width=35)
    table.add_column("Score", justify="right", style="dim")
    for e in entries:
        liked_label = e.original_title or ""
        if e.original_artists:
            liked_label += f" — {', '.join(e.original_artists)}"
        service_label = e.match.service_title
        if e.match.service_artists:
            service_label += f" — {', '.join(e.match.service_artists)}"
        add_label = e.title
        if e.artists:
            add_label += f" — {', '.join(e.artists)}"
        table.add_row(liked_label, service_label, add_label, str(e.match.score))
    console.print(table)


if __name__ == "__main__":
    app()
