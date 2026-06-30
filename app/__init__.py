from flask import Flask, render_template_string
from config import Config
import os

ERROR_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Something went wrong</title>
<style>
body { font-family: -apple-system, sans-serif; background: #0f0f0f; color: #e8e8e8; display: flex; justify-content: center; align-items: center; min-height: 100vh; }
.box { text-align: center; max-width: 480px; padding: 2rem; }
h1 { font-size: 1.5rem; margin-bottom: 1rem; }
p { color: #888; margin-bottom: 1.5rem; }
a { color: #4ecdc4; text-decoration: none; padding: 0.5rem 1.5rem; border: 1px solid #4ecdc4; border-radius: 6px; }
a:hover { background: rgba(78,205,196,0.1); }
</style></head>
<body><div class="box">
<h1>Something went wrong</h1>
<p>{{ message }}</p>
<a href="/">Back to Home</a>
</div></body></html>
"""


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(app.config["OUTPUT_DIR"], exist_ok=True)
    os.makedirs(app.config["CACHE_DIR"], exist_ok=True)

    from app.routes import bp
    app.register_blueprint(bp)

    @app.errorhandler(Exception)
    def handle_error(e):
        msg = str(e)
        if "404" in msg and "User" in msg:
            msg = "That Discogs username wasn't found. Double-check your username and try again."
        elif "401" in msg:
            msg = "Your Discogs token was rejected. Make sure it's correct."
        elif "429" in msg:
            msg = "Discogs is rate-limiting requests. Wait a minute and try again."
        else:
            msg = "Something unexpected happened. Try going back and giving it another shot."
        return render_template_string(ERROR_PAGE, message=msg), 500

    return app
