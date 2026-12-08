"""FastAPI application for Douyin Butler (open-source modular architecture)."""
from __future__ import annotations

import json
import mimetypes
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from backend.browser.douyin_sync import (
    import_single_url,
    logout_douyin_session,
    open_login_browser,
    refresh_profile_headless,
    run_incremental_sync,
)
from backend.browser.manager import BrowserBusyError, BrowserCancelledError, browser_manager
from backend.browser.video_resolver import (
    check_prewarm_status,
    ensure_video_cached,
    get_cached_video_path,
    invalidate_stream_url,
    resolve_video_urls,
    schedule_background_cache,
    schedule_bulk_video_prewarm,
)
from backend.browser.worker import DOUYIN_STREAM_HEADERS
from backend.config import STATIC_DIR, THUMB_CACHE_DIR, active_media_dir
from backend.llm.analyzer import _triage_to_analysis, analyze_item, build_chat_messages, generate_followups, heuristic_fallback
from backend.llm.decision import is_decision_triage_ready, probe_decision_api, triage_item_with_decision
from backend.llm.providers import (
    complete_openai,
    fetch_provider_models,
    list_cli_agent_models,
    probe_provider,
    stream_cli_agent_chat,
    stream_openai,
)
from backend.llm.settings import (
    CLI_PROVIDER_ID,
    build_cli_provider,
    get_provider,
    get_public_ai_settings,
    is_analysis_configured,
    is_route_configured,
    resolve_route,
    save_ai_settings,
)
from backend.notifications import hub
from backend.storage.db import (
    add_category,
    add_message,
    backfill_video_local_flags,
    clear_messages,
    delete_item,
    ensure_dirs,
    get_conn,
    get_item,
    get_overview,
    init_db,
    list_items,
    list_messages,
    save_analysis,
    update_item_fields,
    upsert_item,
)

init_db()
ensure_dirs()

_analyze_cancel_evt = threading.Event()
_analyze_lock = threading.Lock()

# Fast local RAM + SSD thumbnail cache for small cover/slide/avatar images (keeps big MP4s on primary MEDIA_DIR)
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif"}
_MEM_CACHE_LOCK = threading.Lock()
_MEM_MEDIA_CACHE: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
_MEM_CACHE_BYTES = 0
_MEM_CACHE_MAX_ITEMS = 256
_MEM_CACHE_MAX_BYTES = 24 * 1024 * 1024
_IMAGE_CACHE_HEADERS = {"Cache-Control": "public, max-age=604800, immutable"}


def _is_cacheable_image(rel_path: str) -> bool:
    return Path(rel_path).suffix.lower() in _IMAGE_EXTS


def _detect_image_mime(rel_path: str, raw: bytes) -> str:
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    guessed, _ = mimetypes.guess_type(rel_path)
    return guessed or "image/jpeg"


def _mem_cache_get(key: str) -> tuple[bytes, str] | None:
    with _MEM_CACHE_LOCK:
        hit = _MEM_MEDIA_CACHE.get(key)
        if hit is not None:
            _MEM_MEDIA_CACHE.move_to_end(key)
        return hit


def _mem_cache_put(key: str, raw: bytes, mime: str) -> None:
    global _MEM_CACHE_BYTES
    size = len(raw)
    if size == 0 or size > 4 * 1024 * 1024:
        return
    with _MEM_CACHE_LOCK:
        old = _MEM_MEDIA_CACHE.pop(key, None)
        if old is not None:
            _MEM_CACHE_BYTES -= len(old[0])
        _MEM_MEDIA_CACHE[key] = (raw, mime)
        _MEM_CACHE_BYTES += size
        while len(_MEM_MEDIA_CACHE) > _MEM_CACHE_MAX_ITEMS or _MEM_CACHE_BYTES > _MEM_CACHE_MAX_BYTES:
            _, (ev_raw, _) = _MEM_MEDIA_CACHE.popitem(last=False)
            _MEM_CACHE_BYTES -= len(ev_raw)


def _safe_under(root: Path, rel_path: str) -> Path | None:
    root_res = root.resolve()
    full = (root_res / rel_path).resolve()
    if root_res not in full.parents and full != root_res:
        return None
    return full


def _read_and_cache_image_sync(rel_path: str) -> tuple[bytes, str] | None:
    """Resolve an image from local SSD thumb cache first, falling back to primary MEDIA_DIR (e.g. SMB NAS)."""
    # 1. Local fast SSD cache
    cache_path = _safe_under(THUMB_CACHE_DIR, rel_path)
    if cache_path is None:
        return None
    if cache_path.is_file():
        try:
            raw = cache_path.read_bytes()
            if raw:
                mime = _detect_image_mime(rel_path, raw)
                _mem_cache_put(rel_path, raw, mime)
                return raw, mime
        except Exception:
            pass

    # 2. Primary media storage (fallback on cache miss)
    src_path = _safe_under(active_media_dir(), rel_path)
    if src_path is None or not src_path.is_file():
        return None
    try:
        raw = src_path.read_bytes()
    except Exception:
        return None
    if not raw:
        return None
    mime = _detect_image_mime(rel_path, raw)
    if len(raw) <= 4 * 1024 * 1024:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_bytes(raw)
        except Exception:
            pass
        _mem_cache_put(rel_path, raw, mime)
    return raw, mime


