"""
Discogs OAuth 1.0a authentication flow.
Falls back to personal token auth if OAuth keys aren't configured.
"""

import requests
from flask import current_app, session, redirect, url_for, request
from requests_oauthlib import OAuth1Session

DISCOGS_REQUEST_TOKEN_URL = "https://api.discogs.com/oauth/request_token"
DISCOGS_AUTHORIZE_URL = "https://www.discogs.com/oauth/authorize"
DISCOGS_ACCESS_TOKEN_URL = "https://api.discogs.com/oauth/access_token"
DISCOGS_IDENTITY_URL = "https://api.discogs.com/oauth/identity"


def has_oauth_config() -> bool:
    return bool(
        current_app.config.get("DISCOGS_CONSUMER_KEY")
        and current_app.config.get("DISCOGS_CONSUMER_SECRET")
    )


def has_token_config() -> bool:
    return bool(
        current_app.config.get("DISCOGS_TOKEN")
        and current_app.config.get("DISCOGS_USERNAME")
    )


def is_authenticated() -> bool:
    return bool(session.get("discogs_username"))


def get_session_headers() -> dict:
    """Build request headers for Discogs API calls using current auth."""
    user_agent = current_app.config["DISCOGS_USER_AGENT"]
    headers = {"User-Agent": user_agent, "Accept": "application/vnd.discogs.v2+json"}

    if session.get("oauth_token"):
        # OAuth — we'll use OAuth1Session in the caller
        pass
    elif session.get("personal_token"):
        headers["Authorization"] = f"Discogs token={session['personal_token']}"

    return headers


def get_api_session() -> requests.Session:
    """Return a requests.Session configured for the current user's auth."""
    user_agent = current_app.config["DISCOGS_USER_AGENT"]

    if session.get("oauth_token") and session.get("oauth_token_secret"):
        oauth = OAuth1Session(
            current_app.config["DISCOGS_CONSUMER_KEY"],
            client_secret=current_app.config["DISCOGS_CONSUMER_SECRET"],
            resource_owner_key=session["oauth_token"],
            resource_owner_secret=session["oauth_token_secret"],
        )
        oauth.headers.update({
            "User-Agent": user_agent,
            "Accept": "application/vnd.discogs.v2+json",
        })
        return oauth

    # Fallback: personal token
    s = requests.Session()
    s.headers.update({
        "User-Agent": user_agent,
        "Authorization": f"Discogs token={session.get('personal_token', '')}",
        "Accept": "application/vnd.discogs.v2+json",
    })
    return s


def start_oauth():
    """Begin OAuth 1.0a flow — redirect user to Discogs."""
    oauth = OAuth1Session(
        current_app.config["DISCOGS_CONSUMER_KEY"],
        client_secret=current_app.config["DISCOGS_CONSUMER_SECRET"],
        callback_uri=url_for("main.oauth_callback", _external=True),
    )
    oauth.headers["User-Agent"] = current_app.config["DISCOGS_USER_AGENT"]

    fetch_response = oauth.fetch_request_token(DISCOGS_REQUEST_TOKEN_URL)
    session["oauth_request_token"] = fetch_response["oauth_token"]
    session["oauth_request_token_secret"] = fetch_response["oauth_token_secret"]

    authorization_url = oauth.authorization_url(DISCOGS_AUTHORIZE_URL)
    return redirect(authorization_url)


def complete_oauth():
    """Handle OAuth callback — exchange for access token."""
    oauth = OAuth1Session(
        current_app.config["DISCOGS_CONSUMER_KEY"],
        client_secret=current_app.config["DISCOGS_CONSUMER_SECRET"],
        resource_owner_key=session["oauth_request_token"],
        resource_owner_secret=session["oauth_request_token_secret"],
    )
    oauth.headers["User-Agent"] = current_app.config["DISCOGS_USER_AGENT"]
    oauth.parse_authorization_response(request.url)

    tokens = oauth.fetch_access_token(DISCOGS_ACCESS_TOKEN_URL)
    session["oauth_token"] = tokens["oauth_token"]
    session["oauth_token_secret"] = tokens["oauth_token_secret"]

    # Clean up request tokens
    session.pop("oauth_request_token", None)
    session.pop("oauth_request_token_secret", None)

    # Fetch identity
    oauth2 = OAuth1Session(
        current_app.config["DISCOGS_CONSUMER_KEY"],
        client_secret=current_app.config["DISCOGS_CONSUMER_SECRET"],
        resource_owner_key=session["oauth_token"],
        resource_owner_secret=session["oauth_token_secret"],
    )
    oauth2.headers["User-Agent"] = current_app.config["DISCOGS_USER_AGENT"]
    identity = oauth2.get(DISCOGS_IDENTITY_URL).json()
    session["discogs_username"] = identity.get("username", "")

    return redirect(url_for("main.collection"))


def login_with_token(token: str, username: str):
    """Authenticate using a personal access token."""
    session["personal_token"] = token
    session["discogs_username"] = username


def logout():
    session.clear()
