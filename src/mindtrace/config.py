"""Small helpers to locate the repo and load YAML configs."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "configs"


@lru_cache(maxsize=None)
def load_config(name: str) -> dict[str, Any]:
    """Load configs/<name>.yaml as a dict."""
    path = CONFIG_DIR / f"{name}.yaml"
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def resolve(path: str | Path) -> Path:
    """Resolve a path relative to the repo root."""
    p = Path(path)
    return p if p.is_absolute() else REPO_ROOT / p


_ENV_LOADED = False


def load_env() -> None:
    """Load <repo>/.env once (python-dotenv). Real environment variables win over the file.

    Empty values (e.g. `ANTHROPIC_API_KEY=`) are removed again, so a blank placeholder never
    shadows another credential source such as an `ant auth login` profile.
    """
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    import os

    try:
        from dotenv import dotenv_values
    except ImportError:
        return
    for key, value in dotenv_values(REPO_ROOT / ".env").items():
        if key in os.environ:
            continue
        if value:
            os.environ[key] = value