def _schedule_media_prewarm(limit: int = 80) -> None:
    """Asynchronously pre-warm local SSD + RAM cover cache & backfill DB video flags without blocking requests."""
    def _job() -> None:
        try:
            THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            rel_paths: list[str] = []
            with get_conn() as conn:
                try:
                    prof = conn.execute("SELECT avatar_local FROM account_profile WHERE id = 1").fetchone()
                    if prof and prof["avatar_local"]:
                        rel_paths.append(str(prof["avatar_local"]))
                except Exception:
                    pass
                rows = conn.execute(
                    "SELECT cover_local FROM items WHERE cover_local != '' ORDER BY synced_at DESC, rowid ASC LIMIT ?",
                    (limit,),
                ).fetchall()
                for r in rows:
                    rel_paths.append(str(r["cover_local"]))

            # Deduplicate preserving recency order
            seen: set[str] = set()
            ordered: list[str] = []
            for p in rel_paths:
                if p and p not in seen and _is_cacheable_image(p):
                    seen.add(p)
                    ordered.append(p)

            if ordered:
                with ThreadPoolExecutor(max_workers=6) as pool:
                    list(pool.map(_read_and_cache_image_sync, ordered))

            backfill_video_local_flags()
            schedule_bulk_video_prewarm(limit=12)
        except Exception:
            pass

    threading.Thread(target=_job, daemon=True, name="media-prewarm").start()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _schedule_media_prewarm()
    yield
    _analyze_cancel_evt.set()
    browser_manager.cancel_current()


