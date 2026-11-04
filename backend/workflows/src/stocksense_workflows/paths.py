"""Repository paths shared by the workflow activities."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PRODUCTION_PATH = REPO_ROOT / "replay" / "models" / "production.json"
REPORTS_DIR = REPO_ROOT / "replay" / "reports"
