"""Unified OpenAI-compatible provider client (cloud & local) + optional local CLI agent."""
from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Iterator

import httpx

from backend.llm.settings import (
    find_optional_cli_bin,
    get_provider,
    load_ai_settings,
    normalize_openai_base,
    save_ai_settings,
)

_CLI_MODELS_CACHE: tuple[float, list[dict[str, str]]] = (0.0, [])

TOOL_LABELS_ZH = {
    "view_file": "读取文件",
    "read_file": "读取文件",
    "list_dir": "浏览目录",
    "find_by_name": "查找文件",
    "grep_search": "检索代码",
    "run_command": "执行命令",
    "search_web": "联网搜索",
    "read_url_content": "读取网页",
    "write_to_file": "写入文件",
    "replace_file_content": "编辑文件",
    "call_mcp_tool": "调用工具",
}


def fetch_provider_models(base_url: str, api_key: str = "", provider_id: str = "") -> list[str]:
    """Fetch available models from any OpenAI-compatible `/models` endpoint (local or cloud)."""
    norm = normalize_openai_base(base_url)
    if not norm:
        raise ValueError("请先填写服务商 Base URL")

    effective_key = (api_key or "").strip()
    if (not effective_key or effective_key == "__KEEP__") and provider_id:
        existing = get_provider(provider_id)
        if existing:
            effective_key = existing.get("api_key", "")

    headers = {"Accept": "application/json"}
    if effective_key:
        headers["Authorization"] = f"Bearer {effective_key}"

    url = f"{norm}/models"
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(url, headers=headers)
    except httpx.ConnectError as e:
        raise RuntimeError(
            f"无法连接到 {norm}（连接被拒绝或域名不可达），请确认服务已启动且地址端口正确"
        ) from e
    except httpx.TimeoutException as e:
        raise RuntimeError(f"连接 {norm} 超时（15 秒），请检查网络或代理设置") from e
    except httpx.HTTPError as e:
        raise RuntimeError(f"网络请求失败：{e}") from e

    if r.status_code in (401, 403):
        raise RuntimeError(f"鉴权失败（HTTP {r.status_code}），请检查 API Key 是否填写正确且有效")
    if r.status_code == 404:
        raise RuntimeError(f"接口返回 404（{url}），请检查 Base URL 是否需要以 /v1 结尾")
    if r.status_code != 200:
        raise RuntimeError(f"拉取模型失败（HTTP {r.status_code}）：{r.text[:160]}")
    try:
        data = r.json()
    except Exception as e:
        raise RuntimeError("接口未返回合法 JSON，请确认该地址兼容 OpenAI /models 协议") from e

    raw_items = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not raw_items and isinstance(data, dict) and isinstance(data.get("models"), list):
        raw_items = data["models"]

    ids: list[str] = []
    seen: set[str] = set()
    for entry in raw_items or []:
        mid = entry.get("id") or entry.get("name") if isinstance(entry, dict) else str(entry)
        mid = str(mid or "").strip()
        if mid and mid not in seen:
            seen.add(mid)
            ids.append(mid)
    ids.sort()

    # Persist fetched models into provider cache if provider_id exists
    if provider_id and ids:
        s = load_ai_settings()
        changed = False
        for p in s["providers"]:
            if p["id"] == provider_id:
                p["cached_models"] = ids[:200]
                changed = True
                break
        if changed:
            save_ai_settings({"providers": s["providers"]})
    return ids


def probe_provider(base_url: str, api_key: str = "", provider_id: str = "") -> dict[str, Any]:
    try:
        models = fetch_provider_models(base_url, api_key=api_key, provider_id=provider_id)
        return {"online": True, "models": models, "count": len(models)}
    except Exception as e:
        return {"online": False, "models": [], "count": 0, "error": str(e)}


