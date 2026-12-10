"""Technical Interview Practice Coach (P08) package."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def load_project_env(env_path: Optional[Path] = None) -> None:
    """Load key=value pairs from `.env` without overwriting existing env vars."""
    target = env_path if env_path is not None else Path(__file__).resolve().parent.parent / ".env"
    if not target.exists():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        for raw_line in target.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
        return
    load_dotenv(dotenv_path=target, override=False)