app = FastAPI(title="Douyin Butler", version="2.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# --- Request schemas ---

class PatchItemReq(BaseModel):
    status: str | None = None
    category: str | None = None
    user_note: str | None = None
    ai_verdict: str | None = None
    collection_name: str | None = None
    absorption_stage: str | None = None


class ChatReq(BaseModel):
    message: str
    engine: str = ""  # "provider_id::model", "cli:local", or "" (use configured chat_route)


class AiSettingsReq(BaseModel):
    providers: list[dict[str, Any]] | None = None
    analysis_route: dict[str, Any] | None = None
    chat_route: dict[str, Any] | None = None
    decision_triage: dict[str, Any] | None = None
    assistant_name: str | None = None
    user_profile: str | None = None
    enable_cli_agent: bool | None = None
    cli_agent_model: str | None = None


class DecisionProbeReq(BaseModel):
    api_key: str = "__KEEP__"


class TriageReq(BaseModel):
    apply: bool = False


class FetchModelsReq(BaseModel):
    base_url: str
    api_key: str = "__KEEP__"
    provider_id: str = ""


class AddCategoryReq(BaseModel):
    label: str


class LoginReq(BaseModel):
    force_relogin: bool = False
    wait_seconds: int = 180


class SyncRunReq(BaseModel):
    sources: list[str] = ["collection", "like"]
    target_collection: str = ""
    max_scrolls: int = 8
    analyze: bool = True
    headless: bool = True


class ImportUrlReq(BaseModel):
    url_or_text: str
    collection_name: str = "手动导入"


class MarkReadReq(BaseModel):
    id: int | None = None


# --- Media & Root ---

@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"), headers={"Cache-Control": "no-cache"})


@app.get("/media/{rel_path:path}")
async def serve_media(rel_path: str) -> Response:
    if _is_cacheable_image(rel_path):
        mem_hit = _mem_cache_get(rel_path)
        if mem_hit is not None:
            raw, mime = mem_hit
            return Response(content=raw, media_type=mime, headers=_IMAGE_CACHE_HEADERS)
        loaded = await run_in_threadpool(_read_and_cache_image_sync, rel_path)
        if loaded is not None:
            raw, mime = loaded
            return Response(content=raw, media_type=mime, headers=_IMAGE_CACHE_HEADERS)
        if _safe_under(THUMB_CACHE_DIR, rel_path) is None:
            raise HTTPException(status_code=403, detail="非法路径")
        raise HTTPException(status_code=404, detail="媒体文件不存在")

    full = _safe_under(active_media_dir(), rel_path)
    if full is None:
        raise HTTPException(status_code=403, detail="非法路径")
    if not full.is_file():
        raise HTTPException(status_code=404, detail="媒体文件不存在")
    return FileResponse(full)


# --- Overview & Notifications ---

@app.get("/api/overview")
def api_overview() -> dict[str, Any]:
    ov = get_overview()
    ov["ai_settings"] = get_public_ai_settings()
    ov["sync_state"] = hub.snapshot()
    return ov


@app.get("/api/notifications")
def api_notifications(limit: int = Query(default=50, ge=1, le=150)) -> dict[str, Any]:
    return hub.list(limit=limit)


@app.post("/api/notifications/read")
def api_notifications_read(req: MarkReadReq) -> dict[str, Any]:
    updated = hub.mark_read(req.id)
    return {"ok": True, "updated": updated}


@app.delete("/api/notifications")
def api_notifications_clear() -> dict[str, Any]:
    deleted = hub.clear()
    return {"ok": True, "deleted": deleted}


@app.post("/api/tasks/cancel")
def api_cancel_task() -> dict[str, Any]:
    snap = hub.snapshot()
    stopped_browser = browser_manager.cancel_current()
    was_analyzing = _analyze_lock.locked()
    if was_analyzing:
        _analyze_cancel_evt.set()
    if stopped_browser or was_analyzing or snap.get("running"):
        hub.finish_task("已手动中止任务")
        hub.notify("任务已中止", "已强制释放后台浏览器/分析锁，现在可以重新操作。", level="warning", category="task")
        return {"ok": True, "cancelled": True}
    return {"ok": True, "cancelled": False, "message": "当前没有运行中的任务"}


# --- AI Provider & Model Settings ---

@app.get("/api/settings/ai")
def api_get_ai_settings() -> dict[str, Any]:
    return get_public_ai_settings()


@app.post("/api/settings/ai")
def api_save_ai_settings(req: AiSettingsReq) -> dict[str, Any]:
    res = save_ai_settings(req.model_dump(exclude_none=True))
    hub.notify("AI 设置已更新", "已保存模型服务商与场景路由配置。", level="success", category="settings")
    return res


@app.post("/api/settings/providers/models")
def api_fetch_provider_models(req: FetchModelsReq) -> dict[str, Any]:
    try:
        models = fetch_provider_models(req.base_url, api_key=req.api_key, provider_id=req.provider_id)
        return {"ok": True, "models": models, "count": len(models)}
    except Exception as e:
        return {"ok": False, "models": [], "count": 0, "error": str(e)}


@app.post("/api/settings/providers/probe")
def api_probe_provider(req: FetchModelsReq) -> dict[str, Any]:
    return probe_provider(req.base_url, api_key=req.api_key, provider_id=req.provider_id)


@app.post("/api/settings/decision/probe")
def api_probe_decision(req: DecisionProbeReq | None = None) -> dict[str, Any]:
    key = req.api_key if req else "__KEEP__"
    return probe_decision_api(override_key=key)


@app.get("/api/settings/cli/models")
def api_list_cli_models(refresh: bool = Query(default=False)) -> dict[str, Any]:
    models = list_cli_agent_models(force=refresh)
    return {"models": models, "count": len(models)}


# --- Items & Categories ---

@app.get("/api/items")
def api_items(
    q: str = Query(default=""),
    category: str = Query(default=""),
    source: str = Query(default=""),
    collection: str = Query(default=""),
    verdict: str = Query(default=""),
    status: str = Query(default=""),
    exclude_entertainment: bool = Query(default=True),
    limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, Any]:
    items = list_items(
        q=q,
        category=category,
        source=source,
        collection=collection,
        verdict=verdict,
        status=status,
        exclude_entertainment=exclude_entertainment,
        limit=limit,
    )
    return {"items": items, "count": len(items)}


@app.get("/api/items/{aweme_id}")
def api_get_item(aweme_id: str) -> dict[str, Any]:
    it = get_item(aweme_id)
    if not it:
        raise HTTPException(status_code=404, detail="条目不存在")
    return it


@app.patch("/api/items/{aweme_id}")
def api_patch_item(aweme_id: str, req: PatchItemReq) -> dict[str, Any]:
    updated = update_item_fields(aweme_id, req.model_dump(exclude_none=True))
    if not updated:
        raise HTTPException(status_code=404, detail="条目不存在")
    return updated


@app.delete("/api/items/{aweme_id}")
def api_delete_item(aweme_id: str) -> dict[str, Any]:
    if not delete_item(aweme_id):
        raise HTTPException(status_code=404, detail="条目不存在")
    return {"deleted": True, "aweme_id": aweme_id}


@app.post("/api/items/{aweme_id}/reanalyze")
def api_reanalyze(aweme_id: str) -> dict[str, Any]:
    it = get_item(aweme_id)
    if not it:
        raise HTTPException(status_code=404, detail="条目不存在")
    analysis = analyze_item(it, force_deep=True)
    updated = save_analysis(aweme_id, analysis)
    return updated or it


@app.post("/api/items/{aweme_id}/triage")
def api_triage_item(aweme_id: str, req: TriageReq | None = None) -> dict[str, Any]:
    """Run Gemini Decision 1 calibrated triage on a single item (optionally applying category/verdict)."""
    it = get_item(aweme_id)
    if not it:
        raise HTTPException(status_code=404, detail="条目不存在")
    ov = get_overview()
    cat_labels = [c["label"] for c in ov["categories"] if c["label"] != "待归类"]
    triage = triage_item_with_decision(it, cat_labels, force=True)
    if triage is None:
        raise HTTPException(
            status_code=400,
            detail="未检测到可用的 Gemini Decision API Key，或请求失败。请在设置 → 任务分工中配置并测试连通性。",
        )
    applied = False
    if req and req.apply:
        save_analysis(aweme_id, _triage_to_analysis(it, triage, skipped_deep=False))
        applied = True
    return {"ok": True, "aweme_id": aweme_id, "applied": applied, "triage": triage}


@app.post("/api/categories")
def api_add_category(req: AddCategoryReq) -> dict[str, Any]:
    try:
        return add_category(req.label)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- Browser Login, Profile & Incremental Sync ---

@app.get("/api/sync/status")
def api_sync_status() -> dict[str, Any]:
    return hub.snapshot()


@app.post("/api/sync/login")
def api_sync_login(req: LoginReq | None = None) -> dict[str, Any]:
    body = req or LoginReq()
    if browser_manager.is_busy() or hub.snapshot().get("running"):
        raise HTTPException(status_code=409, detail="当前已有同步或登录任务正在运行，请点右上角铃铛查看或中止")

    title = "重新扫码切换账号" if body.force_relogin else "扫码登录抖音"
    hub.start_task("login", title, "正在打开本机浏览器登录窗口...", can_cancel=True)
    hub.notify(title, "正在拉起本机浏览器，请在弹出的窗口中扫码登录。", level="info", category="auth")

    def worker() -> None:
        try:
            res = open_login_browser(
                wait_seconds=max(30, min(body.wait_seconds, 300)),
                force_relogin=body.force_relogin,
                progress_cb=lambda m: hub.update_task(message=m),
            )
            if res.get("logged_in"):
                nick = (res.get("profile") or {}).get("nickname") or "抖音账号"
                msg = f"已保存 {nick} 的本机登录态，随时可以点击「同步」。"
                hub.finish_task(msg, last_result=res)
                hub.notify("抖音登录成功", msg, level="success", category="auth")
            else:
                msg = "登录窗口已关闭，未检测到有效登录态。"
                hub.finish_task(msg, last_result=res)
                hub.notify("未完成登录", msg, level="warning", category="auth", action_type="login", action_label="重新登录")
        except BrowserCancelledError:
            hub.finish_task("已取消登录窗口")
        except Exception as e:
            msg = f"打开登录窗口失败：{e}"
            hub.finish_task(msg)
            hub.notify("登录窗口异常", msg, level="error", category="auth", action_type="login", action_label="重试登录")

    threading.Thread(target=worker, daemon=True).start()
    return {"started": True, "message": "正在打开本机浏览器登录窗口"}


@app.post("/api/sync/logout")
def api_sync_logout() -> dict[str, Any]:
    if browser_manager.is_busy() or hub.snapshot().get("running"):
        raise HTTPException(status_code=409, detail="当前有任务正在运行，请先在右上角铃铛中止后再退出登录")
    try:
        res = logout_douyin_session()
        hub.notify("已退出本地登录态", "本地浏览器的抖音 Cookie 已清除，已同步的本地收藏数据仍保留。", level="info", category="auth")
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"退出登录失败：{e}")


