"""Optional fast multimodal triage via Google Gemini Decision 1 (`gemini-decision-1`).

Open-source friendly & zero-impact by default:
- Disabled unless explicitly enabled by the user in Settings (or via DOUYIN_BUTLER_DECISION_ENABLED=1).
- If no API key is configured or the API is unreachable, gracefully returns None so callers
  fall back seamlessly to the configured analysis LLM or offline keyword rules.
"""
from __future__ import annotations

import base64
import mimetypes
import os
import time
from pathlib import Path
from typing import Any

import httpx

from backend.config import THUMB_CACHE_DIR, active_media_dir

DECISION_MODEL = "gemini-decision-1"
DECISIONS_URL = "https://generativelanguage.googleapis.com/v1beta/decisions"

_IMAGE_MIMES = {
    "image/png", "image/jpeg", "image/webp", "image/heic", "image/heif",
    "image/gif", "image/bmp", "image/tiff",
}
_VIDEO_MIMES = {
    "video/mp4", "video/mpeg", "video/mov", "video/avi", "video/webm",
}
_MAX_INLINE_IMAGE_BYTES = 4 * 1024 * 1024
_MAX_INLINE_VIDEO_BYTES = 18 * 1024 * 1024

_SOURCE_LABELS = {
    "explicit": "当前输入框密钥",
    "settings": "极速分流专用密钥",
    "gemini_provider": "已自动复用 Google Gemini 服务商密钥",
    "env": "已自动读取环境变量（GEMINI_API_KEY）",
    "local_key_file": "已自动读取本机密钥文件",
    "none": "未配置密钥（可选功能，不影响正常使用）",
}


def _read_single_line_key_file(path: Path) -> str:
    if not path.is_file():
        return ""
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if "=" in s:
                _, s = s.split("=", 1)
                s = s.strip().strip("'\"")
            if s:
                return s
    except Exception:
        pass
    return ""


