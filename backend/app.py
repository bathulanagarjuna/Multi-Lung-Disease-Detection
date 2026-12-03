"""Multi-Lung Disease Detection - Flask application entry point.

Run:  python backend/app.py        (start_project.bat does this for you on Windows)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

import config  # noqa: E402
from routes.api import api  # noqa: E402
from services import db  # noqa: E402


def create_app(engine=None, load_engine: bool = True) -> Flask:
    """Application factory. `engine` can be injected (used by the automated tests only)."""
    app = Flask(__name__, static_folder=str(config.FRONTEND_DIR / "assets"), static_url_path="/assets")
    app.config["MAX_CONTENT_LENGTH"] = (config.MAX_UPLOAD_MB + 1) * 1024 * 1024
    db.init_db()

    app.config["ENGINE"] = engine
    app.config["ENGINE_ERROR"] = None
    if engine is None and load_engine:
        from services.engine import EngineUnavailable, TorchEngine
        try:
            app.config["ENGINE"] = TorchEngine(config.MODEL_PATH, config.CLASSES)
        except EngineUnavailable as exc:
            app.config["ENGINE_ERROR"] = str(exc)
    app.register_blueprint(api)

    @app.get("/")
    def index():
        resp = send_from_directory(config.FRONTEND_DIR, "index.html")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @app.after_request
    def headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        if request.path.startswith("/api/") and "Cache-Control" not in resp.headers:
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(413)
    def too_large(_e):
        return jsonify({"error": f"Image must be smaller than {config.MAX_UPLOAD_MB} MB."}), 413

    @app.errorhandler(404)
    def not_found(_e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found."}), 404
        return "Not found", 404

    @app.errorhandler(405)
    def bad_method(_e):
        return jsonify({"error": "Method not allowed."}), 405

    @app.errorhandler(500)
    def server_error(_e):
        return jsonify({"error": "Internal server error."}), 500

    return app


def main() -> None:
    app = create_app()
    engine = app.config["ENGINE"]
    print("=" * 62)
    print(" MULTI-LUNG DISEASE DETECTION  -  AI-Powered CT Scan Analysis")
    print("=" * 62)
    if engine:
        info = engine.info()
        print(f" Model   : {info['name']} ({info['checkpoint']}) on {info['device']}")
    else:
        print(" Model   : NOT LOADED")
        print("           " + str(app.config["ENGINE_ERROR"]).replace("\n", "\n           "))
        print("           The website will open, but analysis is disabled until this is fixed.")
    print(f" Data    : {config.DATA_DIR}")
    print(f" Open    : http://{config.HOST}:{config.PORT}")
    print(" Stop    : press Ctrl+C")
    print("=" * 62)
    app.run(host=config.HOST, port=config.PORT, debug=False, threaded=True)


if __name__ == "__main__":
    main()