@app.post("/api/profile/refresh")
def api_profile_refresh() -> dict[str, Any]:
    if browser_manager.is_busy() or hub.snapshot().get("running"):
        raise HTTPException(status_code=409, detail="当前已有同步或登录任务正在运行，请点右上角铃铛查看或中止")
    hub.start_task("profile", "刷新抖音账号资料", "正在检查登录态与账号统计...", can_cancel=True)

    def worker() -> None:
        try:
            prof = refresh_profile_headless(progress_cb=lambda m: hub.update_task(message=m))
            if prof.get("logged_in"):
                msg = f"账号状态正常：{prof.get('nickname') or '已登录'}"
                hub.finish_task(msg, last_result=prof)
                hub.notify("账号资料已更新", msg, level="success", category="auth")
            else:
                msg = "当前本地登录态已失效，请重新扫码登录。"
                hub.finish_task(msg, last_result=prof)
                hub.notify("登录态已失效", msg, level="warning", category="auth", action_type="login", action_label="去扫码登录")
        except BrowserCancelledError:
            hub.finish_task("已中止资料刷新")
        except Exception as e:
            msg = f"刷新资料失败：{e}"
            hub.finish_task(msg)
            hub.notify("刷新资料失败", msg, level="error", category="auth")

    threading.Thread(target=worker, daemon=True).start()
    return {"started": True, "message": "已开始检查抖音账号状态"}


