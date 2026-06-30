import os
import csv
import time
from pathlib import Path
from typing import Any, Dict, Optional

import requests
from dotenv import load_dotenv

API_BASE = "https://api.discogs.com"

def get_json(session: requests.Session, url: str, params: Optional[dict] = None) -> Dict[str, Any]:
    resp = session.get(url, params=params, timeout=30)
    if resp.status_code == 429:
        retry_after = resp.headers.get("Retry-After")
        time.sleep(int(retry_after) if retry_after and retry_after.isdigit() else 60)
        return get_json(session, url, params=params)
    resp.raise_for_status()
    return resp.json()

def main():
    load_dotenv()
    token = os.getenv("DISCOGS_TOKEN")
    username = os.getenv("DISCOGS_USERNAME")
    user_agent = os.getenv("DISCOGS_USER_AGENT", "hotspicydisco-labels/1.0")

    if not token or not username:
        raise SystemExit("Missing DISCOGS_TOKEN or DISCOGS_USERNAME in .env")

    session = requests.Session()
    session.headers.update({"User-Agent": user_agent, "Authorization": f"Discogs token={token}"})

    out_dir = Path("output")
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "release_ids.csv"

    seen = set()

    page = 1
    per_page = 100

    with out_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["release_id", "album_title"])

        while True:
            url = f"{API_BASE}/users/{username}/collection/folders/0/releases"
            payload = get_json(session, url, params={"page": page, "per_page": per_page})
            items = payload.get("releases", []) or []
            pagination = payload.get("pagination", {}) or {}

            if page == 1:
                print("Collection items:", pagination.get("items", 0))

            if not items:
                break

            for item in items:
                basic = item.get("basic_information", {}) or {}
                rid = basic.get("id")
                title = (basic.get("title") or "").strip()
                if not rid or rid in seen:
                    continue
                seen.add(rid)
                w.writerow([rid, title])

            pages = pagination.get("pages", page)
            if page >= pages:
                break
            page += 1

    print(f"Wrote {out_path} (unique releases: {len(seen)})")

if __name__ == "__main__":
    main()
