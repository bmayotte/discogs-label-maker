import os
from app import create_app

app = create_app()

if __name__ == "__main__":
    # Use PORT for production (Render) or FLASK_PORT for local development
    port = int(os.environ.get("PORT", os.environ.get("FLASK_PORT", 5151)))
    # Bind to 0.0.0.0 for production deployment
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    debug = not bool(os.environ.get("PORT"))  # Disable debug in production
    app.run(host=host, debug=debug, port=port)
