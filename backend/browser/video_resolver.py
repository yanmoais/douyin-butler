"""Video stream URL resolution and local media caching.

Design guarantee:
- Clicking/prewarming videos NEVER launches a background headless Chrome unless the
  user is actively playing the current video AND its cached CDN URL expired (403/410)
  AND the single BrowserSessionManager lock is idle.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from backend.browser.manager import BrowserBusyError, browser_manager
from backend.browser.worker import DOUYIN_STREAM_HEADERS
from backend.config import THUMB_CACHE_DIR, active_media_dir
from backend.storage.db import get_conn, get_item, update_item_fields

_URL_CACHE_LOCK = threading.Lock()
_STREAM_URL_CACHE: dict[str, tuple[float, list[str]]] = {}
_URL_TTL_SECONDS = 25 * 60

_BG_CACHE_LOCK = threading.Lock()
_BG_CACHING: set[str] = set()
_BG_VIDEO_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="video-prewarm")


def get_cached_video_path(aweme_id: str) -> Path | None:
    mdir = active_media_dir()
    full = mdir / aweme_id / "video.mp4"
    if full.is_file() and full.stat().st_size > 50_000:
        return full
    return None


def invalidate_stream_url(aweme_id: str) -> None:
    with _URL_CACHE_LOCK:
        _STREAM_URL_CACHE.pop(aweme_id, None)


def resolve_video_urls(aweme_id: str, force_refresh: bool = False, allow_browser: bool = True) -> list[str]:
    """Return working Douyin CDN MP4 URLs: memory cache -> DB recent URL -> single-lock timed browser refresh."""
    now = time.time()
    if not force_refresh:
        with _URL_CACHE_LOCK:
            hit = _STREAM_URL_CACHE.get(aweme_id)
            if hit and (now - hit[0] < _URL_TTL_SECONDS) and hit[1]:
                return list(hit[1])
        it = get_item(aweme_id)
        if it:
            db_url = (it.get("stream_url") or "").strip()
            db_ts = int(it.get("stream_url_at") or 0)
            ttl = _URL_TTL_SECONDS if allow_browser else (3 * 3600)
            if db_url and (db_ts == 0 or (now - db_ts < ttl)):
                with _URL_CACHE_LOCK:
                    _STREAM_URL_CACHE[aweme_id] = (float(db_ts or now), [db_url])
                return [db_url]

    if not allow_browser:
        return []

    try:
        res = browser_manager.run_task(
            "resolve_video",
            {"aweme_id": aweme_id},
            timeout_sec=25,
            blocking=False,
        )
    except BrowserBusyError:
        # Never contend with an active login or sync session
        return []
    except Exception:
        return []

    urls = [u for u in (res.get("urls") or []) if isinstance(u, str) and u.startswith("http")]
    if urls:
        ts = time.time()
        with _URL_CACHE_LOCK:
            _STREAM_URL_CACHE[aweme_id] = (ts, list(urls))
        try:
            update_item_fields(aweme_id, {"stream_url": urls[0], "stream_url_at": int(ts)})
        except Exception:
            pass
    return urls


def stream_download_to_storage(aweme_id: str, urls: list[str]) -> str:
    """Download full MP4 in 64KB chunks directly to active media storage."""
    if not urls:
        return ""
    mdir = active_media_dir()
    out = mdir / aweme_id / "video.mp4"
    if out.is_file() and out.stat().st_size > 50_000:
        return f"{aweme_id}/video.mp4"

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".mp4.part")
    timeout = httpx.Timeout(connect=12.0, read=60.0, write=30.0, pool=12.0)
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for u in urls[:6]:
            try:
                written = 0
                with client.stream("GET", u, headers=DOUYIN_STREAM_HEADERS) as r:
                    if r.status_code not in (200, 206):
                        continue
                    with tmp.open("wb") as f:
                        for chunk in r.iter_bytes(chunk_size=65536):
                            if chunk:
                                f.write(chunk)
                                written += len(chunk)
                if written > 50_000:
                    tmp.replace(out)
                    rel = f"{aweme_id}/video.mp4"
                    update_item_fields(aweme_id, {"video_local": rel})
                    return rel
                tmp.unlink(missing_ok=True)
            except Exception:
                tmp.unlink(missing_ok=True)
                continue
    return ""


def schedule_background_cache(aweme_id: str, urls: list[str]) -> bool:
    """Deduplicated background MP4 caching (pure HTTP download, never spawns Chrome)."""
    if not urls or get_cached_video_path(aweme_id):
        return False
    with _BG_CACHE_LOCK:
        if aweme_id in _BG_CACHING:
            return False
        _BG_CACHING.add(aweme_id)

    def _job() -> None:
        try:
            stream_download_to_storage(aweme_id, urls)
        finally:
            with _BG_CACHE_LOCK:
                _BG_CACHING.discard(aweme_id)

    _BG_VIDEO_POOL.submit(_job)
    return True


def schedule_bulk_video_prewarm(limit: int = 12) -> int:
    """Queue bounded background MP4 downloads for recent uncached videos with stored stream URLs.
    Pure HTTP chunked downloads via a 2-worker pool; NEVER spawns headless Chrome."""
    scheduled = 0
    try:
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT aweme_id, stream_url
                FROM items
                WHERE media_type = 'video'
                  AND (video_local IS NULL OR video_local = '')
                  AND stream_url != ''
                ORDER BY synced_at DESC, rowid ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        for r in rows:
            aid = str(r["aweme_id"] or "")
            url = str(r["stream_url"] or "").strip()
            if aid and url and schedule_background_cache(aid, [url]):
                scheduled += 1
    except Exception:
        pass
    return scheduled


def check_prewarm_status(aweme_id: str) -> dict[str, bool]:
    """Read-only check whether local cache or fresh DB stream URL exists (never spawns Chrome)."""
    cached = bool(get_cached_video_path(aweme_id))
    has_fresh = bool(resolve_video_urls(aweme_id, force_refresh=False, allow_browser=False))
    return {"cached": cached, "has_fresh_url": has_fresh}


def ensure_video_cached(aweme_id: str) -> str:
    existing = get_cached_video_path(aweme_id)
    if existing:
        return f"{aweme_id}/video.mp4"
    urls = resolve_video_urls(aweme_id, force_refresh=False, allow_browser=True)
    if not urls:
        return ""
    return stream_download_to_storage(aweme_id, urls)


def _mirror_to_thumb_cache(rel_path: str, data: bytes) -> None:
    """Mirror small cover/slide/avatar images into fast local SSD thumb cache."""
    if not data or len(data) > 4 * 1024 * 1024:
        return
    try:
        dest = THUMB_CACHE_DIR / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    except Exception:
        pass


def download_media_asset(aweme_id: str, url: str, filename: str) -> str:
    """Download cover/slide/avatar image into active media directory + local SSD thumb cache."""
    if not url:
        return ""
    rel = f"{aweme_id}/{filename}"
    try:
        mdir = active_media_dir()
        folder = mdir / aweme_id
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / filename
        if dest.exists() and dest.stat().st_size > 1024:
            cache_dest = THUMB_CACHE_DIR / rel
            if not cache_dest.is_file():
                try:
                    _mirror_to_thumb_cache(rel, dest.read_bytes())
                except Exception:
                    pass
            return rel
        with httpx.Client(timeout=20, follow_redirects=True) as client:
            r = client.get(url, headers=DOUYIN_STREAM_HEADERS)
            if r.status_code == 200 and len(r.content) > 512:
                dest.write_bytes(r.content)
                _mirror_to_thumb_cache(rel, r.content)
                return rel
    except Exception:
        pass
    return ""