@app.post("/api/sync/run")
def api_sync_run(req: SyncRunReq) -> dict[str, Any]:
    if browser_manager.is_busy() or hub.snapshot().get("running"):
        raise HTTPException(status_code=409, detail="当前已有任务正在运行，请点右上角铃铛查看或中止")

    mode_title = "无头增量同步" if req.headless else "可见窗口增量同步"
    hub.start_task("sync", mode_title, "正在准备增量同步...", total=100, can_cancel=True)
    hub.update_task(current=4, total=100)
    hub.notify(mode_title, "已启动抖音增量同步，完成后将自动汇总结果。", level="info", category="sync")

    def worker() -> None:
        try:
            res = run_incremental_sync(
                sources=req.sources,
                target_collection=req.target_collection.strip(),
                max_scrolls=req.max_scrolls,
                analyze=req.analyze,
                headless=req.headless,
                progress_meta_cb=lambda m, cur, tot: hub.update_task(message=m, current=cur, total=tot),
            )
            msg = res.get("message") or "同步结束"
            st = res.get("status") or "ok"
            _schedule_media_prewarm(limit=40)
            hub.finish_task(msg, last_result=res)
            if st == "login_required":
                hub.notify("需要登录抖音", msg, level="warning", category="sync", action_type="login", action_label="去扫码登录")
            elif st in ("captcha_paused", "partial_captcha"):
                hub.notify("同步遇验证已暂停", msg, level="warning", category="sync")
            elif st == "error":
                hub.notify("同步未完成", msg, level="error", category="sync")
            else:
                hub.notify("增量同步完成", msg, level="success", category="sync")
        except Exception as e:
            msg = f"同步失败：{e}"
            hub.finish_task(msg)
            hub.notify("同步异常", msg, level="error", category="sync")

    threading.Thread(target=worker, daemon=True).start()
    return {"started": True, "message": "增量同步已启动"}


@app.post("/api/reanalyze-useful")
def api_reanalyze_useful() -> dict[str, Any]:
    if browser_manager.is_busy() or _analyze_lock.locked() or hub.snapshot().get("running"):
        raise HTTPException(status_code=409, detail="当前已有任务正在运行，请点右上角铃铛查看或中止")

    prov, model = resolve_route("analysis_route")
    ai_ok = is_route_configured(prov, model)
    triage_ok = is_decision_triage_ready()
    _analyze_cancel_evt.clear()

    def worker() -> None:
        if not _analyze_lock.acquire(blocking=False):
            return
        try:
            if (ai_ok and prov) or triage_ok:
                targets = list_items(exclude_entertainment=not triage_ok, limit=300)
                targets = [
                    x
                    for x in targets
                    if not x.get("ai_summary")
                    or "自动降级" in (x.get("ai_advice") or "")
                    or "规则初步归类" in (x.get("ai_advice") or "")
                ]
                model_label = (model or prov["name"]) if (ai_ok and prov) else "Gemini Decision 1"
                hub.start_task(
                    "analyze",
                    f"AI 批量分析（{model_label}）",
                    f"准备分析 {len(targets)} 条内容...",
                    total=len(targets),
                    can_cancel=True,
                )
                done_cnt = 0
                for idx, it in enumerate(targets, 1):
                    if _analyze_cancel_evt.is_set():
                        break
                    hub.update_task(message=f"分析中 {idx}/{len(targets)} · {it['title'][:16]}", current=idx, total=len(targets))
                    save_analysis(it["aweme_id"], analyze_item(it))
                    done_cnt = idx
                if _analyze_cancel_evt.is_set():
                    msg = f"已中止批量分析（已完成 {done_cnt}/{len(targets)} 条）。"
                    hub.finish_task(msg)
                else:
                    runner_name = f"{prov['name']} · {model or '默认模型'}" if (ai_ok and prov) else "Gemini Decision 1 极速分流"
                    msg = f"已使用 {runner_name} 完成 {done_cnt} 条内容处理。"
                    hub.finish_task(msg)
                    hub.notify("批量分析完成", msg, level="success", category="ai")
            else:
                all_items = list_items(exclude_entertainment=False, limit=500)
                reclassified = 0
                hub.start_task("analyze", "规则预分类", "正在按关键词规则整理...", total=len(all_items), can_cancel=True)
                for idx, it in enumerate(all_items, 1):
                    if _analyze_cancel_evt.is_set():
                        break
                    hub.update_task(current=idx, total=len(all_items))
                    if not it.get("ai_advice") or "自动降级" in (it.get("ai_advice") or "") or "规则初步归类" in (it.get("ai_advice") or ""):
                        res = heuristic_fallback(it)
                        if res["category"] != it.get("category"):
                            reclassified += 1
                        save_analysis(it["aweme_id"], res)
                msg = f"规则重筛完成（调整 {reclassified} 条）。在设置中配置任意云端或本地模型后可跑深度总结。"
                hub.finish_task(msg)
                hub.notify("规则重筛完成", msg, level="info", category="ai", action_type="settings", action_label="去配置模型")
        except Exception as e:
            msg = f"批量分析失败：{e}"
            hub.finish_task(msg)
            hub.notify("批量分析失败", msg, level="error", category="ai")
        finally:
            _analyze_cancel_evt.clear()
            _analyze_lock.release()

    threading.Thread(target=worker, daemon=True).start()
    return {"started": True, "ai_configured": ai_ok, "model": model}


