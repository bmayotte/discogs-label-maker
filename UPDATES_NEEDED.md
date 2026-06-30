# Updates Needed for Collection Stats and Bulk Auto-fill

## Stop the Flask server first (Ctrl+C), then apply these changes:

### 1. Add stats JavaScript to collection.html

In `app/templates/collection.html`, add this line in the `{% block content %}` section, right before the closing `</form>` tag:

```html
<script src="{{ url_for('static', filename='collection_stats.js') }}"></script>
```

### 2. Update the bulk auto-fill function

In `app/templates/collection.html`, find the bulk auto-fill alert at the end and change it to:

```javascript
alert(`Bulk auto-fill complete!\n\nFilled ${totalFilled} BPM values across ${totalTracks} tracks in ${selectedReleases.length} release(s).`);

// Reload stats after bulk operation
if (window.reloadCollectionStats) {
    window.reloadCollectionStats();
}
```

### 3. The stats display HTML is already added

The stats display section should already be in the collection header:

```html
<div id="stats-display" style="margin-top: 0.5rem; font-size: 0.9rem; color: var(--text-muted);">
    <span id="stats-loading">Loading collection stats...</span>
    <span id="stats-content" style="display: none;">
        <span style="color: var(--accent);">📊</span> 
        BPM: <span id="stats-bpm">-</span> | 
        Duration: <span id="stats-duration">-</span>
    </span>
</div>
```

## What you get:

1. **Bulk Auto-fill Button**: Select multiple releases and click "🎵 Bulk Auto-fill" to automatically fill BPM for all tracks
2. **Stats Display**: Shows how many tracks have BPM and duration data (e.g., "BPM: 450/1000 (45%)")
3. **Fast Matching**: Uses the indexed music library for instant lookups
4. **Duration Preserved**: Auto-fill only fills missing BPM, keeps existing Discogs duration data

## After making changes:

Restart the server with `launch.bat`
