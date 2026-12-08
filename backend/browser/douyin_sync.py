"""High-level Douyin account login, incremental sync, and single-URL import workflows."""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Any, Callable

import httpx

from backend.browser.manager import BrowserBusyError, BrowserCancelledError, browser_manager
from backend.browser.video_resolver import download_media_asset
from backend.browser.worker import DOUYIN_STREAM_HEADERS, _extract_video_urls_from_obj
from backend.llm.analyzer import analyze_item, heuristic_fallback
from backend.llm.decision import is_decision_triage_ready
from backend.llm.settings import is_analysis_configured
from backend.storage.db import (
    finish_sync_run,
    get_conn,
    item_exists,
    save_analysis,
    save_profile,
    start_sync_run,
    upsert_item,
)


def _persist_profile_payload(prof: dict[str, Any] | None, logged_in: bool) -> dict[str, Any]:
    if not logged_in:
        return save_profile({"logged_in": False})
    if not prof:
        return save_profile({"logged_in": True})
    avatar_local = ""
    if prof.get("avatar_url"):
        avatar_local = download_media_asset("_profile", prof["avatar_url"], "avatar.jpg")
    return save_profile(
        {
            "nickname": prof.get("nickname", ""),
            "unique_id": prof.get("unique_id", ""),
            "avatar_local": avatar_local,
            "following_count": prof.get("following_count", 0),
            "follower_count": prof.get("follower_count", 0),
            "total_favorited": prof.get("total_favorited", 0),
            "logged_in": True,
        }
    )


def _parse_aweme(aw: dict[str, Any], source: str, collection_name: str = "") -> dict[str, Any] | None:
    aweme_id = str(aw.get("aweme_id") or aw.get("id") or "").strip()
    if not aweme_id:
        return None
    desc = str(aw.get("desc") or aw.get("title") or "").strip()
    title = str(aw.get("item_title") or "").strip() or (desc.splitlines()[0][:56] if desc else f"抖音作品 {aweme_id}")
    author_obj = aw.get("author") or {}
    author = str(author_obj.get("nickname") or author_obj.get("name") or "").strip()
    author_uid = str(author_obj.get("sec_uid") or author_obj.get("uid") or "").strip()
    stats = aw.get("statistics") or {}
    like_count = int(stats.get("digg_count") or aw.get("like_count") or 0)
    collect_count = int(stats.get("collect_count") or aw.get("collect_count") or 0)

    create_ts = aw.get("create_time")
    published_at = ""
    if isinstance(create_ts, (int, float)) and create_ts > 1_000_000_000:
        published_at = datetime.fromtimestamp(create_ts).strftime("%Y-%m-%d %H:%M")

    images_raw = aw.get("images") or []
    media_type = "images" if images_raw else "video"

    cover_url = ""
    video_obj = aw.get("video") or {}
    for key in ("cover", "origin_cover", "dynamic_cover"):
        urls = (video_obj.get(key) or {}).get("url_list") or []
        if urls:
            cover_url = urls[0]
            break

    images_local: list[str] = []
    if images_raw:
        for idx, img in enumerate(images_raw[:8], 1):
            urls = img.get("url_list") or []
            if urls:
                rel = download_media_asset(aweme_id, urls[0], f"slide_{idx:02d}.jpg")
                if rel:
                    images_local.append(rel)
        if not cover_url and images_raw and (images_raw[0].get("url_list") or []):
            cover_url = images_raw[0]["url_list"][0]

    cover_local = images_local[0] if images_local else download_media_asset(aweme_id, cover_url, "cover.jpg")
    stream_urls = _extract_video_urls_from_obj(video_obj) if media_type == "video" else []
    stream_url = stream_urls[0] if stream_urls else ""
    stream_url_at = int(time.time()) if stream_url else 0

    return {
        "aweme_id": aweme_id,
        "source": source,
        "collection_name": collection_name,
        "media_type": media_type,
        "title": title,
        "desc": desc,
        "author": author,
        "author_uid": author_uid,
        "share_url": f"https://www.douyin.com/video/{aweme_id}",
        "cover_local": cover_local,
        "images_local": images_local,
        "like_count": like_count,
        "collect_count": collect_count,
        "published_at": published_at,
        "stream_url": stream_url,
        "stream_url_at": stream_url_at,
        "raw": {
            "aweme_id": aweme_id,
            "desc": desc,
            "author": author,
            "media_type": media_type,
        },
    }


