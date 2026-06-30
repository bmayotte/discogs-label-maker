# Duration Fixes - Make Duration Editable and Auto-fillable

## STOP THE FLASK SERVER FIRST (Ctrl+C)

Then apply these changes:

---

## 1. app/metadata.py

### Change line ~35 (in `get_all_edited_release_ids`):
```python
# OLD:
return {rid for rid, tracks in data.items() if any(
    (t.get("bpm") or "").strip() or (t.get("rating") or "").strip() or (t.get("notes") or "").strip()
    for t in tracks.values()
)}

# NEW:
return {rid for rid, tracks in data.items() if any(
    (t.get("bpm") or "").strip() or (t.get("rating") or "").strip() or (t.get("notes") or "").strip() or (t.get("duration") or "").strip()
    for t in tracks.values()
)}
```

### Change line ~45 (in `merge_metadata_into_tracklist`):
```python
# Add this after the notes line:
        if saved.get("duration"):
            track["duration"] = saved["duration"]
```

Full function should look like:
```python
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
```

---

## 2. app/templates/collection.html

### Change line ~492 (make duration editable):
```javascript
// OLD:
<td class="te-dur">${t.duration || '—'}</td>

// NEW:
<td><input type="text" class="te-input te-duration" data-idx="${i}" value="${t.duration || ''}" placeholder="MM:SS"></td>
```

### Change line ~520 (save duration in saveModal function):

Add this after the rating forEach block:
```javascript
modalTracks.querySelectorAll('.te-duration').forEach(input => {
    const idx = input.dataset.idx;
    if (!tracks[idx]) tracks[idx] = {};
    tracks[idx].duration = input.value.trim();
});
```

Full saveModal function should include:
```javascript
function saveModal() {
    if (!modalReleaseId) return;
    const tracks = {};
    modalTracks.querySelectorAll('.te-bpm').forEach(input => {
        const idx = input.dataset.idx;
        if (!tracks[idx]) tracks[idx] = {};
        tracks[idx].bpm = input.value.trim();
    });
    modalTracks.querySelectorAll('.te-rating').forEach(input => {
        const idx = input.dataset.idx;
        if (!tracks[idx]) tracks[idx] = {};
        tracks[idx].rating = input.value.trim();
    });
    modalTracks.querySelectorAll('.te-duration').forEach(input => {
        const idx = input.dataset.idx;
        if (!tracks[idx]) tracks[idx] = {};
        tracks[idx].duration = input.value.trim();
    });
    modalTracks.querySelectorAll('.te-note').forEach(input => {
        const idx = input.dataset.idx;
        if (!tracks[idx]) tracks[idx] = {};
        tracks[idx].notes = input.value.trim();
    });
    // ... rest of save logic
}
```

### Change line ~360 (auto-fill to include duration):

In the auto-fill click handler, change:
```javascript
// OLD:
if (data.found) {
    const bpmInput = row.querySelector('.te-bpm');
    // Only fill BPM if empty
    if (bpmInput && data.bpm && !bpmInput.value) {
        bpmInput.value = data.bpm;
        filled++;
    }
}

// NEW:
if (data.found) {
    const bpmInput = row.querySelector('.te-bpm');
    const durationInput = row.querySelector('.te-duration');
    
    // Fill BPM if empty
    if (bpmInput && data.bpm && !bpmInput.value) {
        bpmInput.value = data.bpm;
        filled++;
    }
    
    // Fill duration if empty and available
    if (durationInput && data.duration && !durationInput.value) {
        durationInput.value = data.duration;
    }
}
```

---

## 3. app/routes.py

### Change line ~180 (in api_autofill_release):

```python
# OLD:
if bpm:
    tracks[track_key] = {
        "bpm": str(bpm),
        "rating": existing_track.get("rating", ""),
        "notes": existing_track.get("notes", "")
    }
    filled += 1

# NEW:
bpm, duration = find_track_metadata(title, artist, cache_dir)

if bpm or duration:
    tracks[track_key] = {
        "bpm": str(bpm) if bpm else existing_track.get("bpm", ""),
        "duration": duration if duration else existing_track.get("duration", ""),
        "rating": existing_track.get("rating", ""),
        "notes": existing_track.get("notes", "")
    }
    if bpm:
        filled += 1
```

---

## After making all changes:

1. Save all files
2. Restart with `launch.bat`
3. Duration will now be:
   - Editable in the track editor
   - Auto-filled from your music library
   - Saved with other metadata

The duration from your local files (like "D:\bmayo\Music\Arsenii\Arsenii Edits\01 - Zerrin Özer - Son Of The Sun-1.mp3") will now be extracted and filled in!
