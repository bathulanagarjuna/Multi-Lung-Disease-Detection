"""TEST/UI-DEVELOPMENT ONLY: starts the web app with the stub engine (outputs are NOT predictions).
   Usage: python backend/tests/run_test_server.py [port]   (uses a temporary data folder)"""
import os, sys, tempfile
from pathlib import Path
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="lung_ui_"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from app import create_app            # noqa: E402
from stub_engine import StubEngine    # noqa: E402
if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5055
    create_app(engine=StubEngine()).run(host="127.0.0.1", port=port, threaded=True)
