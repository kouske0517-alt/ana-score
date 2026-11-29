from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"


@lru_cache(maxsize=1)
def rules() -> dict:
    with open(CONFIG_DIR / "rules.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)
