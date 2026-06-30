# scripts/export_discogs_collection.py
import os
import csv
import json
import time
import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, List

import requests
from dotenv import load_dotenv

API_BASE = "https://api.discogs.com"

# Strip Discogs suffixes like "Artist (2)" or "Label (12)"
SUFFIX_RE = re.compile(r"\s+\(\d+\)\s*$", re.IGNORECASE)


def clean_discogs_name(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return ""
    return SUFFIX_RE.sub("", s).strip()


def sleep_s(seconds: int, reason: str):
    print(f"Sleeping {seconds}s ({reason})...")
    time.sleep(seconds)


def get_json(
    session: requests.Session,
    url: str,
    params: Optional[dict] = None,
    max_retries: int = 8,
) -> Dict[str, Any]:
    backoff = 2

    for attempt in range(1, max_retries + 1):
        resp = session.get(url, params=params, timeout=45)

        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After")
            wait_s = int(retry_after) if (retry_after and retry_after.isdigit()) else 60
            sleep_s(wait_s, "HTTP 429 Too Many Requests")
            continue

        if resp.status_code >= 500:
            sleep_s(backoff, f"HTTP {resp.status_code} server error")
            backoff = min(backoff * 2, 60)
            continue

        if resp.status_code != 200:
            snippet = resp.text[:200].replace("\n", "\\n")
            raise RuntimeError(f"HTTP {resp.status_code} for {url} :: {snippet}")

        # Sometimes proxies/errors return HTML; detect and retry
        ct = (resp.headers.get("Content-Type") or "").lower()
        if "json" not in ct:
            snippet = resp.text[:200].replace("\n", "\\n")
            print(f"Non-JSON content-type '{ct}' (attempt {attempt}/{max_retries}) from {url}: {snippet}")
            sleep_s(backoff, "non-JSON response")
            backoff = min(backoff * 2, 60)
            continue

        try:
            return resp.json()
        except Exception:
            snippet = resp.text[:200].replace("\n", "\\n")
            print(f"JSON parse failed (attempt {attempt}/{max_retries}) from {url}: {snippet}")
            sleep_s(backoff, "json parse failed")
            backoff = min(backoff * 2, 60)

    raise RuntimeError(f"Failed to fetch JSON after {max_retries} attempts: {url}")


def pick_artist(release_data: dict) -> str:
    # Prefer artists_sort if present; else first artist name
    artist = clean_discogs_name((release_data.get("artists_sort") or "").strip())
    if artist:
        return artist
    artists = release_data.get("artists") or []
    if isinstance(artists, list) and artists:
        return clean_discogs_name((artists[0].get("name") or "").strip())
    return ""


def pick_label(release_data: dict) -> str:
    labels = release_data.get("labels") or []
    if isinstance(labels, list) and labels:
        return clean_discogs_name((labels[0].get("name") or "").strip())
    return ""


def iter_collection_release_ids(session: requests.Session, username: str, per_page: int = 100) -> List[Tuple[str, str]]:
    """
    Returns a list of (release_id, album_title) unique from collection folder 0.
    """
    seen = set()
    out: List[Tuple[str, str]] = []

    page = 1
    while True:
        url = f"{API_BASE}/users/{username}/collection/folders/0/releases"
        payload = get_json(session, url, params={"page": page, "per_page": per_page})

        pagination = payload.get("pagination", {}) or {}
        items = payload.get("releases", []) or []
        pages = int(pagination.get("pages", page) or page)

        if page == 1:
            print(f"Collection items: {pagination.get('items', 0)} (paged)")

        if not items:
            break

        for item in items:
            basic = item.get("basic_information", {}) or {}
            rid = basic.get("id")
            title = clean_discogs_name(basic.get("title") or "")
            if not rid:
                continue
            rid_str = str(rid)
            if rid_str in seen:
                continue
            seen.add(rid_str)
            out.append((rid_str, title))

        if page >= pages:
            break
        page += 1

    print(f"Unique releases found: {len(out)}")
    return out


def main():
    load_dotenv()

    token = os.getenv("DISCOGS_TOKEN")
    username = os.getenv("DISCOGS_USERNAME")
    user_agent = os.getenv("DISCOGS_USER_AGENT", "hotspicydisco-labels/1.0")

    if not token:
        raise SystemExit("Missing DISCOGS_TOKEN in .env")
    if not username:
        raise SystemExit("Missing DISCOGS_USERNAME in .env")

    out_dir = Path("output")
    out_dir.mkdir(parents=True, exist_ok=True)

    cache_dir = out_dir / "cache" / "releases"
    cache_dir.mkdir(parents=True, exist_ok=True)

    # We write to a temp file first, then rename (prevents "corrupted" partial CSV)
    out_csv = out_dir / "discogs_labels_source.csv"
    tmp_csv = out_dir / "discogs_labels_source.tmp.csv"

    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": user_agent,
            "Authorization": f"Discogs token={token}",
            "Accept": "application/vnd.discogs.v2+json",
        }
    )

    # 1) Get unique release ids fast
    release_list = iter_collection_release_ids(session, username=username, per_page=100)

    # 2) Write export (UTF-8 with BOM so Excel/Numbers behave)
    # Using newline="" per csv module best practice
    with tmp_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            "release_id",
            "album_title",
            "artist",
            "label",
            "track_position",
            "track_title",
        ])

        for i, (rid, album_title) in enumerate(release_list, start=1):
            cache_file = cache_dir / f"{rid}.json"

            if cache_file.exists():
                release_data = json.loads(cache_file.read_text(encoding="utf-8"))
            else:
                release_url = f"{API_BASE}/releases/{rid}"
                release_data = get_json(session, release_url)
                cache_file.write_text(json.dumps(release_data, ensure_ascii=False), encoding="utf-8")

            artist = pick_artist(release_data)
            label = pick_label(release_data)
            tracklist = release_data.get("tracklist", []) or []

            if not tracklist:
                w.writerow([rid, album_title, artist, label, "", ""])
            else:
                for tr in tracklist:
                    pos = (tr.get("position") or "").strip()
                    title = tr.get("title") or ""
                    # Keep full unicode
                    title = str(title).strip()
                    w.writerow([rid, album_title, artist, label, pos, title])

            if i % 50 == 0:
                print(f"Fetched releases: {i}/{len(release_list)}")

    # Atomic-ish replace
    tmp_csv.replace(out_csv)
    print(f"Wrote: {out_csv}")


if __name__ == "__main__":
    main()
