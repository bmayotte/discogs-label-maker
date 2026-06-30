import os
from dotenv import load_dotenv
import discogs_client

def main():
    load_dotenv()

    token = os.getenv("DISCOGS_TOKEN")
    username = os.getenv("DISCOGS_USERNAME")
    user_agent = os.getenv("DISCOGS_USER_AGENT", "discogs-labels/1.0")

    if not token:
        raise SystemExit("Missing DISCOGS_TOKEN in .env")

    d = discogs_client.Client(user_agent, user_token=token)
    me = d.identity()

    print("Authenticated as:", me.username)

    # Folder 0 is typically "All" collection items
    folders = list(me.collection_folders)
    print("Collection folders:", [(f.id, f.name) for f in folders])

    all_folder = folders[0]
    releases = all_folder.releases
    print("Total collection items (paginated):", releases.count)

    # Fetch first page and show a couple examples
    for item in list(releases)[:3]:
        r = item.release
        print(f"- {r.id}: {r.title} ({r.year})")
        if r.tracklist:
            t = r.tracklist[0]
            print(f"  first track: {t.position} - {t.title}")

if __name__ == "__main__":
    main()
