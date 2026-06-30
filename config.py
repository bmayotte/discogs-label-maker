import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", os.urandom(24).hex())
    DISCOGS_CONSUMER_KEY = os.getenv("DISCOGS_CONSUMER_KEY", "")
    DISCOGS_CONSUMER_SECRET = os.getenv("DISCOGS_CONSUMER_SECRET", "")
    DISCOGS_USER_AGENT = os.getenv("DISCOGS_USER_AGENT", "hotspicydisco-labels/2.0")
    # Fallback: personal token auth (your existing .env setup)
    DISCOGS_TOKEN = os.getenv("DISCOGS_TOKEN", "")
    DISCOGS_USERNAME = os.getenv("DISCOGS_USERNAME", "")
    OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
    CACHE_DIR = os.path.join(OUTPUT_DIR, "cache", "releases")
    # Music library paths for auto-filling BPM (comma-separated)
    MUSIC_ROOTS = [p.strip() for p in os.getenv("MUSIC_ROOTS", "").split(",") if p.strip()]