# --- Video Range Proxy (Zero background headless prewarm) ---

async def _open_upstream_range(
    urls: list[str],
    range_header: str | None,
) -> tuple[httpx.AsyncClient, httpx.Response, str] | None:
    req_headers = dict(DOUYIN_STREAM_HEADERS)
    if range_header:
        req_headers["Range"] = range_header
    timeout = httpx.Timeout(connect=12.0, read=60.0, write=30.0, pool=12.0)
    for u in urls[:6]:
        client = httpx.AsyncClient(timeout=timeout, follow_redirects=True)
        try:
            req = client.build_request("GET", u, headers=req_headers)
            resp = await client.send(req, stream=True)
            if resp.status_code in (200, 206):
                return client, resp, u
            await resp.aclose()
            await client.aclose()
        except Exception:
            try:
                await client.aclose()
            except Exception:
                pass
    return None


@app.get("/api/video/{aweme_id}")
async def api_video_stream(
    aweme_id: str,
    request: Request,
    cache: bool = Query(default=True),
    preview: bool = Query(default=False),
) -> Response:
    cached = get_cached_video_path(aweme_id)
    if cached:
        return FileResponse(cached, media_type="video/mp4")

    range_header = request.headers.get("range")
    # 1. Try memory/DB URL first without ever launching a browser
    urls = await run_in_threadpool(resolve_video_urls, aweme_id, False, False)
    opened = await _open_upstream_range(urls, range_header) if urls else None

    # 2. Only when user actively opened theater (preview=False) and URL expired, attempt single-lock browser refresh
    if opened is None and not preview:
        invalidate_stream_url(aweme_id)
        urls = await run_in_threadpool(resolve_video_urls, aweme_id, True, True)
        opened = await _open_upstream_range(urls, range_header) if urls else None

    if opened is None:
        detail = (
            "当前正在运行登录或同步任务，暂未刷新该视频播放地址；稍后再试或点右侧「原链」观看。"
            if browser_manager.is_busy()
            else "暂未获取到该视频的 MP4 播放地址，可点右侧「原链」在抖音播放。"
        )
        raise HTTPException(status_code=404, detail=detail)

    client, upstream, working_url = opened
    if cache:
        ordered = [working_url] + [u for u in urls if u != working_url]
        schedule_background_cache(aweme_id, ordered)

    out_headers: dict[str, str] = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
    for h in ("content-length", "content-range"):
        val = upstream.headers.get(h)
        if val:
            out_headers[h.title()] = val
    media_type = upstream.headers.get("content-type") or "video/mp4"
    if not media_type.startswith("video/"):
        media_type = "video/mp4"

    async def chunk_iter():
        try:
            async for chunk in upstream.aiter_bytes(chunk_size=65536):
                if chunk:
                    yield chunk
        finally:
            try:
                await upstream.aclose()
            except Exception:
                pass
            try:
                await client.aclose()
            except Exception:
                pass

    return StreamingResponse(chunk_iter(), status_code=upstream.status_code, media_type=media_type, headers=out_headers)


@app.post("/api/video/{aweme_id}/prewarm")
def api_video_prewarm(aweme_id: str) -> dict[str, Any]:
    return check_prewarm_status(aweme_id)


@app.post("/api/video/{aweme_id}/ensure")
def api_video_ensure(aweme_id: str) -> dict[str, Any]:
    rel = ensure_video_cached(aweme_id)
    return {"ready": bool(rel), "video_url": f"/api/video/{aweme_id}" if rel else ""}


# --- Per-Item Multi-Turn Chat ---

@app.get("/api/items/{aweme_id}/messages")
def api_get_messages(aweme_id: str) -> dict[str, Any]:
    it = get_item(aweme_id)
    if not it:
        raise HTTPException(status_code=404, detail="条目不存在")
    return {
        "messages": list_messages(aweme_id),
        "followups": generate_followups(it),
        "cli_conv_id": it.get("cli_session_id") or "",
    }


