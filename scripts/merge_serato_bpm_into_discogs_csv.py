#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from rapidfuzz import fuzz, process
from mutagen import File as MutagenFile

# --- Discogs-style artist values that should NOT be used for matching ---
VARIOUS_SET = {"various", "various artists"}
UNKNOWN_SET = {"unknown", "unknown artist"}

AUDIO_EXTS = {".mp3", ".aiff", ".aif", ".flac", ".m4a", ".mp4", ".ogg", ".wav"}


def norm(s: str) -> str:
    """Normalize for matching (keep unicode, normalize punctuation/spacing)."""
    s = (s or "").strip().lower()
    s = s.replace("’", "'")
    s = re.sub(r"[\u2010-\u2015]", "-", s)  # unicode dashes -> hyphen
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def is_various_or_unknown(artist: str) -> bool:
    a = norm(artist)
    return a in VARIOUS_SET or a in UNKNOWN_SET


def strip_mix_suffixes(title: str) -> str:
    """
    Conservative cleanup: removes common trailing mix/version parentheticals.
    Helps match Discogs titles vs file titles.
    """
    t = (title or "").strip()
    t = re.sub(
        r"\s*\((original|extended|club|radio|dub|instrumental|edit|remix|mix|version|live|rework|re-edit).*?\)\s*$",
        "",
        t,
        flags=re.I,
    )
    t = re.sub(
        r"\s*-\s*(original|extended|club|radio|dub|instrumental|edit|remix|mix|version|rework|re-edit)\s*$",
        "",
        t,
        flags=re.I,
    )
    return t.strip()


def safe_float(x: object) -> Optional[float]:
    try:
        if x is None:
            return None
        if isinstance(x, (int, float)):
            return float(x)
        s = str(x).strip()
        if not s:
            return None
        return float(s)
    except Exception:
        return None


def bpm_from_common_tags(audio_path: Path) -> Optional[float]:
    """
    Try standard BPM tags first (TBPM / bpm / tempo).
    Quiet failure (no printing).
    """
    try:
        m = MutagenFile(str(audio_path), easy=True)
        if not m or not getattr(m, "tags", None):
            m = MutagenFile(str(audio_path), easy=False)
            if not m or not getattr(m, "tags", None):
                return None

        tags = m.tags
        # keys across formats
        for key in ("bpm", "tbpm", "tempo", "TBPM"):
            try:
                v = tags.get(key) if hasattr(tags, "get") else None
            except Exception:
                v = None

            if not v:
                continue

            if isinstance(v, list) and v:
                b = safe_float(v[0])
            else:
                b = safe_float(v)

            if b:
                return b

        return None
    except Exception:
        return None


def read_audio_title_artist(audio_path: Path) -> Tuple[str, str]:
    """
    Read title/artist from tags; fallback to filename 'Artist - Title'.
    Quiet failure.
    """
    title = ""
    artist = ""
    try:
        m = MutagenFile(str(audio_path), easy=True)
        if not m or not getattr(m, "tags", None):
            m = MutagenFile(str(audio_path), easy=False)

        if m and getattr(m, "tags", None):
            tags = m.tags
            if hasattr(tags, "get"):
                t = tags.get("title") or tags.get("TIT2")
                a = tags.get("artist") or tags.get("TPE1")

                if isinstance(t, list) and t:
                    title = str(t[0])
                elif t:
                    title = str(t)

                if isinstance(a, list) and a:
                    artist = str(a[0])
                elif a:
                    artist = str(a)
    except Exception:
        pass

    if not title or not artist:
        stem = audio_path.stem
        if " - " in stem:
            a, t = stem.split(" - ", 1)
            artist = artist or a
            title = title or t

    return (title or "").strip(), (artist or "").strip()


@dataclass(frozen=True)
class SeratoTrackRow:
    path: str
    title: str
    artist: str
    bpm: float


def iter_audio_files(root: Path) -> Iterable[Path]:
    if root.is_file():
        if root.suffix.lower() in AUDIO_EXTS:
            yield root
        return

    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in AUDIO_EXTS:
            yield p


def build_bpm_index(roots: List[Path], max_files: Optional[int] = None) -> List[SeratoTrackRow]:
    rows: List[SeratoTrackRow] = []
    scanned = 0

    for root in roots:
        for f in iter_audio_files(root):
            scanned += 1
            if max_files and scanned > max_files:
                break

            title, artist = read_audio_title_artist(f)
            bpm = bpm_from_common_tags(f)

            if bpm is None:
                continue

            rows.append(
                SeratoTrackRow(
                    path=str(f),
                    title=title,
                    artist=artist,
                    bpm=float(round(bpm, 2)),
                )
            )

            if scanned % 2000 == 0:
                print(f"Scanned {scanned} files... BPM found for {len(rows)}")

        if max_files and scanned > max_files:
            break

    print(f"Scan complete. Files scanned: {scanned}. BPM found for: {len(rows)}")
    return rows


# ------------------ Discogs CSV Helpers ------------------

def discogs_row_fields(row: Dict[str, str]) -> Tuple[str, str, str]:
    """
    Your Discogs export schema (from our exporter):
      track_title, artist, label
    """
    title = (row.get("track_title") or row.get("Track Name") or row.get("track") or row.get("title") or "").strip()
    artist = (row.get("artist") or row.get("Artist") or row.get("Release Artist") or "").strip()
    label = (row.get("label") or row.get("Label") or "").strip()
    return title, artist, label


