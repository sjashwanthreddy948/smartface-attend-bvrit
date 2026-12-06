"""Root Vercel Python Serverless entrypoint serving the FastAPI backend."""

from pathlib import Path
import sys

BACKEND_ROOT = str(Path(__file__).resolve().parents[1] / "backend")
if BACKEND_ROOT not in sys.path:
    sys.path.insert(0, BACKEND_ROOT)

from app.main import app  # noqa: E402

__all__ = ["app"]