def _sse_pack(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _resolve_chat_target(engine_spec: str) -> tuple[str, dict[str, Any] | None, str]:
    """Parse engine_spec: 'cli:local', 'cli:local::<model>', '<provider_id>::<model>', or '' (configured chat_route)."""
    raw = (engine_spec or "").strip()
    if raw == CLI_PROVIDER_ID:
        return "cli", build_cli_provider(), ""
    if raw.startswith(f"{CLI_PROVIDER_ID}::"):
        return "cli", build_cli_provider(), raw.split("::", 1)[1].strip()
    if raw.startswith(f"{CLI_PROVIDER_ID}:"):
        return "cli", build_cli_provider(), raw[len(CLI_PROVIDER_ID) + 1 :].strip()
    if "::" in raw:
        pid, model = raw.split("::", 1)
        prov = get_provider(pid.strip())
        if prov and model.strip():
            return "openai", prov, model.strip()
    prov, model = resolve_route("chat_route")
    if is_route_configured(prov, model):
        assert prov is not None
        if prov.get("kind") == "cli":
            return "cli", prov, model
        return "openai", prov, model
    raise ValueError("尚未配置对话模型，请先点右上角设置齿轮添加云端或本地模型服务商")


@app.post("/api/items/{aweme_id}/chat/stream")
def api_chat_stream(aweme_id: str, req: ChatReq) -> StreamingResponse:
    it = get_item(aweme_id)
    if not it:
        raise HTTPException(status_code=404, detail="条目不存在")
    text = req.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="消息不能为空")

    try:
        mode, prov, model = _resolve_chat_target(req.engine)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    history = list_messages(aweme_id)
    engine_label = (f"{CLI_PROVIDER_ID}:{model}" if model else CLI_PROVIDER_ID) if mode == "cli" else f"{prov['id']}::{model}"  # type: ignore[index]
    user_msg = add_message(aweme_id, "user", text, engine=engine_label)

    def event_stream() -> Iterator[str]:
        yield _sse_pack({"type": "user", "message": user_msg})
        bound_cid = it.get("cli_session_id") or ""
        try:
            if mode == "cli":
                gen = stream_cli_agent_chat(it, history, text, model_override=model)
            else:
                assert prov is not None
                msgs = build_chat_messages(it, history, text, attach_cover=bool(prov.get("supports_vision")))
                gen = stream_openai(prov, model, msgs)

            for evt in gen:
                etype = evt.get("type")
                if etype == "meta":
                    cid = (evt.get("conversation_id") or "").strip()
                    if mode == "cli" and cid and cid != bound_cid:
                        bound_cid = cid
                        update_item_fields(aweme_id, {"cli_session_id": cid})
                    yield _sse_pack(evt)
                elif etype in ("step", "delta"):
                    yield _sse_pack(evt)
                elif etype == "result":
                    final_text = evt.get("text") or ""
                    used_engine = evt.get("engine") or engine_label
                    cid = (evt.get("conversation_id") or bound_cid).strip()
                    patch: dict[str, Any] = {}
                    if mode == "cli" and cid and cid != (it.get("cli_session_id") or ""):
                        patch["cli_session_id"] = cid
                    cur_stage = it.get("absorption_stage") or "unseen"
                    if cur_stage == "unseen":
                        patch["absorption_stage"] = "read"
                    if patch:
                        update_item_fields(aweme_id, patch)
                    bot_msg = add_message(aweme_id, "assistant", final_text, engine=used_engine)
                    yield _sse_pack(
                        {
                            "type": "done",
                            "assistant": bot_msg,
                            "engine": used_engine,
                            "conversation_id": cid,
                            "absorption_stage": patch.get("absorption_stage", cur_stage),
                        }
                    )
        except Exception as e:
            yield _sse_pack({"type": "error", "detail": str(e)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/items/{aweme_id}/chat")
def api_chat(aweme_id: str, req: ChatReq) -> dict[str, Any]:
    it = get_item(aweme_id)
    if not it:
        raise HTTPException(status_code=404, detail="条目不存在")
    text = req.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="消息不能为空")
    try:
        mode, prov, model = _resolve_chat_target(req.engine)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if mode != "openai" or prov is None:
        raise HTTPException(status_code=400, detail="CLI 模式请使用流式接口 /chat/stream")
    history = list_messages(aweme_id)
    engine_tag = f"{prov['id']}::{model}"
    user_msg = add_message(aweme_id, "user", text, engine=engine_tag)
    try:
        msgs = build_chat_messages(it, history, text, attach_cover=bool(prov.get("supports_vision")))
        reply = complete_openai(prov, model, msgs, temperature=0.35, max_tokens=1200)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"对话生成失败：{e}")
    bot_msg = add_message(aweme_id, "assistant", reply, engine=engine_tag)
    if (it.get("absorption_stage") or "unseen") == "unseen":
        update_item_fields(aweme_id, {"absorption_stage": "read"})
    return {"user": user_msg, "assistant": bot_msg, "engine": engine_tag}


@app.post("/api/items/{aweme_id}/reset-session")
def api_reset_session(aweme_id: str) -> dict[str, Any]:
    updated = update_item_fields(aweme_id, {"cli_session_id": ""})
    if not updated:
        raise HTTPException(status_code=404, detail="条目不存在")
    return {"ok": True, "aweme_id": aweme_id}


@app.delete("/api/items/{aweme_id}/messages")
def api_clear_messages(aweme_id: str) -> dict[str, Any]:
    return {"cleared": clear_messages(aweme_id)}


@app.post("/api/import")
def api_import(req: ImportUrlReq) -> dict[str, Any]:
    if not req.url_or_text.strip():
        raise HTTPException(status_code=400, detail="请输入抖音链接或分享口令")
    item = import_single_url(req.url_or_text, collection_name=req.collection_name or "手动导入")
    hub.notify("已导入单条视频", f"已入库：{item.get('title', '')[:32]}", level="success", category="import")
    return item


