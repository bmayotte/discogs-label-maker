"""
Local metadata store for user-edited BPM and Rating values.
Stored as JSON: { release_id: { track_index: { "bpm": "...", "rating": "..." } } }
"""

import json
from pathlib import Path
from flask import current_app


def _meta_path() -> Path:
    return Path(current_app.config["OUTPUT_DIR"]) / "track_metadata.json"


def _load() -> dict:
    p = _meta_path()
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save(data: dict):
    p = _meta_path()
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def get_release_metadata(release_id: str) -> dict:
    """Return { "0": {"bpm": "124", "rating": "A"}, "1": {...}, ... } for a release."""
    return _load().get(release_id, {})


def save_release_metadata(release_id: str, tracks: dict):
    """Save track metadata. tracks = { "0": {"bpm": "...", "rating": "..."}, ... }"""
    data = _load()
    data[release_id] = tracks
    _save(data)


def get_all_edited_release_ids() -> set:
    """Return set of release IDs that have any user-edited metadata."""
    data = _load()
    return {rid for rid, tracks in data.items() if any(
        (t.get("bpm") or "").strip() or (t.get("rating") or "").strip() or (t.get("notes") or "").strip() or (t.get("duration") or "").strip()
        for t in tracks.values()
    )}


def merge_metadata_into_tracklist(release_id: str, tracklist: list[dict]) -> list[dict]:
    """Merge saved BPM/rating/notes/duration into a tracklist from extract_release_info."""
    meta = get_release_metadata(release_id)
    if not meta:
        return tracklist
    for i, track in enumerate(tracklist):
        saved = meta.get(str(i), {})
        if saved.get("bpm"):
            track["bpm"] = saved["bpm"]
        if saved.get("rating"):
            track["rating"] = saved["rating"]
        if saved.get("notes"):
            track["notes"] = saved["notes"]
        if saved.get("duration"):
            track["duration"] = saved["duration"]
    return tracklist
