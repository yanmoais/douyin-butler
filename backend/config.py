"""Centralized, open-source-safe configuration loader for Douyin Butler.

All user-specific paths and API settings come from environment variables,
an optional gitignored `.env` file, or local runtime settings JSON.
No personal paths, credentials, or device profiles are hardcoded here.
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"


def _load_dotenv() -> None:
    """Minimal zero-dependency .env parser (never overwrites existing env vars)."""
    env_file = BASE_DIR / ".env"
    if not env_file.is_file():
        return
    try:
        for raw_line in env_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                val = val[1:-1]
            if key and key not in os.environ:
                os.environ[key] = val
    except Exception:
        pass


_load_dotenv()


def _resolve_path(env_key: str, default: Path) -> Path:
    raw = os.environ.get(env_key, "").strip()
    if not raw:
        return default
    return Path(raw).expanduser().resolve()


HOST = os.environ.get("DOUYIN_BUTLER_HOST", "127.0.0.1").strip() or "127.0.0.1"
PORT = int(os.environ.get("DOUYIN_BUTLER_PORT", "8787").strip() or "8787")

DATA_DIR = _resolve_path("DOUYIN_BUTLER_DATA_DIR", BASE_DIR / "data")
NOTES_DIR = _resolve_path("DOUYIN_BUTLER_NOTES_DIR", DATA_DIR / "notes")
DB_PATH = _resolve_path("DOUYIN_BUTLER_DB_PATH", DATA_DIR / "douyin_butler.db")
MEDIA_DIR = _resolve_path("DOUYIN_BUTLER_MEDIA_DIR", DATA_DIR / "media")
FALLBACK_MEDIA_DIR = DATA_DIR / "media_cache"
THUMB_CACHE_DIR = DATA_DIR / "thumb_cache"
PROFILE_DIR = _resolve_path("DOUYIN_BUTLER_PROFILE_DIR", DATA_DIR / "chrome-profile")
SETTINGS_FILE = _resolve_path("DOUYIN_BUTLER_SETTINGS_FILE", DATA_DIR / "settings.json")

# Browser channel: "auto" (detect Chrome -> Edge -> bundled Chromium), "chrome", "msedge", or "chromium"
BROWSER_CHANNEL = os.environ.get("DOUYIN_BUTLER_BROWSER_CHANNEL", "auto").strip().lower() or "auto"

# Optional mountpoint guard for external/NAS media directories
MEDIA_MOUNT_CHECK = os.environ.get("DOUYIN_BUTLER_MEDIA_MOUNT_ROOT", "").strip()


_MOUNT_CACHE_LOCK = threading.Lock()
_MOUNT_CACHE_VAL: bool | None = None
_MOUNT_CACHE_TS: float = 0.0
_ACTIVE_DIR_INITIALIZED: set[str] = set()
_MOUNT_CACHE_TTL_SEC = 15.0


def is_media_storage_mounted(force_refresh: bool = False) -> bool:
    """Return True if MEDIA_DIR is ready for read/write (cached for 15s to avoid SMB syscall storms)."""
    global _MOUNT_CACHE_VAL, _MOUNT_CACHE_TS
    now = time.monotonic()
    if not force_refresh and _MOUNT_CACHE_VAL is not None and (now - _MOUNT_CACHE_TS) < _MOUNT_CACHE_TTL_SEC:
        return _MOUNT_CACHE_VAL

    mounted = False
    try:
        if MEDIA_MOUNT_CHECK:
            mount_root = Path(MEDIA_MOUNT_CHECK).expanduser().resolve()
            if MEDIA_DIR == mount_root or mount_root in MEDIA_DIR.parents:
                mounted = os.path.ismount(str(mount_root))
            else:
                mounted = MEDIA_DIR.parent.exists() or DATA_DIR.exists()
        else:
            parts = MEDIA_DIR.parts
            if len(parts) >= 3 and parts[1] == "Volumes":
                vol_root = Path("/") / parts[1] / parts[2]
                mounted = os.path.ismount(str(vol_root))
            else:
                mounted = MEDIA_DIR.parent.exists() or DATA_DIR.exists()
    except Exception:
        mounted = False

    with _MOUNT_CACHE_LOCK:
        _MOUNT_CACHE_VAL = mounted
        _MOUNT_CACHE_TS = now
    return mounted


def active_media_dir() -> Path:
    """Return MEDIA_DIR when mounted/available, otherwise fall back cleanly to local DATA_DIR."""
    target = MEDIA_DIR if is_media_storage_mounted() else FALLBACK_MEDIA_DIR
    key = str(target)
    if key not in _ACTIVE_DIR_INITIALIZED:
        target.mkdir(parents=True, exist_ok=True)
        _ACTIVE_DIR_INITIALIZED.add(key)
    return target