def resolve_decision_api_key(
    settings: dict[str, Any] | None = None,
    override_key: str = "",
) -> tuple[str, str, str]:
    """Return (api_key, source_code, source_label_zh) without exposing raw secrets."""
    raw_override = (override_key or "").strip()
    if raw_override and raw_override not in ("__KEEP__", "__CLEAR__"):
        return raw_override, "explicit", _SOURCE_LABELS["explicit"]

    if settings is None:
        from backend.llm.settings import load_ai_settings
        settings = load_ai_settings()

    dt = settings.get("decision_triage") or {}
    if raw_override != "__CLEAR__":
        own_key = str(dt.get("api_key") or "").strip()
        if own_key:
            return own_key, "settings", _SOURCE_LABELS["settings"]

    # Reuse user's existing Google Gemini provider key if already configured in Settings -> Providers
    for p in settings.get("providers") or []:
        if not isinstance(p, dict) or not p.get("enabled", True):
            continue
        url = str(p.get("base_url") or "").lower()
        key = str(p.get("api_key") or "").strip()
        if key and "generativelanguage.googleapis.com" in url:
            return key, "gemini_provider", _SOURCE_LABELS["gemini_provider"]

    for env_name in ("GEMINI_DECISION_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = (os.environ.get(env_name) or "").strip()
        if val:
            return val, "env", f"已自动读取环境变量（{env_name}）"

    env_file = (os.environ.get("GEMINI_DECISION_KEY_FILE") or "").strip()
    if env_file:
        val = _read_single_line_key_file(Path(env_file).expanduser())
        if val:
            return val, "local_key_file", _SOURCE_LABELS["local_key_file"]

    return "", "none", _SOURCE_LABELS["none"]


def is_decision_triage_ready(settings: dict[str, Any] | None = None) -> bool:
    if settings is None:
        from backend.llm.settings import load_ai_settings
        settings = load_ai_settings()
    dt = settings.get("decision_triage") or {}
    if not dt.get("enabled"):
        return False
    key, _, _ = resolve_decision_api_key(settings)
    return bool(key)


def _detect_mime(path: Path, raw: bytes) -> str:
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if len(raw) >= 12 and raw[4:8] == b"ftyp":
        brand = raw[8:12]
        if brand in (b"heic", b"heix", b"mif1", b"msf1"):
            return "image/heic"
        if brand == b"qt  ":
            return "video/mov"
        return "video/mp4"
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


def _read_local_image_block(rel_path: str) -> dict[str, Any] | None:
    if not rel_path:
        return None
    # Prefer fast local SSD thumbnail cache before touching NAS / active_media_dir
    for root in (THUMB_CACHE_DIR, active_media_dir()):
        candidate = (root / rel_path).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError:
            continue
        if not candidate.is_file():
            continue
        try:
            raw = candidate.read_bytes()
            if not raw or len(raw) > _MAX_INLINE_IMAGE_BYTES:
                continue
            mime = _detect_mime(candidate, raw)
            if mime not in _IMAGE_MIMES:
                continue
            return {
                "type": "image",
                "data": base64.b64encode(raw).decode("ascii"),
                "mime_type": mime,
                "resolution": "low",
            }
        except Exception:
            continue
    return None


def _read_local_video_block(item: dict[str, Any]) -> dict[str, Any] | None:
    rel = str(item.get("video_local") or "").strip()
    if not rel:
        return None
    root = active_media_dir()
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    try:
        size = candidate.stat().st_size
        if size <= 0 or size > _MAX_INLINE_VIDEO_BYTES:
            return None
        raw = candidate.read_bytes()
        mime = _detect_mime(candidate, raw)
        if mime not in _VIDEO_MIMES:
            mime = "video/mp4"
        return {
            "type": "video",
            "data": base64.b64encode(raw).decode("ascii"),
            "mime_type": mime,
            "resolution": "low",
        }
    except Exception:
        return None


def _post_decisions(
    api_key: str,
    input_payload: str | list[dict[str, Any]],
    questions: dict[str, dict[str, Any]],
    timeout: float = 25.0,
) -> tuple[dict[str, Any], float]:
    t0 = time.perf_counter()
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.post(
            DECISIONS_URL,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
            json={
                "model": DECISION_MODEL,
                "input": input_payload,
                "questions": questions,
            },
        )
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
    return resp.json(), latency_ms


def probe_decision_api(override_key: str = "", timeout: float = 15.0) -> dict[str, Any]:
    """Quick low-token connectivity test for the Settings modal."""
    key, src, src_label = resolve_decision_api_key(override_key=override_key)
    if not key:
        return {
            "ok": False,
            "source": src,
            "source_label": src_label,
            "error": "未检测到可用 API Key。请填写 Google AI Studio Key，或在「1. 服务商接入」中配置 Google Gemini。",
        }
    try:
        data, latency_ms = _post_decisions(
            key,
            "Godot 4 实时光照与法线贴图教程",
            {
                "is_tech": {
                    "type": "noul",
                    "instructions": "Is this a technical or tutorial topic?",
                }
            },
            timeout=timeout,
        )
        ans = (data.get("answers") or {}).get("is_tech") or {}
        usage = data.get("usage") or {}
        return {
            "ok": True,
            "model": DECISION_MODEL,
            "source": src,
            "source_label": src_label,
            "latency_ms": latency_ms,
            "input_tokens": usage.get("total_input_tokens", 0),
            "output_tokens": usage.get("total_output_tokens", 0),
            "sample_prob": round(float(ans.get("noul", 0.0)), 4),
        }
    except Exception as e:
        return {
            "ok": False,
            "source": src,
            "source_label": src_label,
            "error": str(e),
        }


def triage_item_with_decision(
    item: dict[str, Any],
    cat_labels: list[str],
    *,
    force: bool = False,
    timeout: float = 25.0,
) -> dict[str, Any] | None:
    """Run calibrated 3-question triage (category, verdict, needs_deep_analysis) via Gemini Decision 1.

    Returns None whenever disabled, unconfigured, or on transient failure.
    """
    from backend.llm.settings import load_ai_settings

    settings = load_ai_settings()
    dt = settings.get("decision_triage") or {}
    if not force and not dt.get("enabled"):
        return None
    key, src, _ = resolve_decision_api_key(settings)
    if not key:
        return None

    clean_cats = [c for c in cat_labels if c and c != "待归类"]
    if len(clean_cats) < 2:
        return None

    user_profile = (settings.get("user_profile") or "").strip()
    profile_hint = f"\n用户关注背景：{user_profile[:300]}" if user_profile else ""

    text_block = (
        f"作者：@{item.get('author') or '未知'}\n"
        f"来源：{item.get('source') or ''} / 收藏夹：{item.get('collection_name') or '默认'}\n"
        f"类型：{item.get('media_type') or 'video'}\n"
        f"标题：{item.get('title') or ''}\n"
        f"正文：{item.get('desc') or ''}\n"
        f"点赞：{item.get('like_count', 0)} · 收藏：{item.get('collect_count', 0)}"
        f"{profile_hint}"
    )

    blocks: list[dict[str, Any]] = [{"type": "text", "text": text_block}]
    used_media = "text"

    if dt.get("use_video"):
        vblk = _read_local_video_block(item)
        if vblk:
            blocks.append(vblk)
            used_media = "video"

    if used_media == "text":
        img_paths: list[str] = []
        if item.get("images_local"):
            img_paths = list(item["images_local"])[:2]
        elif item.get("cover_local"):
            img_paths = [str(item["cover_local"])]
        for rel in img_paths:
            iblk = _read_local_image_block(rel)
            if iblk:
                blocks.append(iblk)
                used_media = "image"

    input_payload: str | list[dict[str, Any]] = text_block if len(blocks) == 1 else blocks

    questions: dict[str, dict[str, Any]] = {
        "category": {
            "type": "choice",
            "instructions": "根据抖音作品的标题、正文与画面内容，从候选分类中选出最匹配的一个主分类。",
            "criteria": {c: "" for c in clean_cats},
        },
        "verdict": {
            "type": "choice",
            "instructions": "判断这条作品对技术/创作/效率知识库的参考与实操价值。",
            "criteria": {
                "try": "具体实用教程、开源项目、工具工作流或方法技巧，值得动手实操或试用",
                "reference": "有知识、设计审美、行业动态或架构思路参考价值，适合留档查阅",
                "skip_installed": "水帖、营销号标题党、泛泛而谈或信息密度极低，可直接跳过",
                "entertainment": "纯生活日常、萌宠、搞笑、影视解说、美食探店、娱乐消费类内容",
            },
        },
        "needs_deep_analysis": {
            "type": "noul",
            "instructions": "这条作品是否包含具体项目名、方法步骤或较高信息密度，值得再交给深度大模型生成详细拆解与建议？",
            "criteria": {
                "true_description": "包含具体工具、代码、工作流、设计方法或可复现知识点，值得深度拆解",
                "false_description": "纯娱乐、情绪吐槽、简单展示或信息量很少，仅保留精准分类即可",
            },
        },
    }

    try:
        data, latency_ms = _post_decisions(key, input_payload, questions, timeout=timeout)
    except Exception:
        return None

    answers = data.get("answers") or {}
    cat_ans = answers.get("category") or {}
    ver_ans = answers.get("verdict") or {}
    deep_ans = answers.get("needs_deep_analysis") or {}

    cat = str(cat_ans.get("choice") or "").strip()
    if cat not in clean_cats:
        cat = clean_cats[0]
    verdict = str(ver_ans.get("choice") or "reference").strip()
    if verdict not in ("try", "reference", "skip_installed", "entertainment"):
        verdict = "reference"

    deep_prob = float(deep_ans.get("noul", 0.5))
    usage = data.get("usage") or {}
    return {
        "category": cat,
        "category_confidence": round(float(cat_ans.get("confidence") or 0.0), 4),
        "category_probabilities": cat_ans.get("probabilities") or {},
        "verdict": verdict,
        "verdict_confidence": round(float(ver_ans.get("confidence") or 0.0), 4),
        "needs_deep_analysis": deep_prob >= 0.45,
        "deep_probability": round(deep_prob, 4),
        "used_media": used_media,
        "key_source": src,
        "latency_ms": latency_ms,
        "input_tokens": usage.get("total_input_tokens", 0),
        "output_tokens": usage.get("total_output_tokens", 0),
    }
