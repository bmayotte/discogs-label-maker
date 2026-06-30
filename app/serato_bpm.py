"""
Auto-fill BPM and duration from local audio files (Serato library).
"""
import re
from pathlib import Path
from typing import Optional, Tuple, List
from mutagen import File as MutagenFile

AUDIO_EXTS = {".mp3", ".aiff", ".aif", ".flac", ".m4a", ".mp4", ".ogg", ".wav"}


def norm(s: str) -> str:
    """Normalize for matching."""
    s = (s or "").strip().lower()
    s = s.replace("'", "'")
    s = re.sub(r"[\u2010-\u2015]", "-", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def strip_mix_suffixes(title: str) -> str:
    """Remove common mix/version suffixes for better matching."""
    t = (title or "").strip()
    t = re.sub(
        r"\s*\((original|extended|club|radio|dub|instrumental|edit|remix|mix|version|live|rework|re-edit).*?\)\s*$",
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


def get_bpm_from_tags(audio_path: Path) -> Optional[float]:
    """Extract BPM from audio file tags."""
    try:
        m = MutagenFile(str(audio_path), easy=True)
        if not m or not getattr(m, "tags", None):
            m = MutagenFile(str(audio_path), easy=False)
            if not m or not getattr(m, "tags", None):
                return None

        tags = m.tags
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
                return round(b, 1)

        return None
    except Exception:
        return None


def get_duration_from_tags(audio_path: Path) -> Optional[str]:
    """Extract duration from audio file and format as MM:SS."""
    try:
        m = MutagenFile(str(audio_path))
        if m and hasattr(m.info, "length"):
            seconds = int(m.info.length)
            mins = seconds // 60
            secs = seconds % 60
            return f"{mins}:{secs:02d}"
        return None
    except Exception:
        return None


def read_title_artist_from_tags(audio_path: Path) -> Tuple[str, str]:
    """Read title/artist from tags; fallback to filename 'Artist - Title'."""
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


def find_matching_audio_file(
    track_title: str,
    track_artist: str,
    music_roots: List[Path],
    max_files: int = 50000
) -> Optional[Path]:
    """
    Search for audio file matching track title and artist.
    Returns first match found.
    """
    if not music_roots:
        print("[MATCH] No music roots provided")
        return None

    track_title_norm = norm(strip_mix_suffixes(track_title))
    track_artist_norm = norm(track_artist)
    
    print(f"[MATCH] Normalized search: title='{track_title_norm}', artist='{track_artist_norm}'")
    
    # More lenient matching - just check if key words appear
    track_title_words = set(track_title_norm.split())
    
    scanned = 0
    audio_count = 0
    best_match = None
    best_score = 0
    
    for root in music_roots:
        print(f"[MATCH] Checking root: {root}")
        if not root.exists():
            print(f"[MATCH] Root does not exist: {root}")
            continue
        
        print(f"[MATCH] Root exists, scanning files...")
            
        for audio_file in root.rglob("*"):
            if scanned >= max_files:
                break
                
            if not audio_file.is_file() or audio_file.suffix.lower() not in AUDIO_EXTS:
                continue
            
            audio_count += 1
            scanned += 1
            
            if scanned % 1000 == 0:
                print(f"[MATCH] Scanned {scanned} files, {audio_count} audio files...")
            
            file_title, file_artist = read_title_artist_from_tags(audio_file)
            file_title_norm = norm(strip_mix_suffixes(file_title))
            file_artist_norm = norm(file_artist)
            
            # Calculate match score based on word overlap
            file_title_words = set(file_title_norm.split())
            
            # Skip if no title words match
            common_words = track_title_words & file_title_words
            if not common_words:
                continue
            
            # Calculate score (0-100)
            title_score = len(common_words) / max(len(track_title_words), 1) * 100
            
            # Require at least 50% word match
            if title_score < 50:
                continue
            
            # Bonus for artist match (if not Various/Unknown)
            artist_score = 0
            if track_artist_norm not in ("various", "various artists", "unknown", "unknown artist", ""):
                if track_artist_norm in file_artist_norm or file_artist_norm in track_artist_norm:
                    artist_score = 50
            else:
                # For Various Artists, don't penalize
                artist_score = 25
            
            total_score = title_score + artist_score
            
            if total_score > best_score:
                best_score = total_score
                best_match = audio_file
                print(f"[MATCH] New best match (score={total_score:.1f}): {audio_file.name}")
                
                # If we have a very good match (>120), return immediately
                if total_score > 120:
                    print(f"[MATCH] Excellent match found, returning immediately")
                    return best_match
    
    print(f"[MATCH] Scan complete. Scanned {scanned} files, {audio_count} audio files")
    
    # Return best match if score is good enough (>60)
    if best_match and best_score > 60:
        print(f"[MATCH] Returning best match with score {best_score:.1f}")
        return best_match
    
    print(f"[MATCH] No good match found (best score: {best_score:.1f})")
    return None


def auto_fill_track_metadata(
    track_title: str,
    track_artist: str,
    music_roots: List[str]
) -> Tuple[Optional[float], Optional[str]]:
    """
    Auto-fill BPM and duration for a track by searching local audio files.
    Returns (bpm, duration) tuple.
    """
    roots = [Path(r).expanduser() for r in music_roots if r]
    
    audio_file = find_matching_audio_file(track_title, track_artist, roots)
    
    if not audio_file:
        return None, None
    
    bpm = get_bpm_from_tags(audio_file)
    duration = get_duration_from_tags(audio_file)
    
    return bpm, duration
