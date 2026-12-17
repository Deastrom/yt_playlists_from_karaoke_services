# Youtube to Karaoke Sync 🎤

> [!WARNING]
> **Disclaimer:** This project is provided "as is" as an example of API automation intended purely for the author's own personal, non-commercial use. It is not an officially supported tool.

Automatically scan your YouTube Music "Liked Songs" against popular karaoke catalogs (Singa, KaraFun, & SongbookDB) and automatically generate cleanly sorted YTMusic playlists containing only the songs that are available to sing at karaoke!

When the script finds a "cover version" in the karaoke catalog (e.g., they only have the Glee version instead of the original), it automatically searches YouTube Music for that specific cover version and adds it to your playlist so you can practice exactly what you'll be singing.

## Supported Karaoke Services
- **Singa** (`--service singa`) - Default
- **KaraFun** (`--service karafun`) - Default
- **SongbookDB** (`--service songbookdb --dj-code <KJ_CODE>`)

## Setup

### 1. Install Dependencies
Requires Python 3.11+. Install the required libraries locally:
```bash
# If using pip:
pip install typer rich requests ytmusicapi thefuzz rapidfuzz python-levenshtein beautifulsoup4

# Or if using mise/uv:
mise trust
mise exec -- uv sync
```

### 2. Authenticate with YouTube Music
To let the script read your liked songs and create playlists, you need to provide it with your logged-in browser headers.
1. Open YouTube Music in your desktop browser.
2. Press `F12` to open Developer Tools, and go to the **Network** tab.
3. Do something (like clicking on a playlist or liking a song) to trigger an API request.
4. Right-click any `/browse` or `/next` request, select **Copy → Copy as cURL (bash)**.
5. Save that exact copied text into a new file called `.auth/ytmusic_curl.txt` (there is an `.example` file there for reference).
6. Run the auth parser:
```bash
python scripts/ytmusic_auth.py
```
*(This safely strips your cURL command into a `headers_auth.json` file which the sync script uses).*

### Note on Karaoke Auth
**No authentication is required for any of the supported services!** The script uses their unauthenticated web catalogs and APIs to perform its fuzzy matching, so you don't need any API keys.

## Usage

Run the main synchronization script natively. Singa and SongbookDB cache catalog searches in `.cache/`. KaraFun downloads its public CSV catalog once per run and matches songs locally.

**Default Run (Singa & KaraFun):**
```bash
python scripts/sync.py
```
*(Creates a playlist named "On Singa 🎤" and another named "On KaraFun 🎤")*

**Run for a specific service:**
```bash
python scripts/sync.py --service singa
```

**Advanced Options:**
- `--service singa,karafun,songbookdb`: Pass a comma-separated list of services to process
- `--dj-code <KJ_CODE>`: Specify the KJ code when using the `songbookdb` service (e.g. `--dj-code sultan`).
- `--limit 100`: Only process your 100 most recently liked songs
- `--threshold 85`: Set stricter fuzzy matching for title/artist (default 80)
- `--dry-run`: Evaluate matches and print the output tables without actually creating the playlist