# --- Generic Open-Source Demo Seed (Zero Personal Data) ---

@app.post("/api/seed-demo")
def api_seed_demo() -> dict[str, Any]:
    """Seed generic open-source sample cards (clearly marked is_demo=1)."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    demos = [
        {
            "aweme_id": "demo_100001",
            "source": "collection",
            "collection_name": "开源工具箱",
            "media_type": "video",
            "title": "本地 Ollama + OpenAI 兼容接口一分钟接入个人知识库",
            "desc": "演示如何把本地 Ollama 模型和云端 DeepSeek / Gemini API 统一到一个面板里按场景分配。",
            "author": "开源效率志",
            "share_url": "https://www.douyin.com/",
            "like_count": 3280,
            "collect_count": 5120,
            "published_at": "2026-01-12 19:20",
            "collected_at": now,
            "synced_at": now,
            "category": "AI与模型调优",
            "subtags": ["Ollama", "OpenAI兼容", "本地模型"],
            "ai_summary": "介绍了通过标准 `/v1/models` 和 `/v1/chat/completions` 接口同时兼容本地与云端模型的实践方式，便于按任务复杂度自由切换。",
            "ai_projects": ["Ollama", "FastAPI"],
            "ai_verdict": "try",
            "ai_advice": "适合作为低成本批处理分类与总结方案，可先用小参数模型验证结构化 JSON 输出稳定性。",
            "status": "try",
            "is_demo": 1,
        },
        {
            "aweme_id": "demo_100002",
            "source": "collection",
            "collection_name": "游戏开发参考",
            "media_type": "video",
            "title": "Godot 4 像素风 2D 实时光照与法线贴图入门工作流",
            "desc": "使用 Laigter 生成法线贴图并在 Godot 4 PointLight2D 中做出清晰的动态光影层次。",
            "author": "独立游戏笔记",
            "share_url": "https://www.douyin.com/",
            "like_count": 4820,
            "collect_count": 6190,
            "published_at": "2026-01-10 21:30",
            "collected_at": now,
            "synced_at": now,
            "category": "游戏制作",
            "subtags": ["Godot", "2D光照", "法线贴图"],
            "ai_summary": "拆解了 2D 像素游戏引入动态法线光照的完整流程，重点解决近景像素边缘发虚和高光过曝问题。",
            "ai_projects": ["Godot", "Laigter"],
            "ai_verdict": "try",
            "ai_advice": "纯 2D Shader 管线开销低，适合快速在独立游戏原型里验证光影氛围。",
            "status": "inbox",
            "is_demo": 1,
        },
        {
            "aweme_id": "demo_100003",
            "source": "collection",
            "collection_name": "界面设计灵感",
            "media_type": "images",
            "title": "高对比暗色桌面应用排版参考：留白、边线与色阶拆解",
            "desc": "汇总 6 款常用桌面效率工具的深色导航栏、抽屉排版与状态色对比规范。",
            "author": "设计观察站",
            "share_url": "https://www.douyin.com/",
            "like_count": 2150,
            "collect_count": 3420,
            "published_at": "2026-01-09 18:40",
            "collected_at": now,
            "synced_at": now,
            "category": "设计审美",
            "subtags": ["暗色UI", "桌面排版", "对比度"],
            "ai_summary": "总结了桌面端工具在暗色模式下通过 1px 细线、明度阶梯和单色相强调色维持信息层次的常见做法。",
            "ai_projects": [],
            "ai_verdict": "reference",
            "ai_advice": "适合作为后续做工具类网页和桌面界面时的视觉参考留档。",
            "status": "inbox",
            "is_demo": 1,
        },
        {
            "aweme_id": "demo_100004",
            "source": "like",
            "collection_name": "",
            "media_type": "video",
            "title": "周末城市慢走：老街拐角的手冲咖啡小馆探店",
            "desc": "下午阳光刚好斜进窗口，点了一杯手冲，记录一下悠闲的周末午后。",
            "author": "城市漫游记",
            "share_url": "https://www.douyin.com/",
            "like_count": 910,
            "collect_count": 520,
            "published_at": "2026-01-08 14:10",
            "collected_at": now,
            "synced_at": now,
            "category": "生活与娱乐",
            "subtags": ["探店", "咖啡", "周末"],
            "ai_summary": "轻松的城市漫步与手冲咖啡探店记录，无技术学习任务属性。",
            "ai_projects": [],
            "ai_verdict": "entertainment",
            "ai_advice": "非学习/工作类内容，已自动隔离至「娱乐归档」，不干扰主干货墙。",
            "status": "inbox",
            "is_demo": 1,
        },
    ]
    for d in demos:
        upsert_item(d)
    return {"seeded": len(demos)}


@app.post("/api/clear-demo")
def api_clear_demo() -> dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM items WHERE is_demo = 1")
        conn.commit()
    return {"cleared": cur.rowcount}
