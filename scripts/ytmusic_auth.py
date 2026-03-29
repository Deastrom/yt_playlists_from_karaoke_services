#!/usr/bin/env python3
"""
ytmusic_auth.py — Set up YouTube Music authentication.

Uses the same approach as nfcu: save a cURL export from your browser
to .auth/ytmusic_curl.txt, then this script parses it into the format
ytmusicapi needs.

Usage:
    python scripts/ytmusic_auth.py
    python scripts/ytmusic_auth.py --setup   # show instructions

One-time setup:
  1. Open https://music.youtube.com in your browser (logged in)
  2. Open DevTools → Network tab
  3. Click any request to music.youtube.com
  4. Right-click → Copy as cURL
  5. Save to .auth/ytmusic_curl.txt
  6. Run this script
"""

import re
from pathlib import Path

import typer
from rich.console import Console
from ytmusicapi import setup

console = Console()
app = typer.Typer()

ROOT = Path(__file__).parent.parent
CURL_FILE = ROOT / ".auth" / "ytmusic_curl.txt"
HEADERS_FILE = ROOT / "headers_auth.json"


def parse_curl_headers(curl_command: str) -> str:
    """Parse a cURL command string and extract headers for ytmusicapi."""
    lines = curl_command.split('\n')
    headers = {}
    cookies = {}

    for line in lines:
        line = line.rstrip('\\').strip()

        if line.startswith("-H"):
            header_part = line[2:].strip()
            # Strip surrounding quotes
            for q in ("'", '"'):
                if header_part.startswith(q) and q in header_part[1:]:
                    header_part = header_part[1:header_part.rfind(q)]
                    break
            if ':' in header_part:
                name, value = header_part.split(':', 1)
                headers[name.strip()] = value.strip()

        elif line.startswith("-b"):
            cookie_part = line[2:].strip()
            for q in ("'", '"'):
                if cookie_part.startswith(q) and q in cookie_part[1:]:
                    cookie_part = cookie_part[1:cookie_part.rfind(q)]
                    break
            for cookie in cookie_part.split(';'):
                if '=' in cookie:
                    name, value = cookie.strip().split('=', 1)
                    cookies[name] = value

    if cookies:
        headers['Cookie'] = '; '.join(f'{k}={v}' for k, v in cookies.items())

    if not headers:
        raise ValueError("Could not parse any headers from curl command")

    return '\n'.join(f"{k}: {v}" for k, v in headers.items())


@app.command()
def main(
    setup_instructions: bool = typer.Option(False, "--setup", help="Show setup instructions"),
):
    """Parse YouTube Music auth from a saved cURL command."""

    if setup_instructions or not CURL_FILE.exists():
        console.print(f"""
[bold cyan]YouTube Music Auth Setup[/bold cyan]

1. Open [link=https://music.youtube.com]music.youtube.com[/link] (logged in)
2. Open DevTools ([bold]F12[/bold]) → [bold]Network[/bold] tab
3. Click any request to music.youtube.com
4. Right-click → [bold]Copy as cURL[/bold]
5. Save to [cyan]{CURL_FILE}[/cyan]
6. Run this script again

[dim]See .auth/ytmusic_curl.txt.example for reference format[/dim]
""")
        if not CURL_FILE.exists():
            raise typer.Exit(1)
        return

    console.print(f"[green]✓[/green] Found [cyan]{CURL_FILE}[/cyan]")
    curl_command = CURL_FILE.read_text()
    headers_str = parse_curl_headers(curl_command)
    setup(filepath=str(HEADERS_FILE), headers_raw=headers_str)
    console.print(f"[green]✓[/green] Auth saved to [cyan]{HEADERS_FILE}[/cyan]")


if __name__ == "__main__":
    app()