def make_serato_choice_keys(st: SeratoTrackRow) -> List[str]:
    """
    Create multiple normalized keys to improve matching.
    """
    artist = norm(st.artist)
    title = norm(st.title)
    title2 = norm(strip_mix_suffixes(st.title))

    keys = set()
    if artist and title:
        keys.add(f"{artist} - {title}")
    if artist and title2:
        keys.add(f"{artist} - {title2}")

    # Title-only keys too (helps when Discogs artist is Various/Unknown)
    if title:
        keys.add(title)
    if title2:
        keys.add(title2)

    return [k for k in keys if k]


def merge_bpm(
    discogs_csv: Path,
    out_csv: Path,
    serato_tracks: List[SeratoTrackRow],
    match_threshold: int = 88,
) -> None:
    """
    Writes a new CSV with:
      - track_bpm (filled where matched)
      - rating (blank)
    Also writes a match report CSV for spot-checking.
    """

    # Build a choice list + map
    choices: List[str] = []
    choice_to_row: Dict[str, SeratoTrackRow] = {}

    for st in serato_tracks:
        for key in make_serato_choice_keys(st):
            if key not in choice_to_row:
                choice_to_row[key] = st
                choices.append(key)

    match_report_path = out_csv.with_name(out_csv.stem + "_match_report.csv")

    with discogs_csv.open("r", encoding="utf-8-sig", newline="") as fin, \
         out_csv.open("w", encoding="utf-8-sig", newline="") as fout, \
         match_report_path.open("w", encoding="utf-8-sig", newline="") as frep:

        reader = csv.DictReader(fin)
        if not reader.fieldnames:
            raise RuntimeError(f"No headers found in {discogs_csv}")

        fieldnames = list(reader.fieldnames)

        # Ensure output fields exist (snake_case to match your pipeline)
        if "track_bpm" not in fieldnames:
            fieldnames.append("track_bpm")
        if "rating" not in fieldnames:
            fieldnames.append("rating")

        writer = csv.DictWriter(fout, fieldnames=fieldnames)
        writer.writeheader()

        rep_fields = [
            "release_id",
            "album_title",
            "discogs_label",
            "discogs_artist",
            "discogs_track_title",
            "matched_serato_artist",
            "matched_serato_title",
            "matched_serato_bpm",
            "match_score",
            "serato_file_path",
            "match_mode",
        ]
        rep_writer = csv.DictWriter(frep, fieldnames=rep_fields)
        rep_writer.writeheader()

        filled = 0
        total = 0

        for row in reader:
            total += 1

            d_title, d_artist, d_label = discogs_row_fields(row)
            d_title_norm = norm(strip_mix_suffixes(d_title))
            d_artist_norm = norm(d_artist)

            # Decide matching mode:
            # If Discogs artist is Various/Unknown OR blank => title-only
            # else use "artist - title"
            if (not d_artist_norm) or is_various_or_unknown(d_artist):
                query = d_title_norm
                mode = "title_only"
            else:
                query = norm(f"{d_artist_norm} - {d_title_norm}")
                mode = "artist_title"

            best = process.extractOne(query, choices, scorer=fuzz.token_sort_ratio)
            if best:
                best_key, score, _ = best
            else:
                best_key, score = None, 0

            if best_key and score >= match_threshold:
                st = choice_to_row[best_key]
                row["track_bpm"] = str(st.bpm)
                row.setdefault("rating", "")

                filled += 1

                rep_writer.writerow({
                    "release_id": row.get("release_id", ""),
                    "album_title": row.get("album_title", ""),
                    "discogs_label": d_label,
                    "discogs_artist": d_artist,
                    "discogs_track_title": d_title,
                    "matched_serato_artist": st.artist,
                    "matched_serato_title": st.title,
                    "matched_serato_bpm": st.bpm,
                    "match_score": score,
                    "serato_file_path": st.path,
                    "match_mode": mode,
                })
            else:
                row.setdefault("track_bpm", "")
                row.setdefault("rating", "")

            writer.writerow(row)

        print(f"Done. BPM filled for {filled}/{total} rows.")
        print(f"Wrote: {out_csv}")
        print(f"Wrote match report: {match_report_path}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Merge Serato BPM into Discogs label CSV.")
    ap.add_argument("--discogs_csv", required=True, help="Path to Discogs/export CSV (your label source).")
    ap.add_argument("--out_csv", required=True, help="Output CSV path.")
    ap.add_argument(
        "--music_root",
        action="append",
        required=True,
        help="Root folder(s) containing Serato-managed music files. Repeat for multiple roots.",
    )
    ap.add_argument("--match_threshold", type=int, default=88, help="Fuzzy match threshold 0-100 (default 88).")
    ap.add_argument("--max_files", type=int, default=0, help="Debug: limit scan to N files (0 = no limit).")
    args = ap.parse_args()

    discogs_csv = Path(args.discogs_csv).expanduser()
    out_csv = Path(args.out_csv).expanduser()
    roots = [Path(p).expanduser() for p in args.music_root]
    max_files = args.max_files if args.max_files and args.max_files > 0 else None

    serato_tracks = build_bpm_index(roots, max_files=max_files)
    merge_bpm(discogs_csv, out_csv, serato_tracks, match_threshold=args.match_threshold)


if __name__ == "__main__":
    main()
