"""Isolated Playwright worker executed in its own process group.

Running Playwright inside a dedicated child process (instead of a daemon thread)
guarantees that timeouts and user cancellations can terminate the entire Chromium
+ Playwright Node driver process group cleanly with zero zombie leaks or stuck locks.
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime
from typing import Any

from backend.config import BROWSER_CHANNEL, PROFILE_DIR

DOUYIN_STREAM_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.douyin.com/",
}


def _emit(event: str, **payload: Any) -> None:
    line = json.dumps({"event": event, **payload}, ensure_ascii=False)
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _extract_video_urls_from_obj(video_obj: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    for key in ("play_addr_h264", "play_addr", "download_addr"):
        for u in (video_obj.get(key) or {}).get("url_list") or []:
            if u and u.startswith("http") and u not in urls:
                urls.append(u)
    for br in video_obj.get("bit_rate") or []:
        if not isinstance(br, dict):
            continue
        for u in (br.get("play_addr") or {}).get("url_list") or []:
            if u and u.startswith("http") and u not in urls:
                urls.append(u)
    return urls


def _parse_cn_count(s: str) -> int:
    clean = s.strip().replace(",", "")
    if not clean:
        return 0
    try:
        if clean.endswith("万"):
            return int(float(clean[:-1]) * 10000)
        return int(float(clean))
    except Exception:
        return 0


def _launch_context(playwright, headless: bool, width: int = 1440, height: int = 900):
    """Cross-platform persistent Chromium launcher with automatic channel fallback."""
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    if BROWSER_CHANNEL == "chromium":
        candidates: list[str | None] = [None]
    elif BROWSER_CHANNEL in ("chrome", "msedge"):
        candidates = [BROWSER_CHANNEL, None]
    else:
        candidates = ["chrome", "msedge", None]

    last_err: Exception | None = None
    for ch in candidates:
        kwargs: dict[str, Any] = {
            "headless": headless,
            "viewport": {"width": width, "height": height},
            "args": ["--disable-blink-features=AutomationControlled"],
            "timeout": 20000,
        }
        if ch:
            kwargs["channel"] = ch
        try:
            return playwright.chromium.launch_persistent_context(str(PROFILE_DIR), **kwargs)
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError(f"无法启动浏览器（请确认已安装 Chrome/Edge 或执行 playwright install chromium）：{last_err}")


def _extract_profile_dom(page) -> dict[str, Any] | None:
    try:
        dom = page.evaluate(
            """() => {
              const h1 = document.querySelector('h1');
              const header = h1 ? h1.closest('div[class]')?.parentElement?.parentElement : null;
              const imgs = Array.from(document.querySelectorAll('img')).filter(im => {
                const r = im.getBoundingClientRect();
                return r.top < 280 && r.width >= 56 && r.width <= 150 && Math.abs(r.width - r.height) < 12;
              });
              return {
                nickname: h1 ? h1.innerText.trim() : '',
                avatar_url: imgs[0]?.src || '',
                header_text: header ? header.innerText : document.body.innerText.slice(0, 600),
              };
            }"""
        )
        nickname = (dom.get("nickname") or "").strip()
        if not nickname:
            return None
        txt = dom.get("header_text") or ""
        m_uid = re.search(r"抖音号[：:]\s*([A-Za-z0-9_.-]+)", txt)
        m_fol = re.search(r"关注\s*([0-9.万]+)", txt)
        m_fan = re.search(r"粉丝\s*([0-9.万]+)", txt)
        m_fav = re.search(r"获赞\s*([0-9.万]+)", txt)
        return {
            "nickname": nickname,
            "unique_id": m_uid.group(1) if m_uid else "",
            "avatar_url": dom.get("avatar_url") or "",
            "following_count": _parse_cn_count(m_fol.group(1)) if m_fol else 0,
            "follower_count": _parse_cn_count(m_fan.group(1)) if m_fan else 0,
            "total_favorited": _parse_cn_count(m_fav.group(1)) if m_fav else 0,
            "logged_in": True,
        }
    except Exception:
        return None


def _has_douyin_session(ctx) -> bool:
    try:
        cookies = ctx.cookies("https://www.douyin.com")
        names = {c.get("name") for c in cookies}
        return "sessionid" in names or "sessionid_ss" in names
    except Exception:
        return False


def _run_login(payload: dict[str, Any]) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    wait_seconds = int(payload.get("wait_seconds") or 180)
    force_relogin = bool(payload.get("force_relogin", False))
    profile_data: dict[str, Any] | None = None
    logged_in = False

    with sync_playwright() as p:
        _emit("progress", message="正在启动本机浏览器登录窗口...")
        ctx = _launch_context(p, headless=False, width=1280, height=860)
        try:
            if force_relogin:
                try:
                    ctx.clear_cookies()
                except Exception:
                    pass
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            try:
                page.goto("https://www.douyin.com/user/self?showTab=like", wait_until="domcontentloaded", timeout=25000)
            except Exception:
                pass

            if force_relogin:
                _emit("progress", message="浏览器登录窗口已打开，请扫码登录新账号（完成后窗口自动关闭）...")
            else:
                _emit("progress", message="浏览器登录窗口已打开，请扫码登录抖音（完成后窗口自动关闭）...")

            deadline = time.time() + wait_seconds
            # Give a brief grace window on force_relogin so the login QR modal loads before polling
            if force_relogin:
                time.sleep(2.0)

            while time.time() < deadline:
                if not ctx.pages:
                    break
                if _has_douyin_session(ctx):
                    logged_in = True
                    _emit("progress", message="检测到登录成功，正在读取账号资料...")
                    time.sleep(3.0)
                    try:
                        page.goto("https://www.douyin.com/user/self?showTab=like", wait_until="domcontentloaded", timeout=20000)
                        time.sleep(2.5)
                        profile_data = _extract_profile_dom(page)
                    except Exception:
                        pass
                    break
                time.sleep(1.2)
        finally:
            try:
                ctx.close()
            except Exception:
                pass

    return {"logged_in": logged_in, "profile": profile_data}


def _run_logout() -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        ctx = _launch_context(p, headless=True, width=1280, height=800)
        try:
            ctx.clear_cookies()
        finally:
            try:
                ctx.close()
            except Exception:
                pass
    return {"logged_out": True}


def _run_refresh_profile() -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        _emit("progress", message="正在检查抖音登录状态与账号资料...")
        ctx = _launch_context(p, headless=True, width=1440, height=900)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("https://www.douyin.com/user/self?showTab=like", wait_until="domcontentloaded", timeout=25000)
            time.sleep(3.0)
            body_text = ""
            try:
                body_text = page.locator("body").inner_text(timeout=3000)[:500]
            except Exception:
                pass
            if any(k in body_text for k in ("扫码登录", "验证码登录", "登录后即可查看")) or not _has_douyin_session(ctx):
                return {"logged_in": False, "profile": None}
            prof = _extract_profile_dom(page)
            return {"logged_in": True, "profile": prof}
        finally:
            try:
                ctx.close()
            except Exception:
                pass


def _run_resolve_video(payload: dict[str, Any]) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    aweme_id = str(payload.get("aweme_id") or "").strip()
    if not aweme_id:
        return {"urls": [], "aweme": None}

    video_urls: list[str] = []
    detail_aweme: dict[str, Any] | None = None

    with sync_playwright() as p:
        ctx = _launch_context(p, headless=True, width=1280, height=800)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()

            def _abort_heavy(route) -> None:
                if route.request.resource_type in ("image", "media", "font"):
                    route.abort()
                else:
                    route.continue_()

            try:
                page.route("**/*", _abort_heavy)
            except Exception:
                pass

            def on_resp(resp) -> None:
                nonlocal detail_aweme
                if "/aweme/v1/web/aweme/detail/" not in resp.url:
                    return
                try:
                    d = resp.json()
                    aw = d.get("aweme_detail") or {}
                    if aw:
                        detail_aweme = aw
                    for u in _extract_video_urls_from_obj(aw.get("video") or {}):
                        if u not in video_urls:
                            video_urls.append(u)
                except Exception:
                    pass

            page.on("response", on_resp)
            page.goto(f"https://www.douyin.com/video/{aweme_id}", wait_until="domcontentloaded", timeout=18000)
            deadline = time.time() + 6.0
            while not video_urls and time.time() < deadline:
                page.wait_for_timeout(120)
            if not video_urls:
                try:
                    dom_srcs = page.evaluate(
                        """() => {
                          const out = [];
                          for (const v of document.querySelectorAll('video, video source')) {
                            if (v.src && v.src.startsWith('http')) out.push(v.src);
                          }
                          return out;
                        }"""
                    )
                    for u in dom_srcs:
                        if u not in video_urls:
                            video_urls.append(u)
                except Exception:
                    pass
        finally:
            try:
                ctx.close()
            except Exception:
                pass

    return {"urls": video_urls, "aweme": detail_aweme}


def _run_sync(payload: dict[str, Any]) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    sources: list[str] = payload.get("sources") or ["collection", "like"]
    target_collection = str(payload.get("target_collection") or "").strip()
    max_scrolls = int(payload.get("max_scrolls") or 8)
    headless = bool(payload.get("headless", True))
    existing_ids: set[str] = set(payload.get("existing_ids") or [])

    captured: list[dict[str, Any]] = []
    seen_in_run: set[str] = set()
    captcha_hit = False
    login_needed = False
    profile_data: dict[str, Any] | None = None

    with sync_playwright() as p:
        mode_desc = "无头后台模式" if headless else "可见浏览器模式"
        _emit("progress", message=f"正在启动浏览器（{mode_desc}）...", current=8, total=100)
        ctx = _launch_context(p, headless=headless, width=1440, height=900)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            current_source = "collection"
            current_collection = target_collection

            def on_response(resp) -> None:
                nonlocal captcha_hit, login_needed
                url = resp.url
                if not any(
                    ep in url
                    for ep in (
                        "/aweme/v1/web/aweme/listcollection/",
                        "/aweme/v1/web/collects/video/list/",
                        "/aweme/v1/web/aweme/favorite/",
                        "/aweme/v1/web/collects/list/",
                    )
                ):
                    return
                try:
                    data = resp.json()
                except Exception:
                    return
                sc = data.get("status_code")
                if sc not in (0, None):
                    msg = str(data.get("status_msg") or "")
                    if any(k in msg.lower() for k in ("verify", "captcha", "验证", "滑块")):
                        captcha_hit = True
                    elif sc in (8, 2154) or "登录" in msg:
                        login_needed = True
                    return
                for aw in data.get("aweme_list") or []:
                    aid = str(aw.get("aweme_id") or "")
                    if aid and aid not in seen_in_run:
                        seen_in_run.add(aid)
                        captured.append(
                            {
                                "source": current_source,
                                "collection_name": current_collection,
                                "aweme": aw,
                            }
                        )

            page.on("response", on_response)

            tab_map = {
                "collection": "https://www.douyin.com/user/self?showTab=favorite_collection",
                "like": "https://www.douyin.com/user/self?showTab=like",
            }

            valid_sources = [s for s in sources if s in tab_map]
            src_total = max(1, len(valid_sources))

            for src_idx, src in enumerate(valid_sources):
                current_source = src
                current_collection = target_collection if src == "collection" else ""
                src_label = "收藏" if src == "collection" else "喜欢"
                base_pct = 12 + int((src_idx / src_total) * 60)
                end_pct = 12 + int(((src_idx + 1) / src_total) * 60)
                _emit("progress", message=f"正在读取抖音「{src_label}」列表...", current=base_pct, total=100)
                page.goto(tab_map[src], wait_until="domcontentloaded", timeout=28000)
                time.sleep(3.2)

                body_text = ""
                try:
                    body_text = page.locator("body").inner_text(timeout=3000)[:800]
                except Exception:
                    pass
                if any(k in body_text for k in ("扫码登录", "验证码登录", "登录后即可查看")) or not _has_douyin_session(ctx):
                    login_needed = True
                    break
                if any(k in body_text for k in ("安全验证", "请完成下列验证", "拖动滑块")):
                    captcha_hit = True
                    break

                if profile_data is None:
                    profile_data = _extract_profile_dom(page)

                if src == "collection" and target_collection:
                    try:
                        folder_el = page.get_by_text(target_collection, exact=False).first
                        if folder_el.is_visible(timeout=3000):
                            folder_el.click()
                            time.sleep(2.5)
                    except Exception:
                        pass

                for step in range(max_scrolls):
                    if captcha_hit or login_needed:
                        break
                    before_len = len(captured)
                    if captured:
                        tail = captured[-min(12, len(captured)) :]
                        tail_new = sum(1 for c in tail if str(c["aweme"].get("aweme_id") or "") not in existing_ids)
                        if step >= 1 and tail_new == 0:
                            _emit("progress", message="已触达上次同步边界，增量停止。", current=end_pct, total=100)
                            break
                    step_pct = base_pct + int(((step + 1) / max(1, max_scrolls + 1)) * (end_pct - base_pct))
                    _emit(
                        "progress",
                        message=f"正在读取抖音「{src_label}」第 {step + 1}/{max_scrolls} 屏（已抓 {len(captured)} 条）...",
                        current=step_pct,
                        total=100,
                    )
                    page.mouse.wheel(0, 1400)
                    time.sleep(1.8)
                    if len(captured) == before_len and step >= 1:
                        _emit("progress", message=f"「{src_label}」列表已加载完毕。", current=end_pct, total=100)
                        break
        finally:
            try:
                ctx.close()
            except Exception:
                pass

    return {
        "captured": captured,
        "profile": profile_data,
        "captcha_hit": captcha_hit,
        "login_needed": login_needed,
        "finished_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def main() -> None:
    raw = sys.stdin.read()
    try:
        req = json.loads(raw)
        kind = req.get("kind")
        payload = req.get("payload") or {}
        if kind == "login":
            res = _run_login(payload)
        elif kind == "logout":
            res = _run_logout()
        elif kind == "refresh_profile":
            res = _run_refresh_profile()
        elif kind == "resolve_video":
            res = _run_resolve_video(payload)
        elif kind == "sync":
            res = _run_sync(payload)
        else:
            raise ValueError(f"Unknown browser worker kind: {kind}")
        _emit("result", data=res)
    except Exception as e:
        _emit("error", message=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
