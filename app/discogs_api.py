"""
Discogs API helpers: collection fetching, release details, genre extraction.
"""

import json
import re
import time
from pathlib import Path
from typing import Any, Optional

from flask import current_app

SUFFIX_RE = re.compile(r"\s+\(\d+\)\s*$", re.IGNORECASE)
API_BASE = "https://api.discogs.com"


def clean_name(s: str) -> str:
    s = (s or "").strip()
    return SUFFIX_RE.sub("", s).strip() if s else ""


def get_json(session, url: str, params: Optional[dict] = None, max_retries: int = 6) -> dict:
    backoff = 2
    for attempt in range(1, max_retries + 1):
        resp = session.get(url, params=params, timeout=30)

        if resp.status_code == 429:
            wait = int(resp.headers.get("Retry-After", 60))
            time.sleep(wait)
            continue

        if resp.status_code >= 500:
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)
            continue

        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")

        return resp.json()

    raise RuntimeError(f"Failed after {max_retries} retries: {url}")


def fetch_collection(session, username: str) -> list[dict]:
    """Fetch all releases from user's collection (folder 0 = All)."""
    releases = []
    seen = set()
    page = 1

    while True:
        url = f"{API_BASE}/users/{username}/collection/folders/0/releases"
        data = get_json(session, url, params={"page": page, "per_page": 100})
        items = data.get("releases", []) or []
        pagination = data.get("pagination", {})

        for item in items:
            basic = item.get("basic_information", {}) or {}
            rid = str(basic.get("id", ""))
            if not rid or rid in seen:
                continue
            seen.add(rid)

            artists = basic.get("artists", [])
            artist_name = clean_name(artists[0]["name"]) if artists else ""

            labels = basic.get("labels", [])
            label_name = clean_name(labels[0]["name"]) if labels else ""

            # Genres and styles from basic_information
            genres = basic.get("genres", []) or []
            styles = basic.get("styles", []) or []

            # Try to get track count from cache
            track_count = 0
            cache_dir = Path(current_app.config["CACHE_DIR"])
            cache_file = cache_dir / f"{rid}.json"
            if cache_file.exists():
                try:
                    cached = json.loads(cache_file.read_text(encoding="utf-8"))
                    track_count = len(cached.get("tracklist", []) or [])
                except Exception:
                    pass

            # date_added from collection item (not basic_information)
            date_added_raw = (item.get("date_added") or "").strip()
            date_added = date_added_raw[:10] if date_added_raw else ""

            releases.append({
                "release_id": rid,
                "title": clean_name(basic.get("title", "")),
                "artist": artist_name,
                "label": label_name,
                "year": basic.get("year", ""),
                "thumb": basic.get("thumb", ""),
                "genres": genres,
                "styles": styles,
                "track_count": track_count,
                "date_added": date_added,
            })

        pages = pagination.get("pages", page)
        if page >= pages:
            break
        page += 1

    return releases


def fetch_release_detail(session, release_id: str) -> dict:
    """Fetch full release details including tracklist and genres."""
    cache_dir = Path(current_app.config["CACHE_DIR"])
    cache_file = cache_dir / f"{release_id}.json"

    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    url = f"{API_BASE}/releases/{release_id}"
    data = get_json(session, url)
    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def extract_release_info(release_data: dict) -> dict:
    """Extract structured info from a full release response."""
    artist = clean_name((release_data.get("artists_sort") or "").strip())
    if not artist:
        artists = release_data.get("artists", [])
        if artists:
            artist = clean_name(artists[0].get("name", ""))

    labels = release_data.get("labels", [])
    label = clean_name(labels[0]["name"]) if labels else ""

    genres = release_data.get("genres", []) or []
    styles = release_data.get("styles", []) or []

    tracklist = []
    for tr in release_data.get("tracklist", []) or []:
        pos = (tr.get("position") or "").strip()
        title = (tr.get("title") or "").strip()
        # Track-level artists (for compilations)
        track_artists = tr.get("artists", [])
        track_artist = clean_name(track_artists[0]["name"]) if track_artists else ""

        # Extra artists (remixers, etc.)
        extra = tr.get("extraartists", [])
        extra_names = [clean_name(e.get("name", "")) for e in extra if e.get("name")]

        tracklist.append({
            "position": pos,
            "title": title,
            "artist": track_artist,
            "extra_artists": extra_names,
            "duration": (tr.get("duration") or "").strip(),
        })

    return {
        "release_id": str(release_data.get("id", "")),
        "title": clean_name(release_data.get("title", "")),
        "artist": artist,
        "label": label,
        "year": release_data.get("year", ""),
        "genres": genres,
        "styles": styles,
        "tracklist": tracklist,
    }
