from flask import Blueprint, render_template, request, session, redirect, url_for, flash, Response, current_app, jsonify
from app.auth import (
    is_authenticated, has_oauth_config, has_token_config,
    start_oauth, complete_oauth, login_with_token, logout, get_api_session,
)
from app.discogs_api import fetch_collection, fetch_release_detail, extract_release_info
from app.labels import generate_labels_pdf
from app.label_templates import list_templates
from app.metadata import (
    get_release_metadata, save_release_metadata,
    get_all_edited_release_ids, merge_metadata_into_tracklist,
)
from app.credentials import save_credentials, load_credentials, clear_credentials
from app.music_index import ensure_index_built, find_track_metadata, get_music_index
from pathlib import Path

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    if is_authenticated():
        return redirect(url_for("main.collection"))

    # Auto-login from saved credentials
    saved = load_credentials()
    if saved:
        login_with_token(saved["token"], saved["username"])
        return redirect(url_for("main.collection"))

    return render_template("login.html", has_oauth=has_oauth_config(), has_token=has_token_config())


@bp.route("/login/oauth")
def login_oauth():
    if not has_oauth_config():
        flash("OAuth not configured. Use token login instead.", "error")
        return redirect(url_for("main.index"))
    return start_oauth()


@bp.route("/callback")
def oauth_callback():
    return complete_oauth()


@bp.route("/login/token", methods=["POST"])
def login_token():
    token = request.form.get("token", "").strip()
    username = request.form.get("username", "").strip()
    if not token or not username:
        flash("Token and username are required.", "error")
        return redirect(url_for("main.index"))

    # Validate credentials before saving to session
    import requests as req
    try:
        resp = req.get(
            "https://api.discogs.com/oauth/identity",
            headers={
                "User-Agent": current_app.config["DISCOGS_USER_AGENT"],
                "Authorization": f"Discogs token={token}",
            },
            timeout=10,
        )
        if resp.status_code == 401:
            flash("Invalid token. Check that you copied it correctly from Discogs.", "error")
            return redirect(url_for("main.index"))
        if resp.status_code != 200:
            flash(f"Could not verify your credentials (Discogs returned {resp.status_code}). Try again.", "error")
            return redirect(url_for("main.index"))

        identity = resp.json()
        real_username = identity.get("username", "")

        if real_username.lower() != username.lower():
            flash(
                f"The token belongs to \"{real_username}\", not \"{username}\". "
                f"Try logging in as \"{real_username}\" instead.",
                "error",
            )
            return redirect(url_for("main.index"))

    except Exception:
        flash("Could not connect to Discogs. Check your internet connection and try again.", "error")
        return redirect(url_for("main.index"))

    login_with_token(token, real_username)

    # Save credentials if "remember me" was checked
    if request.form.get("remember"):
        save_credentials(real_username, token)

    return redirect(url_for("main.collection"))


@bp.route("/logout")
def do_logout():
    clear_credentials()
    logout()
    return redirect(url_for("main.index"))


@bp.route("/collection")
def collection():
    if not is_authenticated():
        return redirect(url_for("main.index"))

    api = get_api_session()
    username = session["discogs_username"]
    releases = fetch_collection(api, username)

    # Sort: by artist, or label if Various
    def sort_key(r):
        a = (r["artist"] or "").lower()
        if a in ("various", "various artists", "unknown", "unknown artist", ""):
            return (r.get("label") or "").lower()
        return a

    releases.sort(key=sort_key)
    session["_collection_cache"] = releases

    # Build music index if configured
    music_roots = current_app.config.get("MUSIC_ROOTS", [])
    index_status = {"ready": False, "count": 0}
    if music_roots:
        try:
            cache_dir = Path(current_app.config["CACHE_DIR"])
            count = ensure_index_built(music_roots, cache_dir)
            index_status = {"ready": True, "count": count}
        except Exception as e:
            print(f"[INDEX] Error building index: {e}")

    return render_template(
        "collection.html",
        releases=releases,
        username=username,
        templates=list_templates(),
        edited_ids=get_all_edited_release_ids(),
        index_status=index_status,
    )


@bp.route("/generate", methods=["POST"])
def generate():
    if not is_authenticated():
        return redirect(url_for("main.index"))

    selected_ids = request.form.getlist("release_ids")
    template_id = request.form.get("template_id", "presta_94207")
    filename = request.form.get("filename", "").strip()

    if not selected_ids:
        flash("Select at least one release.", "error")
        return redirect(url_for("main.collection"))

    # Sanitize filename
    if not filename:
        filename = f"labels_{template_id}"
    # Remove anything that's not alphanumeric, dash, underscore, or space
    import re
    filename = re.sub(r'[^\w\s\-]', '', filename).strip()
    if not filename:
        filename = "labels"

    api = get_api_session()

    # Fetch full details for selected releases
    label_data = []
    for rid in selected_ids:
        detail = fetch_release_detail(api, rid)
        info = extract_release_info(detail)
        info["tracklist"] = merge_metadata_into_tracklist(rid, info["tracklist"])
        label_data.append(info)

    # Sort same as collection view
    def sort_key(r):
        a = (r["artist"] or "").lower()
        if a in ("various", "various artists", "unknown", "unknown artist", ""):
            return (r.get("label") or "").lower()
        return a

    label_data.sort(key=sort_key)

    pdf_bytes = generate_labels_pdf(label_data, template_id)

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}.pdf"},
    )


