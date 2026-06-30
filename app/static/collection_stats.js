// Collection statistics loader
(function() {
    // Load Collection Stats
    async function loadStats() {
        const statsLoading = document.getElementById('stats-loading');
        const statsContent = document.getElementById('stats-content');
        const statsBpm = document.getElementById('stats-bpm');
        const statsDuration = document.getElementById('stats-duration');

        if (!statsLoading) return; // Stats not enabled

        try {
            const response = await fetch('/api/collection/stats');
            const data = await response.json();

            if (data.ok) {
                statsBpm.textContent = `${data.tracks_with_bpm}/${data.total_tracks} (${data.bpm_percentage}%)`;
                statsDuration.textContent = `${data.tracks_with_duration}/${data.total_tracks} (${data.duration_percentage}%)`;
                statsLoading.style.display = 'none';
                statsContent.style.display = 'inline';
            }
        } catch (err) {
            console.error('Failed to load stats:', err);
            statsLoading.textContent = 'Stats unavailable';
        }
    }

    // Load stats when page loads
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', loadStats);
    } else {
        loadStats();
    }

    // Expose reload function globally
    window.reloadCollectionStats = loadStats;
})();