def open_login_browser(
    wait_seconds: int = 180,
    force_relogin: bool = False,
    progress_cb: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    res = browser_manager.run_task(
        "login",
        {"wait_seconds": wait_seconds, "force_relogin": force_relogin},
        timeout_sec=wait_seconds + 30,
        progress_cb=progress_cb,
        blocking=False,
    )
    logged_in = bool(res.get("logged_in"))
    profile_saved = _persist_profile_payload(res.get("profile"), logged_in=logged_in) if logged_in else None
    return {"logged_in": logged_in, "profile": profile_saved}


def logout_douyin_session() -> dict[str, Any]:
    browser_manager.run_task("logout", {}, timeout_sec=30, blocking=False)
    prof = save_profile({"logged_in": False}, reset_fields=True)
    return {"logged_out": True, "profile": prof}


def refresh_profile_headless(progress_cb: Callable[[str], None] | None = None) -> dict[str, Any]:
    res = browser_manager.run_task(
        "refresh_profile",
        {},
        timeout_sec=45,
        progress_cb=progress_cb,
        blocking=False,
    )
    return _persist_profile_payload(res.get("profile"), logged_in=bool(res.get("logged_in")))


def _all_existing_ids() -> list[str]:
    with get_conn() as conn:
        return [r["aweme_id"] for r in conn.execute("SELECT aweme_id FROM items").fetchall()]


def run_incremental_sync(
    sources: list[str] | None = None,
    target_collection: str = "",
    max_scrolls: int = 8,
    analyze: bool = True,
    headless: bool = True,
    progress_cb: Callable[[str], None] | None = None,
    progress_meta_cb: Callable[[str, int | None, int | None], None] | None = None,
) -> dict[str, Any]:
    sources = sources or ["collection", "like"]
    mode_label = "+".join(sources) + (f":{target_collection}" if target_collection else "")
    run_id = start_sync_run(mode_label)

    def log(msg: str, current: int | None = None, total: int | None = None) -> None:
        if progress_meta_cb:
            progress_meta_cb(msg, current, total)
        elif progress_cb:
            progress_cb(msg)

    try:
        res = browser_manager.run_task(
            "sync",
            {
                "sources": sources,
                "target_collection": target_collection,
                "max_scrolls": max_scrolls,
                "headless": headless,
                "existing_ids": _all_existing_ids(),
            },
            timeout_sec=240,
            progress_meta_cb=log,
            blocking=False,
        )
    except (BrowserBusyError, BrowserCancelledError, TimeoutError, Exception) as e:
        msg = str(e)
        finish_sync_run(run_id, "error", 0, 0, msg)
        return {"status": "error", "new_count": 0, "skipped_count": 0, "message": msg}

    if res.get("profile"):
        _persist_profile_payload(res["profile"], logged_in=True)

    captured = res.get("captured") or []
    login_needed = bool(res.get("login_needed"))
    captcha_hit = bool(res.get("captcha_hit"))

    if login_needed and not captured:
        save_profile({"logged_in": False})
        msg = "尚未登录抖音网页版或登录态已过期，请点击右上角账号菜单重新扫码。"
        finish_sync_run(run_id, "login_required", 0, 0, msg)
        return {"status": "login_required", "new_count": 0, "skipped_count": 0, "message": msg}

    if captcha_hit and not captured:
        msg = "触发抖音安全验证，已主动暂停同步（不绕过验证码），请稍后再试。"
        finish_sync_run(run_id, "captcha_paused", 0, 0, msg)
        return {"status": "captcha_paused", "new_count": 0, "skipped_count": 0, "message": msg}

    log("正在对比并写入本地收藏库...", current=76, total=100)
    new_count = 0
    skipped_count = 0
    new_items: list[dict[str, Any]] = []

    for entry in captured:
        aw = entry.get("aweme") or {}
        aid = str(aw.get("aweme_id") or "")
        if not aid:
            continue
        if item_exists(aid):
            skipped_count += 1
            continue
        parsed = _parse_aweme(aw, source=entry.get("source") or "collection", collection_name=entry.get("collection_name") or "")
        if not parsed:
            continue
        saved = upsert_item(parsed)
        new_items.append(saved)
        new_count += 1

    ai_ready = is_analysis_configured()
    triage_ready = is_decision_triage_ready()
    any_ai = ai_ready or triage_ready
    if analyze and new_items:
        total_new = len(new_items)
        for idx, it in enumerate(new_items, 1):
            pct = 78 + int((idx / total_new) * 20)
            if any_ai:
                stage_txt = "极速分流与分析" if triage_ready else "AI 正在归类与分析"
                log(f"{stage_txt} ({idx}/{total_new})：{it['title'][:22]}...", current=pct, total=100)
                analysis = analyze_item(it)
            else:
                log(f"正在规则预分类 ({idx}/{total_new})：{it['title'][:22]}...", current=pct, total=100)
                analysis = heuristic_fallback(it)
            save_analysis(it["aweme_id"], analysis)
    else:
        log("增量比对完成，正在整理结果...", current=96, total=100)

    status = "partial_captcha" if captcha_hit else "ok"
    llm_note = "" if (not new_items or any_ai) else "（暂未配置分析模型，已用内置规则初步归类）"
    msg = f"新增 {new_count} 条，跳过已同步 {skipped_count} 条{llm_note}。" + ("（中途遇验证已暂停）" if captcha_hit else "")
    finish_sync_run(run_id, status, new_count, skipped_count, msg)
    return {"status": status, "new_count": new_count, "skipped_count": skipped_count, "message": msg}


def _expand_short_url(url: str) -> str:
    if not url or not url.startswith("http"):
        return url
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True) as client:
            r = client.get(url, headers=DOUYIN_STREAM_HEADERS)
            return str(r.url)
    except Exception:
        return url