def complete_openai(
    provider: dict[str, Any],
    model: str,
    messages: list[dict[str, Any]],
    temperature: float = 0.25,
    max_tokens: int = 1000,
    timeout: float = 90.0,
) -> str:
    base = normalize_openai_base(provider.get("base_url", ""))
    if not base or not model:
        raise RuntimeError("请先在设置中配置有效的模型服务商与模型 ID")
    url = f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if provider.get("api_key"):
        headers["Authorization"] = f"Bearer {provider['api_key']}"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, headers=headers, json=payload)
        if resp.status_code != 200:
            raise RuntimeError(f"模型接口返回 HTTP {resp.status_code}：{resp.text[:220]}")
        data = resp.json()
    reply = (data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
    if not reply:
        raise RuntimeError("模型返回内容为空")
    return reply


def stream_openai(
    provider: dict[str, Any],
    model: str,
    messages: list[dict[str, Any]],
    temperature: float = 0.35,
    max_tokens: int = 1800,
) -> Iterator[dict[str, Any]]:
    base = normalize_openai_base(provider.get("base_url", ""))
    if not base or not model:
        raise RuntimeError("请先在设置中配置有效的模型服务商与模型 ID")
    url = f"{base}/chat/completions"
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if provider.get("api_key"):
        headers["Authorization"] = f"Bearer {provider['api_key']}"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
    }
    engine_tag = f"{provider['id']}::{model}"
    yield {"type": "meta", "engine": engine_tag, "provider_name": provider["name"], "model": model, "conversation_id": ""}

    timeout = httpx.Timeout(connect=12.0, read=180.0, write=30.0, pool=12.0)
    full_parts: list[str] = []
    with httpx.Client(timeout=timeout) as client:
        with client.stream("POST", url, headers=headers, json=payload) as resp:
            if resp.status_code != 200:
                body = resp.read().decode("utf-8", errors="ignore")[:240]
                raise RuntimeError(f"模型接口返回 HTTP {resp.status_code}：{body}")
            ctype = (resp.headers.get("content-type") or "").lower()
            if "application/json" in ctype:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                text = (data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                if text:
                    full_parts.append(text)
                    yield {"type": "delta", "text": text}
            else:
                for raw_line in resp.iter_lines():
                    line = (raw_line or "").strip()
                    if not line or line.startswith(":") or not line.startswith("data:"):
                        continue
                    chunk_str = line[5:].strip()
                    if chunk_str == "[DONE]":
                        break
                    try:
                        evt = json.loads(chunk_str)
                    except Exception:
                        continue
                    choices = evt.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    piece = delta.get("content")
                    if piece:
                        full_parts.append(piece)
                        yield {"type": "delta", "text": piece}

    final_text = "".join(full_parts).strip()
    if not final_text:
        raise RuntimeError("模型未返回任何内容")
    yield {"type": "result", "engine": engine_tag, "text": final_text, "conversation_id": ""}


def list_cli_agent_models(force: bool = False) -> list[dict[str, str]]:
    global _CLI_MODELS_CACHE
    now = time.time()
    if not force and _CLI_MODELS_CACHE[1] and (now - _CLI_MODELS_CACHE[0] < 300):
        return _CLI_MODELS_CACHE[1]
    cli_bin = find_optional_cli_bin()
    if not cli_bin:
        return []
    try:
        proc = subprocess.run([cli_bin, "models"], capture_output=True, text=True, timeout=12)
        models: list[dict[str, str]] = []
        for line in proc.stdout.splitlines():
            s = line.strip()
            if not s or s.lower().startswith("fetching") or s.startswith("---"):
                continue
            parts = s.split("\t", 1)
            if len(parts) == 2:
                models.append({"id": parts[0].strip(), "label": parts[1].strip()})
            else:
                cols = s.split(None, 1)
                if cols and "-" in cols[0]:
                    models.append({"id": cols[0].strip(), "label": cols[1].strip() if len(cols) > 1 else cols[0].strip()})
        if models:
            _CLI_MODELS_CACHE = (now, models)
        return models
    except Exception:
        return _CLI_MODELS_CACHE[1]


def _format_tool_detail(tool_info: dict[str, Any] | None) -> str:
    params = (tool_info or {}).get("parameters") or {}
    if not isinstance(params, dict):
        return ""
    for k in ("CommandLine", "Path", "TargetFile", "AbsolutePath", "Query", "Url", "SearchPath", "toolSummary"):
        v = params.get(k)
        if isinstance(v, str) and v.strip():
            s = v.strip().replace("\n", " ")
            return s if len(s) <= 44 else s[:43] + "…"
    return ""


def complete_cli_agent_prompt(
    prompt: str,
    model_override: str = "",
    timeout: float = 180.0,
) -> str:
    """One-shot non-session prompt execution via user-configured local stream-json CLI agent."""
    cli_bin = find_optional_cli_bin()
    if not cli_bin:
        raise RuntimeError("未配置本机 CLI Agent（需在环境变量 DOUYIN_BUTLER_CLI_BIN 中指定）")
    s = load_ai_settings()
    cli_model = (model_override or s.get("cli_agent_model") or "").strip()
    timeout_sec = max(60, int(timeout))
    cmd = [cli_bin, "-p", prompt, "--output-format", "stream-json", "--print-timeout", f"{timeout_sec}s"]
    if cli_model:
        cmd.extend(["--model", cli_model])

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        cwd=str(Path.home()),
    )
    stderr_lines: list[str] = []

    def _drain_stderr() -> None:
        if not proc.stderr:
            return
        for l in proc.stderr:
            stderr_lines.append(l.strip())

    t_err = threading.Thread(target=_drain_stderr, daemon=True)
    t_err.start()

    full_parts: list[str] = []
    result_response = ""
    result_status = ""
    result_error = ""
    try:
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.strip()
            if not line or not line.startswith("{"):
                continue
            try:
                evt = json.loads(line)
            except Exception:
                continue
            etype = evt.get("event")
            if etype == "step_update":
                su = evt.get("step_update") or {}
                if (su.get("step_type") or "") == "agent_response":
                    delta = su.get("text_delta")
                    if isinstance(delta, str) and delta:
                        full_parts.append(delta)
            elif etype == "result":
                res = evt.get("result") or {}
                result_status = str(res.get("status") or "")
                result_response = str(res.get("response") or "")
                result_error = str(res.get("error") or "")
        proc.wait(timeout=10)
        t_err.join(timeout=2)
    finally:
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                proc.kill()

    if result_status and result_status != "SUCCESS":
        raise RuntimeError(result_error or " ".join(stderr_lines[-3:]) or f"CLI Agent 返回状态 {result_status}")
    final_text = "".join(full_parts).strip() or result_response.strip()
    if not final_text:
        raise RuntimeError("CLI Agent 未返回文本内容")
    return final_text