@bp.route("/api/release/<release_id>/tracks")
def api_get_tracks(release_id):
    """Return tracklist with any saved metadata merged in."""
    if not is_authenticated():
        return jsonify({"error": "Not authenticated"}), 401

    api = get_api_session()
    detail = fetch_release_detail(api, release_id)
    info = extract_release_info(detail)
    info["tracklist"] = merge_metadata_into_tracklist(release_id, info["tracklist"])
    return jsonify(info)


@bp.route("/api/release/<release_id>/tracks", methods=["POST"])
def api_save_tracks(release_id):
    """Save user-edited BPM and rating for tracks."""
    if not is_authenticated():
        return jsonify({"error": "Not authenticated"}), 401

    data = request.get_json()
    if not data or "tracks" not in data:
        return jsonify({"error": "Missing tracks data"}), 400

    save_release_metadata(release_id, data["tracks"])
    return jsonify({"ok": True})


@bp.route("/api/track/autofill", methods=["POST"])
def api_autofill_track():
    """Auto-fill BPM and duration from local audio files."""
    if not is_authenticated():
        return jsonify({"error": "Not authenticated"}), 401

    data = request.get_json()
    if not data or "title" not in data:
        return jsonify({"error": "Missing title"}), 400

    title = data.get("title", "")
    artist = data.get("artist", "")
    music_roots = current_app.config.get("MUSIC_ROOTS", [])

    if not music_roots:
        return jsonify({"error": "No music library configured. Set MUSIC_ROOTS in .env"}), 400

    cache_dir = Path(current_app.config["CACHE_DIR"])
    
    # Ensure index is built
    try:
        ensure_index_built(music_roots, cache_dir)
    except Exception as e:
        return jsonify({"error": f"Failed to build index: {str(e)}"}), 500
    
    bpm, duration = find_track_metadata(title, artist, cache_dir)

    return jsonify({
        "ok": True,
        "bpm": bpm,
        "duration": duration,
        "found": bpm is not None or duration is not None
    })


@bp.route("/api/music-index/rebuild", methods=["POST"])
def api_rebuild_index():
    """Rebuild the music library index."""
    if not is_authenticated():
        return jsonify({"error": "Not authenticated"}), 401

    music_roots = current_app.config.get("MUSIC_ROOTS", [])
    if not music_roots:
        return jsonify({"error": "No music library configured"}), 400

    cache_dir = Path(current_app.config["CACHE_DIR"])
    
    try:
        count = ensure_index_built(music_roots, cache_dir, force_rebuild=True)
        return jsonify({"ok": True, "count": count})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@bp.route("/api/release/<release_id>/autofill-all", methods=["POST"])
def api_autofill_release(release_id):
    """Auto-fill BPM for all tracks in a release."""
    if not is_authenticated():
        return jsonify({"error": "Not authenticated"}), 401

    music_roots = current_app.config.get("MUSIC_ROOTS", [])
    if not music_roots:
        return jsonify({"error": "No music library configured"}), 400

    cache_dir = Path(current_app.config["CACHE_DIR"])
    
    # Ensure index is built
    try:
        ensure_index_built(music_roots, cache_dir)
    except Exception as e:
        return jsonify({"error": f"Failed to build index: {str(e)}"}), 500
    
    # Get release details
    api = get_api_session()
    detail = fetch_release_detail(api, release_id)
    info = extract_release_info(detail)
    
    # Get existing metadata
    existing = get_release_metadata(release_id)
    
    # Auto-fill each track
    tracks = {}
    filled = 0
    
    for idx, track in enumerate(info["tracklist"]):
        track_key = str(idx)
        
        # Get existing data for this track
        existing_track = existing.get(track_key, {})
        
        # Skip if BPM already exists
        if existing_track.get("bpm"):
            tracks[track_key] = existing_track
            continue
        
        # Try to find match
        title = track["title"]
        artist = track["artist"] or info["artist"]
        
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
        elif existing_track:
            tracks[track_key] = existing_track
    
    # Save the updated metadata
    if tracks:
        save_release_metadata(release_id, tracks)
    
    return jsonify({
        "ok": True,
        "filled": filled,
        "total": len(info["tracklist"])
    })


@bp.route("/api/collection/stats")
def api_collection_stats():
    """Get statistics about BPM and duration coverage in the collection."""
    if not is_authenticated():
        return jsonify({"error": "Not authenticated"}), 401

    api = get_api_session()
    username = session["discogs_username"]
    
    # Use cached collection if available
    releases = session.get("_collection_cache")
    if not releases:
        releases = fetch_collection(api, username)
    
    total_tracks = 0
    tracks_with_bpm = 0
    tracks_with_duration = 0
    
    for release in releases:
        release_id = release["release_id"]
        
        # Get release details
        try:
            detail = fetch_release_detail(api, release_id)
            info = extract_release_info(detail)
            tracklist = info["tracklist"]
            
            # Get metadata
            metadata = get_release_metadata(release_id)
            merged = merge_metadata_into_tracklist(release_id, tracklist)
            
            for track in merged:
                total_tracks += 1
                if track.get("bpm"):
                    tracks_with_bpm += 1
                if track.get("duration"):
                    tracks_with_duration += 1
        except Exception:
            continue
    
    return jsonify({
        "ok": True,
        "total_tracks": total_tracks,
        "tracks_with_bpm": tracks_with_bpm,
        "tracks_with_duration": tracks_with_duration,
        "bpm_percentage": round(tracks_with_bpm / total_tracks * 100, 1) if total_tracks > 0 else 0,
        "duration_percentage": round(tracks_with_duration / total_tracks * 100, 1) if total_tracks > 0 else 0
    })