def import_single_url(url_or_text: str, collection_name: str = "手动导入") -> dict[str, Any]:
    """Import a single Douyin share text or video link cleanly with zero private third-party scripts."""
    raw = url_or_text.strip()
    m_url = re.search(r"https?://[^\s]+", raw)
    target = m_url.group(0) if m_url else raw
    expanded = _expand_short_url(target) if "v.douyin.com" in target else target
    m_id = re.search(r"/(?:video|note)/(\d{15,22})", expanded) or re.search(r"\b(\d{18,20})\b", expanded)
    aweme_id = m_id.group(1) if m_id else ""

    aw_data: dict[str, Any] | None = None
    if aweme_id and not browser_manager.is_busy():
        try:
            res = browser_manager.run_task("resolve_video", {"aweme_id": aweme_id}, timeout_sec=25, blocking=False)
            if isinstance(res.get("aweme"), dict) and res["aweme"].get("aweme_id"):
                aw_data = res["aweme"]
        except Exception:
            pass

    if aw_data:
        parsed = _parse_aweme(aw_data, source="manual", collection_name=collection_name)
    else:
        aid = aweme_id or f"manual-{int(time.time())}"
        cleaned_text = re.sub(r"https?://[^\s]+", "", raw).strip()
        parsed = {
            "aweme_id": aid,
            "source": "manual",
            "collection_name": collection_name,
            "media_type": "video",
            "title": (cleaned_text or raw)[:56],
            "desc": raw,
            "author": "",
            "share_url": f"https://www.douyin.com/video/{aweme_id}" if aweme_id else (target if target.startswith("http") else ""),
            "cover_local": "",
            "images_local": [],
        }

    assert parsed is not None
    saved = upsert_item(parsed)
    analysis = analyze_item(saved) if (is_analysis_configured() or is_decision_triage_ready()) else heuristic_fallback(saved)
    updated = save_analysis(saved["aweme_id"], analysis) or saved
    return updated
