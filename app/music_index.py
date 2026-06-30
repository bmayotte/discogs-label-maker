"""
Music library indexer - builds a fast lookup database of all audio files.
"""
import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from app.serato_bpm import (
    AUDIO_EXTS, norm, strip_mix_suffixes,
    get_bpm_from_tags, get_duration_from_tags, read_title_artist_from_tags
)


class MusicIndex:
    def __init__(self, cache_file: Path):
        self.cache_file = cache_file
        self.index: Dict[str, dict] = {}
        self.loaded = False
    
    def build_index(self, music_roots: List[str], force_rebuild: bool = False) -> int:
        """Build or load the music index. Returns number of tracks indexed."""
        
        # Check if cache exists and is recent
        if not force_rebuild and self.cache_file.exists():
            try:
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.index = data.get('tracks', {})
                    self.loaded = True
                    print(f"[INDEX] Loaded {len(self.index)} tracks from cache")
                    return len(self.index)
            except Exception as e:
                print(f"[INDEX] Failed to load cache: {e}")
        
        # Build new index
        print(f"[INDEX] Building music index from {len(music_roots)} root(s)...")
        self.index = {}
        scanned = 0
        
        for root_str in music_roots:
            root = Path(root_str).expanduser()
            if not root.exists():
                print(f"[INDEX] Skipping non-existent root: {root}")
                continue
            
            print(f"[INDEX] Scanning: {root}")
            
            for audio_file in root.rglob("*"):
                if not audio_file.is_file() or audio_file.suffix.lower() not in AUDIO_EXTS:
                    continue
                
                scanned += 1
                if scanned % 500 == 0:
                    print(f"[INDEX] Scanned {scanned} files...")
                
                try:
                    title, artist = read_title_artist_from_tags(audio_file)
                    bpm = get_bpm_from_tags(audio_file)
                    duration = get_duration_from_tags(audio_file)
                    
                    if not title:
                        continue
                    
                    # Create search keys
                    title_norm = norm(strip_mix_suffixes(title))
                    artist_norm = norm(artist)
                    
                    # Store with multiple keys for better matching
                    keys = []
                    if artist_norm and artist_norm not in ("various", "various artists", "unknown", "unknown artist"):
                        keys.append(f"{artist_norm}|{title_norm}")
                    keys.append(f"|{title_norm}")  # Title-only key
                    
                    track_data = {
                        'title': title,
                        'artist': artist,
                        'bpm': bpm,
                        'duration': duration,
                        'path': str(audio_file)
                    }
                    
                    for key in keys:
                        if key not in self.index:
                            self.index[key] = track_data
                
                except Exception as e:
                    # Skip files that can't be read
                    pass
        
        print(f"[INDEX] Indexed {len(self.index)} tracks from {scanned} files")
        
        # Save cache
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'tracks': self.index,
                    'roots': music_roots,
                    'count': len(self.index)
                }, f)
            print(f"[INDEX] Saved cache to {self.cache_file}")
        except Exception as e:
            print(f"[INDEX] Failed to save cache: {e}")
        
        self.loaded = True
        return len(self.index)
    
    def find_match(self, title: str, artist: str) -> Optional[dict]:
        """Find best matching track in the index."""
        if not self.loaded or not self.index:
            return None
        
        title_norm = norm(strip_mix_suffixes(title))
        artist_norm = norm(artist)
        
        # Try exact match with artist first
        if artist_norm and artist_norm not in ("various", "various artists", "unknown", "unknown artist"):
            key = f"{artist_norm}|{title_norm}"
            if key in self.index:
                return self.index[key]
        
        # Try title-only match
        key = f"|{title_norm}"
        if key in self.index:
            return self.index[key]
        
        # Fuzzy match - find best partial match
        title_words = set(title_norm.split())
        best_match = None
        best_score = 0
        
        for key, track in self.index.items():
            _, key_title = key.split('|', 1)
            key_words = set(key_title.split())
            
            common = title_words & key_words
            if not common:
                continue
            
            score = len(common) / max(len(title_words), 1) * 100
            
            if score > best_score and score >= 60:
                best_score = score
                best_match = track
        
        return best_match


# Global index instance
_music_index: Optional[MusicIndex] = None


def get_music_index(cache_dir: Path) -> MusicIndex:
    """Get or create the global music index."""
    global _music_index
    if _music_index is None:
        cache_file = cache_dir / "music_index.json"
        _music_index = MusicIndex(cache_file)
    return _music_index


def ensure_index_built(music_roots: List[str], cache_dir: Path, force_rebuild: bool = False) -> int:
    """Ensure the music index is built and ready."""
    index = get_music_index(cache_dir)
    if not index.loaded or force_rebuild:
        return index.build_index(music_roots, force_rebuild)
    return len(index.index)


def find_track_metadata(title: str, artist: str, cache_dir: Path) -> Tuple[Optional[float], Optional[str]]:
    """Find BPM and duration for a track using the index."""
    index = get_music_index(cache_dir)
    
    if not index.loaded:
        return None, None
    
    match = index.find_match(title, artist)
    
    if match:
        return match.get('bpm'), match.get('duration')
    
    return None, None
