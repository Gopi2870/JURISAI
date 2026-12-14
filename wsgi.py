"""Production WSGI entrypoint for Gunicorn (Linux) and Waitress (Windows)."""

import os

from app import create_app


application = create_app(os.getenv("FLASK_ENV") or os.getenv("APP_ENV") or None)
app = application


def serve_waitress(host: str = "0.0.0.0", port: int | None = None, threads: int = 8) -> None:
    """Run JURISAI via Waitress WSGI server (cross-platform / Windows friendly)."""
    from waitress import serve

    listen_port = int(port or os.getenv("PORT", "5000"))
    serve(application, host=host, port=listen_port, threads=threads)


if __name__ == "__main__":
    serve_waitress()
