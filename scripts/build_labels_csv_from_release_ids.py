import os
import csv
import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

import requests
from dotenv import load_dotenv

API_BASE = "https://api.discogs.com"

def sleep_with_message(seconds: int, reason: str):
    print(f"Sleeping {seconds}s ({reason})...")
    time.sleep(seconds)

def get_json(session: requests.Session, url: str, params: Optional[dict] = None, max_retries: int = 8) -> Dict[str, Any]:
    backoff = 2
    for attempt in range(1, max_retries + 1):
        resp = session.get(url, params=params, timeout=30)

        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After")
            wait_s = int(retry_after) if (retry_after and retry_after.isdigit()) else 60
            sleep_with_message(wait_s, "HTTP 429 Too Many Requests")
            continue

        if resp.status_code >= 500:
            sleep_with_message(backoff, f"HTTP {resp.status_code} server error")
            backoff = min(backoff * 2, 60)
            continue

        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code} for {url} :: {resp.text[:200]}")

        try:
            return resp.json()
        except Exception:
            snippet = resp.text[:200].replace("\n", "\\n")
            print(f"Non-JSON response (attempt {attempt}/{max_retries}) from {url}: {snippet}")
            sleep_with_message(backoff, "non-JSON body")
            backoff = min(backoff * 2, 60)

    raise RuntimeError(f"Failed after {max_retries} attempts: {url}")

def pick_artist(release_data: dict) -> str:
    a = (release_data.get("artists_sort") or "").strip()
    if a:
        return a
    artists = release_data.get("artists") or []
    if artists:
        return (artists[0].get("name") or "").strip()
    return ""

def pick_label(release_data: dict) -> str:
    labels = release_data.get("labels") or []
    if labels:
        return (labels[0].get("name") or "").strip()
    return ""

def main():
    load_dotenv()
    token = os.getenv("DISCOGS_TOKEN")
    user_agent = os.getenv("DISCOGS_USER_AGENT", "hotspicydisco-labels/1.0")

    if not token:
        raise SystemExit("Missing DISCOGS_TOKEN in .env")

    out_dir = Path("output")
    in_path = out_dir / "release_ids.csv"
    if not in_path.exists():
        raise SystemExit("Missing output/release_ids.csv. Run export_release_ids.py first.")

    cache_dir = out_dir / "cache" / "releases"
    cache_dir.mkdir(parents=True, exist_ok=True)

    out_csv = out_dir / "discogs_labels_source.csv"

    session = requests.Session()
    session.headers.update({"User-Agent": user_agent, "Authorization": f"Discogs token={token}"})

    # Read unique release ids
    release_rows = []
    with in_path.open("r", encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        for row in r:
            rid = (row.get("release_id") or "").strip()
            if rid:
                release_rows.append({"release_id": rid, "album_title": (row.get("album_title") or "").strip()})

    print("Unique releases to fetch:", len(release_rows))

    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["release_id", "album_title", "artist", "label", "track_position", "track_title"])

        for i, rr in enumerate(release_rows, start=1):
            rid = rr["release_id"]
            album_title = rr["album_title"]

            cache_file = cache_dir / f"{rid}.json"
            if cache_file.exists():
                release_data = json.loads(cache_file.read_text(encoding="utf-8"))
            else:
                release_url = f"{API_BASE}/releases/{rid}"
                release_data = get_json(session, release_url)
                cache_file.write_text(json.dumps(release_data), encoding="utf-8")

            artist = pick_artist(release_data)
            label = pick_label(release_data)

            tracklist = release_data.get("tracklist", []) or []
            if not tracklist:
                w.writerow([rid, album_title, artist, label, "", ""])
            else:
                for tr in tracklist:
                    pos = (tr.get("position") or "").strip()
                    title = (tr.get("title") or "").strip()
                    w.writerow([rid, album_title, artist, label, pos, title])

            if i % 50 == 0:
                print(f"Fetched {i}/{len(release_rows)}")

    print(f"Wrote: {out_csv}")

if __name__ == "__main__":
    main()
