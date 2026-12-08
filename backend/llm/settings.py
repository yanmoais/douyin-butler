"""Provider registry & dual-route model settings (local + cloud, 0600 persisted).

Users can freely add any number of local (Ollama, LM Studio, vLLM, llama.cpp, LocalAI)
or cloud (OpenAI, Gemini, DeepSeek, OpenRouter, SiliconFlow, custom OpenAI-compatible
gateways) providers, fetch their live model lists, and pick separate models for:
  1. Batch classification & summarization (`analysis_route`)
  2. Interactive video Q&A chat (`chat_route`)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from backend.config import SETTINGS_FILE

PROVIDER_PRESETS: list[dict[str, Any]] = [
    {
        "preset_id": "ollama",
        "name": "Ollama",
        "kind": "local",
        "base_url": "http://127.0.0.1:11434/v1",
        "requires_key": False,
        "supports_vision": True,
        "placeholder_model": "qwen2.5:14b / llama3.2-vision",
    },
    {
        "preset_id": "lmstudio",
        "name": "LM Studio",
        "kind": "local",
        "base_url": "http://127.0.0.1:1234/v1",
        "requires_key": False,
        "supports_vision": True,
        "placeholder_model": "本地已加载模型 ID",
    },
    {
        "preset_id": "local-openai",
        "name": "本地 OpenAI 兼容服务（vLLM / llama.cpp / LocalAI）",
        "kind": "local",
        "base_url": "http://127.0.0.1:8000/v1",
        "requires_key": False,
        "supports_vision": True,
        "placeholder_model": "点击拉取本地模型列表",
    },
    {
        "preset_id": "openai",
        "name": "OpenAI",
        "kind": "cloud",
        "base_url": "https://api.openai.com/v1",
        "requires_key": True,
        "supports_vision": True,
        "placeholder_model": "gpt-4o-mini / gpt-4.1",
    },
    {
        "preset_id": "gemini",
        "name": "Google Gemini",
        "kind": "cloud",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "requires_key": True,
        "supports_vision": True,
        "placeholder_model": "gemini-2.5-flash",
    },
    {
        "preset_id": "deepseek",
        "name": "DeepSeek",
        "kind": "cloud",
        "base_url": "https://api.deepseek.com/v1",
        "requires_key": True,
        "supports_vision": False,
        "placeholder_model": "deepseek-chat / deepseek-reasoner",
    },
    {
        "preset_id": "openrouter",
        "name": "OpenRouter",
        "kind": "cloud",
        "base_url": "https://openrouter.ai/api/v1",
        "requires_key": True,
        "supports_vision": True,
        "placeholder_model": "anthropic/claude-sonnet-4",
    },
    {
        "preset_id": "siliconflow",
        "name": "SiliconFlow（硅基流动）",
        "kind": "cloud",
        "base_url": "https://api.siliconflow.cn/v1",
        "requires_key": True,
        "supports_vision": True,
        "placeholder_model": "Qwen/Qwen2.5-72B-Instruct",
    },
    {
        "preset_id": "custom",
        "name": "自定义云端 / 中转接口",
        "kind": "cloud",
        "base_url": "",
        "requires_key": True,
        "supports_vision": True,
        "placeholder_model": "填入任意 OpenAI 兼容模型 ID",
    },
]


def normalize_openai_base(raw_url: str) -> str:
    u = (raw_url or "").strip().rstrip("/")
    if not u:
        return ""
    if u.endswith("/chat/completions"):
        u = u[: -len("/chat/completions")].rstrip("/")
    elif u.endswith("/models"):
        u = u[: -len("/models")].rstrip("/")
    parsed = urlparse(u)
    if not parsed.scheme:
        u = "http://" + u
        parsed = urlparse(u)
    if parsed.path in ("", "/"):
        u = u.rstrip("/") + "/v1"
    return u


def mask_secret(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "•" * len(k)
    return f"{k[:4]}••••{k[-4:]}"


CLI_PROVIDER_ID = "cli:local"


def get_cli_agent_name() -> str:
    return os.environ.get("DOUYIN_BUTLER_CLI_NAME", "").strip() or "本机 CLI Agent"


def build_cli_provider() -> dict[str, Any]:
    return {
        "id": CLI_PROVIDER_ID,
        "name": get_cli_agent_name(),
        "kind": "cli",
        "base_url": "",
        "api_key": "",
        "supports_vision": False,
        "enabled": True,
        "cached_models": [],
    }


def is_route_configured(prov: dict[str, Any] | None, model: str) -> bool:
    return bool(prov and (prov.get("kind") == "cli" or bool(model)))


def find_optional_cli_bin() -> str | None:
    """Optionally detect a user-configured stream-json CLI agent via DOUYIN_BUTLER_CLI_BIN."""
    raw = os.environ.get("DOUYIN_BUTLER_CLI_BIN", "").strip()
    if not raw:
        return None
    found = shutil.which(raw)
    if found:
        return found
    candidate = Path(raw).expanduser()
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return None


def _default_settings() -> dict[str, Any]:
    providers: list[dict[str, Any]] = [
        {
            "id": "ollama",
            "name": "Ollama",
            "kind": "local",
            "base_url": "http://127.0.0.1:11434/v1",
            "api_key": "",
            "supports_vision": True,
            "enabled": True,
            "cached_models": [],
        }
    ]
    env_url = normalize_openai_base(os.environ.get("DOUYIN_BUTLER_LLM_BASE_URL", ""))
    env_key = os.environ.get("DOUYIN_BUTLER_LLM_API_KEY", "").strip()
    env_model = os.environ.get("DOUYIN_BUTLER_LLM_MODEL", "").strip()

    analysis_route = {"provider_id": "", "model": ""}
    chat_route = {"provider_id": "", "model": ""}

    if env_url:
        is_local = any(h in env_url for h in ("127.0.0.1", "localhost", "0.0.0.0"))
        providers.insert(
            0,
            {
                "id": "env-default",
                "name": "环境变量默认服务" if not is_local else "本地兼容服务",
                "kind": "local" if is_local else "cloud",
                "base_url": env_url,
                "api_key": env_key,
                "supports_vision": True,
                "enabled": True,
                "cached_models": [env_model] if env_model else [],
            },
        )
        if env_model:
            analysis_route = {"provider_id": "env-default", "model": env_model}
            chat_route = {"provider_id": "env-default", "model": env_model}

    env_dt_enabled = (os.environ.get("DOUYIN_BUTLER_DECISION_ENABLED") or "").strip().lower() in (
        "1", "true", "yes", "on",
    )

    return {
        "schema_version": 2,
        "providers": providers,
        "analysis_route": analysis_route,
        "chat_route": chat_route,
        "decision_triage": {
            "enabled": env_dt_enabled,
            "api_key": "",
            "skip_low_value_deep": True,
            "use_video": False,
        },
        "assistant_name": "AI 助手",
        "user_profile": "",
        "enable_cli_agent": False,
        "cli_agent_model": "",
    }


def _slugify_id(name: str, existing: set[str]) -> str:
    base = re.sub(r"[^a-zA-Z0-9_-]+", "-", (name or "provider").strip().lower()).strip("-") or "provider"
    if base not in existing:
        return base
    i = 2
    while f"{base}-{i}" in existing:
        i += 1
    return f"{base}-{i}"


def load_ai_settings() -> dict[str, Any]:
    base = _default_settings()
    if not SETTINGS_FILE.is_file():
        return base
    try:
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return base
        if "providers" not in raw:
            return base
        providers: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for item in raw.get("providers") or []:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "").strip()
            if not pid or pid in seen_ids:
                pid = _slugify_id(str(item.get("name") or "provider"), seen_ids)
            seen_ids.add(pid)
            providers.append(
                {
                    "id": pid,
                    "name": str(item.get("name") or pid).strip(),
                    "kind": "local" if str(item.get("kind") or "").lower() == "local" else "cloud",
                    "base_url": normalize_openai_base(str(item.get("base_url") or "")),
                    "api_key": str(item.get("api_key") or "").strip(),
                    "supports_vision": bool(item.get("supports_vision", True)),
                    "enabled": bool(item.get("enabled", True)),
                    "cached_models": [str(m).strip() for m in (item.get("cached_models") or []) if str(m).strip()][:200],
                }
            )
        if not providers:
            providers = base["providers"]
        raw_dt = raw.get("decision_triage") if isinstance(raw.get("decision_triage"), dict) else {}
        base_dt = base["decision_triage"]
        out = {
            "schema_version": 2,
            "providers": providers,
            "analysis_route": {
                "provider_id": str((raw.get("analysis_route") or {}).get("provider_id") or "").strip(),
                "model": str((raw.get("analysis_route") or {}).get("model") or "").strip(),
            },
            "chat_route": {
                "provider_id": str((raw.get("chat_route") or {}).get("provider_id") or "").strip(),
                "model": str((raw.get("chat_route") or {}).get("model") or "").strip(),
            },
            "decision_triage": {
                "enabled": bool(raw_dt.get("enabled", base_dt["enabled"])),
                "api_key": str(raw_dt.get("api_key") or "").strip(),
                "skip_low_value_deep": bool(raw_dt.get("skip_low_value_deep", True)),
                "use_video": bool(raw_dt.get("use_video", False)),
            },
            "assistant_name": str(raw.get("assistant_name") or "AI 助手").strip() or "AI 助手",
            "user_profile": str(raw.get("user_profile") or "").strip(),
            "enable_cli_agent": bool(raw.get("enable_cli_agent", False)),
            "cli_agent_model": str(raw.get("cli_agent_model") or "").strip(),
        }
        return out
    except Exception:
        return base


def _write_settings(data: dict[str, Any]) -> None:
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except Exception:
        pass
    tmp.replace(SETTINGS_FILE)


def save_ai_settings(patch: dict[str, Any]) -> dict[str, Any]:
    cur = load_ai_settings()
    old_keys = {p["id"]: p.get("api_key", "") for p in cur.get("providers") or []}

    if isinstance(patch.get("providers"), list):
        new_providers: list[dict[str, Any]] = []
        seen: set[str] = set()
        for raw in patch["providers"]:
            if not isinstance(raw, dict):
                continue
            pid = str(raw.get("id") or "").strip()
            if not pid or pid in seen:
                pid = _slugify_id(str(raw.get("name") or "provider"), seen)
            seen.add(pid)
            raw_key = raw.get("api_key")
            if raw_key is None or str(raw_key).strip() == "__KEEP__":
                api_key = old_keys.get(pid, "")
            elif str(raw_key).strip() == "__CLEAR__":
                api_key = ""
            else:
                api_key = str(raw_key).strip()
            new_providers.append(
                {
                    "id": pid,
                    "name": str(raw.get("name") or pid).strip(),
                    "kind": "local" if str(raw.get("kind") or "").lower() == "local" else "cloud",
                    "base_url": normalize_openai_base(str(raw.get("base_url") or "")),
                    "api_key": api_key,
                    "supports_vision": bool(raw.get("supports_vision", True)),
                    "enabled": bool(raw.get("enabled", True)),
                    "cached_models": [str(m).strip() for m in (raw.get("cached_models") or []) if str(m).strip()][:200],
                }
            )
        if new_providers:
            cur["providers"] = new_providers

    for route_key in ("analysis_route", "chat_route"):
        if isinstance(patch.get(route_key), dict):
            cur[route_key] = {
                "provider_id": str(patch[route_key].get("provider_id") or "").strip(),
                "model": str(patch[route_key].get("model") or "").strip(),
            }

    if isinstance(patch.get("decision_triage"), dict):
        old_dt = cur.get("decision_triage") or {}
        dt_patch = patch["decision_triage"]
        raw_dt_key = dt_patch.get("api_key")
        if raw_dt_key is None or str(raw_dt_key).strip() == "__KEEP__":
            dt_key = str(old_dt.get("api_key") or "").strip()
        elif str(raw_dt_key).strip() == "__CLEAR__":
            dt_key = ""
        else:
            dt_key = str(raw_dt_key).strip()
        cur["decision_triage"] = {
            "enabled": bool(dt_patch.get("enabled", old_dt.get("enabled", False))),
            "api_key": dt_key,
            "skip_low_value_deep": bool(dt_patch.get("skip_low_value_deep", old_dt.get("skip_low_value_deep", True))),
            "use_video": bool(dt_patch.get("use_video", old_dt.get("use_video", False))),
        }

    if "assistant_name" in patch and patch["assistant_name"] is not None:
        cur["assistant_name"] = str(patch["assistant_name"]).strip() or "AI 助手"
    if "user_profile" in patch and patch["user_profile"] is not None:
        cur["user_profile"] = str(patch["user_profile"]).strip()[:2000]
    if "enable_cli_agent" in patch and patch["enable_cli_agent"] is not None:
        cur["enable_cli_agent"] = bool(patch["enable_cli_agent"])
    if "cli_agent_model" in patch and patch["cli_agent_model"] is not None:
        cur["cli_agent_model"] = str(patch["cli_agent_model"]).strip()

    if find_optional_cli_bin() and (
        cur["analysis_route"].get("provider_id") == CLI_PROVIDER_ID
        or cur["chat_route"].get("provider_id") == CLI_PROVIDER_ID
    ):
        cur["enable_cli_agent"] = True

    _write_settings(cur)
    return get_public_ai_settings()


def get_provider(provider_id: str) -> dict[str, Any] | None:
    if provider_id == CLI_PROVIDER_ID and find_optional_cli_bin():
        return build_cli_provider()
    s = load_ai_settings()
    for p in s.get("providers") or []:
        if p["id"] == provider_id:
            return p
    return None


def resolve_route(route_name: str = "analysis_route") -> tuple[dict[str, Any] | None, str]:
    s = load_ai_settings()
    route = s.get(route_name) or {}
    pid = (route.get("provider_id") or "").strip()
    model = (route.get("model") or "").strip()
    if pid == CLI_PROVIDER_ID:
        if find_optional_cli_bin():
            cli_model = model or (s.get("cli_agent_model") or "").strip()
            return build_cli_provider(), cli_model
        return None, ""
    if pid and model:
        prov = next((p for p in s["providers"] if p["id"] == pid and p.get("enabled") and p.get("base_url")), None)
        if prov:
            return prov, model
    # Fallback: pick first enabled provider that has a cached model
    for p in s["providers"]:
        if p.get("enabled") and p.get("base_url") and p.get("cached_models"):
            return p, p["cached_models"][0]
    return None, ""


def is_analysis_configured() -> bool:
    prov, model = resolve_route("analysis_route")
    return is_route_configured(prov, model)


def get_public_ai_settings() -> dict[str, Any]:
    s = load_ai_settings()
    cli_avail = bool(find_optional_cli_bin())
    public_providers = []
    for p in s["providers"]:
        public_providers.append(
            {
                "id": p["id"],
                "name": p["name"],
                "kind": p["kind"],
                "base_url": p["base_url"],
                "api_key_set": bool(p.get("api_key")),
                "api_key_masked": mask_secret(p.get("api_key", "")),
                "supports_vision": bool(p.get("supports_vision", True)),
                "enabled": bool(p.get("enabled", True)),
                "cached_models": p.get("cached_models") or [],
            }
        )
    a_prov, a_model = resolve_route("analysis_route")
    c_prov, c_model = resolve_route("chat_route")
    cli_in_route = (
        s["analysis_route"].get("provider_id") == CLI_PROVIDER_ID
        or s["chat_route"].get("provider_id") == CLI_PROVIDER_ID
    )
    from backend.llm.decision import resolve_decision_api_key

    dt = s.get("decision_triage") or {}
    eff_dt_key, eff_dt_src, eff_dt_label = resolve_decision_api_key(s)
    dt_public = {
        "enabled": bool(dt.get("enabled", False)),
        "skip_low_value_deep": bool(dt.get("skip_low_value_deep", True)),
        "use_video": bool(dt.get("use_video", False)),
        "api_key_set": bool(dt.get("api_key")),
        "api_key_masked": mask_secret(dt.get("api_key", "")),
        "effective_ready": bool(eff_dt_key),
        "effective_source": eff_dt_src,
        "effective_source_label": eff_dt_label,
        "effective_key_masked": mask_secret(eff_dt_key),
    }

    return {
        "schema_version": 2,
        "providers": public_providers,
        "presets": PROVIDER_PRESETS,
        "analysis_route": s["analysis_route"],
        "chat_route": s["chat_route"],
        "decision_triage": dt_public,
        "effective_analysis": {
            "configured": is_route_configured(a_prov, a_model),
            "provider_id": a_prov["id"] if a_prov else "",
            "provider_name": a_prov["name"] if a_prov else "",
            "provider_kind": a_prov["kind"] if a_prov else "",
            "model": a_model,
        },
        "effective_chat": {
            "configured": is_route_configured(c_prov, c_model),
            "provider_id": c_prov["id"] if c_prov else "",
            "provider_name": c_prov["name"] if c_prov else "",
            "provider_kind": c_prov["kind"] if c_prov else "",
            "model": c_model,
        },
        "assistant_name": s["assistant_name"],
        "user_profile": s["user_profile"],
        "cli_agent_available": cli_avail,
        "cli_agent_name": get_cli_agent_name(),
        "enable_cli_agent": bool(cli_avail and (s["enable_cli_agent"] or cli_in_route)),
        "cli_agent_model": s["cli_agent_model"],
        "updated_ts": int(time.time()),
    }
