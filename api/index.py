"""Vercel entrypoint: the FastAPI app, with the workspace packages and content on the path.

Vercel installs dependencies from pyproject.toml + uv.lock. The sys.path lines make the
workspace packages importable even if the installer skips path/workspace members, and
CONTENT_DIR points at the bundled `content/` instead of a path relative to site-packages.
"""

from __future__ import annotations

import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
for pkg in ("brain", "server", "runner"):
    src = str(ROOT / "packages" / pkg / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
os.environ.setdefault("CONTENT_DIR", str(ROOT / "content"))

from server.main import app  # noqa: E402

__all__ = ["app"]
