"""Locate bundled resources, both in development and inside the PyInstaller .app."""

from __future__ import annotations

import os
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def project_root() -> Path:
    """Repository root in development; the bundle's resource folder when frozen."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return PACKAGE_DIR.parent.parent


def models_dir() -> Path:
    env = os.environ.get("LISMOI_MODELS_DIR")
    if env:
        return Path(env)
    return project_root() / "models"


def catalog_path() -> Path:
    return PACKAGE_DIR / "voices.json"


def resource(name: str) -> Path:
    """A file shipped inside the lis_moi package (icon, etc.)."""
    return PACKAGE_DIR / "resources" / name