def stream_cli_agent_chat(
    item: dict[str, Any],
    history: list[dict[str, Any]],
    user_message: str,
    model_override: str = "",
) -> Iterator[dict[str, Any]]:
    """Optional streaming integration for a user-configured local stream-json CLI agent."""
    cli_bin = find_optional_cli_bin()
    if not cli_bin:
        raise RuntimeError("未配置本机 CLI Agent（需在环境变量 DOUYIN_BUTLER_CLI_BIN 中指定），请切换为云端或本地模型")

    s = load_ai_settings()
    cli_model = (model_override or s.get("cli_agent_model") or "").strip()
    bound_id = (item.get("cli_session_id") or "").strip()
    resumed = bool(bound_id)

    if resumed:
        prompt = user_message
    else:
        projs = "、".join(item.get("ai_projects") or []) or "无"
        user_profile = (s.get("user_profile") or "").strip()
        prior_lines = "\n".join(
            f"- {'用户' if m['role'] == 'user' else '助手'}：{m['content'][:280]}"
            for m in history[-6:]
            if not str(m.get("engine") or "").startswith("cli:")
        )
        prompt = (
            f"这是 Douyin Butler 为这条收藏视频绑定的专属上下文会话，后续追问会在同一会话内继续。\n"
            + (f"\n用户自填背景信息：\n{user_profile}\n" if user_profile else "")
            + f"\n视频信息：\n"
            f"- 标题：{item.get('title') or '无'}\n"
            f"- 作者：@{item.get('author') or '未知'} · 分类：{item.get('category') or '待归类'}\n"
            f"- 链接：{item.get('share_url') or '无'}\n"
            f"- 原帖文案：{item.get('desc') or '无'}\n"
            f"- AI 摘要：{item.get('ai_summary') or '无'}\n"
            f"- 行动建议：{item.get('ai_advice') or '无'}\n"
            f"- 提及项目：{projs}\n"
            f"- 个人备注：{item.get('user_note') or '无'}\n"
            + (f"\n此前聊天记录：\n{prior_lines}\n" if prior_lines else "")
            + f"\n用户问题：{user_message}"
        )

    cmd = [cli_bin, "-p", prompt, "--output-format", "stream-json", "--print-timeout", "8m"]
    if bound_id:
        cmd.extend(["--conversation", bound_id])
    if cli_model:
        cmd.extend(["--model", cli_model])

    engine_tag = f"cli:local:{cli_model}" if cli_model else "cli:local"
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        cwd=str(Path.home()),
    )
    stderr_lines: list[str] = []

    def _drain_stderr() -> None:
        if not proc.stderr:
            return
        for l in proc.stderr:
            stderr_lines.append(l.strip())

    t_err = threading.Thread(target=_drain_stderr, daemon=True)
    t_err.start()

    conv_id = bound_id
    full_parts: list[str] = []
    result_response = ""
    result_status = ""
    result_error = ""

    try:
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.strip()
            if not line or not line.startswith("{"):
                continue
            try:
                evt = json.loads(line)
            except Exception:
                continue
            etype = evt.get("event")
            if etype == "init":
                cid = str(evt.get("conversation_id") or "").strip()
                if cid:
                    conv_id = cid
                yield {"type": "meta", "engine": engine_tag, "conversation_id": conv_id, "resumed": resumed}
            elif etype == "step_update":
                su = evt.get("step_update") or {}
                cid = str(su.get("conversation_id") or "").strip()
                if cid and not conv_id:
                    conv_id = cid
                stype = su.get("step_type") or ""
                if stype == "tool":
                    tname = str(su.get("tool_name") or (su.get("tool_info") or {}).get("name") or "tool")
                    yield {
                        "type": "step",
                        "tool_name": tname,
                        "label": TOOL_LABELS_ZH.get(tname, tname),
                        "detail": _format_tool_detail(su.get("tool_info")),
                        "state": su.get("state") or "",
                    }
                elif stype == "agent_response":
                    delta = su.get("text_delta")
                    if isinstance(delta, str) and delta:
                        full_parts.append(delta)
                        yield {"type": "delta", "text": delta}
            elif etype == "result":
                res = evt.get("result") or {}
                cid = str(res.get("conversation_id") or "").strip()
                if cid:
                    conv_id = cid
                result_status = str(res.get("status") or "")
                result_response = str(res.get("response") or "")
                result_error = str(res.get("error") or "")

        proc.wait(timeout=10)
        t_err.join(timeout=2)
    finally:
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                proc.kill()

    if result_status and result_status != "SUCCESS":
        err_msg = result_error or " ".join(stderr_lines[-3:]) or f"CLI Agent 返回状态 {result_status}"
        raise RuntimeError(err_msg)

    final_text = "".join(full_parts).strip() or result_response.strip()
    if not final_text:
        err_hint = " ".join(l for l in stderr_lines if l and not l.startswith("warning:"))[:220]
        raise RuntimeError(err_hint or "CLI Agent 未返回文本内容")

    if not full_parts and final_text:
        yield {"type": "delta", "text": final_text}

    yield {"type": "result", "engine": engine_tag, "text": final_text, "conversation_id": conv_id}
