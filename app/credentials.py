"""
Local credential storage for "Remember me" functionality.
Saves username + token to a JSON file in the output directory.
"""

import json
from pathlib import Path
from flask import current_app


def _cred_path() -> Path:
    return Path(current_app.config["OUTPUT_DIR"]) / ".saved_credentials.json"


def save_credentials(username: str, token: str):
    data = {"username": username, "token": token}
    _cred_path().write_text(json.dumps(data), encoding="utf-8")


def load_credentials() -> dict | None:
    """Return {"username": ..., "token": ...} or None."""
    p = _cred_path()
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("username") and data.get("token"):
            return data
    except Exception:
        pass
    return None


def clear_credentials():
    p = _cred_path()
    if p.exists():
        p.unlink()
