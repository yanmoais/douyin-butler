"""Open-source generic content analyzer, heuristic fallback, and chat prompt builder."""
from __future__ import annotations

import base64
import json
import re
from typing import Any

from backend.config import active_media_dir
from backend.llm.decision import triage_item_with_decision
from backend.llm.providers import complete_cli_agent_prompt, complete_openai
from backend.llm.settings import is_route_configured, load_ai_settings, resolve_route
from backend.storage.db import get_overview

STAGE_LABEL_ZH = {
    "unseen": "尚未细看",
    "read": "已了解思路",
    "trying": "正在实操验证",
    "mastered": "已吸收落地",
}


def encode_image_data_url(rel_path: str) -> str | None:
    if not rel_path:
        return None
    full = active_media_dir() / rel_path
    if not full.is_file():
        return None
    try:
        raw = full.read_bytes()
        if len(raw) > 4 * 1024 * 1024:
            return None
        ext = full.suffix.lower().lstrip(".")
        mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext or 'png'}"
        return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    except Exception:
        return None


def heuristic_fallback(item: dict[str, Any]) -> dict[str, Any]:
    """Zero-dependency offline rule classifier when no AI model is configured or reachable."""
    blob = f"{item.get('title', '')} {item.get('desc', '')} {item.get('collection_name', '')}".lower()

    strong_game = [
        "unity", "unreal", "godot", "shader", "ue5", "blender", "独立游戏", "游戏开发",
        "像素风", "肉鸽", "地牢", "法线贴图", "游戏资产", "mmorpg", "素材克隆", "引擎",
    ]
    strong_media = [
        "comfyui", "lora", "flux", "生图", "视频生成", "aigc", "工作流", "sdxl",
        "文生视频", "图生视频", "剪辑", "后期", "特效", "渲染",
    ]
    strong_ai = [
        "qwen", "mlx", "量化", "微调", "蒸馏", "gguf", "推理", "agent", "llm", "claude",
        "codex", "deepseek", "cursor", "vibecoding", "mcp", "开源", "大模型", "ai编程", "ai开发",
    ]
    strong_tool = [
        "插件", "colab", "cli", "github", "skill", "自动化", "脚本", "代码", "编程",
        "效率工具", "本地部署", "docker", "神器", "开源项目",
    ]
    strong_hw = ["显卡", "显存", "nas", "固态", "nvme", "apple silicon", "主板", "散热", "路由器"]
    strong_design = ["游戏ui", "暗色排版", "配色参考", "hud", "字阶", "界面设计", "交互设计", "figma"]
    ent_noise = [
        "布偶", "小猫", "猫咪", "吸猫", "萌宠", "狗狗", "解说", "一口气看懂", "影视",
        "电视剧", "探店", "美食", "咖啡", "搞笑", "整活", "穿搭", "风景", "旅行", "唱歌", "跳舞",
    ]

    if any(k in blob for k in strong_game):
        cat, verdict = "游戏制作", "try"
    elif any(k in blob for k in strong_media):
        cat, verdict = "生图与视频", "try"
    elif any(k in blob for k in strong_ai):
        cat, verdict = "AI与模型调优", "try"
    elif any(k in blob for k in strong_tool):
        cat, verdict = "效率工具与插件", "try"
    elif any(k in blob for k in strong_hw):
        cat, verdict = "硬件与数码", "reference"
    elif any(k in blob for k in strong_design):
        cat, verdict = "设计审美", "reference"
    elif any(k in blob for k in ent_noise):
        cat, verdict = "生活与娱乐", "entertainment"
    elif any(k in blob for k in ["游戏", "关卡", "像素", "建模", "贴图"]):
        cat, verdict = "游戏制作", "reference"
    elif any(k in blob for k in ["模型", "工具", "教程", "开发", "设计", "ui"]):
        cat, verdict = "效率工具与插件", "reference"
    else:
        cat, verdict = "生活与娱乐", "entertainment"

    summary = (item.get("desc") or item.get("title") or "无文案描述")[:140]
    return {
        "category": cat,
        "subtags": [],
        "summary": summary,
        "projects": [],
        "verdict": verdict,
        "advice": "已由内置规则初步归类（配置云端或本地分析模型后，可一键运行深度总结与项目提取）。",
    }


def _triage_to_analysis(item: dict[str, Any], triage: dict[str, Any], skipped_deep: bool = False) -> dict[str, Any]:
    summary = (item.get("desc") or item.get("title") or "无文案描述")[:160]
    verdict = triage["verdict"]
    cat_pct = int(round(float(triage.get("category_confidence") or 0.0) * 100))
    media_zh = {"video": "视频", "image": "封面图", "text": "文本"}.get(triage.get("used_media") or "text", "文本")
    if skipped_deep:
        if verdict == "entertainment":
            advice = f"已由 Gemini Decision 极速分流（{media_zh}，置信度 {cat_pct}%）归类为生活/娱乐内容，已跳过深度模型分析。"
        elif verdict == "skip_installed":
            advice = f"已由 Gemini Decision 极速分流（{media_zh}，置信度 {cat_pct}%）判定信息密度较低，已跳过深度模型分析。"
        else:
            advice = f"已由 Gemini Decision 极速分流（{media_zh}，置信度 {cat_pct}%）快速归类，可随时在详情页点「重新分析」执行深度拆解。"
    else:
        advice = f"已由 Gemini Decision 极速分流（{media_zh}，置信度 {cat_pct}%）精准归类；配置批量分析模型后可进一步生成深度摘要与项目提取。"
    return {
        "category": triage["category"],
        "subtags": [],
        "summary": summary,
        "projects": [],
        "verdict": verdict,
        "advice": advice,
    }


def analyze_item(item: dict[str, Any], timeout: float = 90.0, force_deep: bool = False) -> dict[str, Any]:
    """Two-stage analyzer:
    Stage 1 (optional): Gemini Decision 1 fast multimodal triage (category + verdict + deep gate).
    Stage 2: User-configured analysis LLM for rich summary/projects/advice (or fallback if skipped/unconfigured).
    """
    settings = load_ai_settings()
    dt = settings.get("decision_triage") or {}
    overview = get_overview()
    cat_labels = [c["label"] for c in overview["categories"] if c["label"] != "待归类"]

    triage: dict[str, Any] | None = None
    if not force_deep and dt.get("enabled"):
        triage = triage_item_with_decision(item, cat_labels)

    provider, model = resolve_route("analysis_route")
    deep_configured = is_route_configured(provider, model)

    if triage is not None:
        skip_low = bool(dt.get("skip_low_value_deep", True))
        low_value = triage["verdict"] in ("entertainment", "skip_installed") or (
            not triage.get("needs_deep_analysis", True) and triage["verdict"] != "try"
        )
        if not deep_configured:
            return _triage_to_analysis(item, triage, skipped_deep=False)
        if skip_low and low_value:
            return _triage_to_analysis(item, triage, skipped_deep=True)

    if not deep_configured:
        return heuristic_fallback(item)
    assert provider is not None

    user_profile = (settings.get("user_profile") or "").strip()

    profile_section = f"\n用户自定义背景与设备环境（据此给出更有针对性的建议）：\n{user_profile}\n" if user_profile else ""
    triage_hint = ""
    if triage is not None:
        triage_hint = (
            f"\n前置快速分流参考：建议分类「{triage['category']}」（置信度 {int(triage['category_confidence'] * 100)}%），"
            f"价值倾向「{triage['verdict']}」；若结合正文与画面有更准确判断可自行修正。\n"
        )

    sys_prompt = f"""你是用户的「抖音内容知识管家」，负责把点赞或收藏的抖音视频/图文做精准归类、去噪提炼，并给出客观务实的行动建议。{profile_section}{triage_hint}
可选分类（优先从以下列表中精确选一个）：{', '.join(cat_labels)}

请严格输出合法 JSON（不要 markdown 代码块包裹，不要额外解释），字段如下：
{{
  "category": "上述分类之一",
  "subtags": ["2到4个简短中文或专有名词标签"],
  "summary": "2到3句清晰大白话，说清这条内容具体讲了什么核心方法/工具/知识点，不废话",
  "projects": ["提到的开源项目、插件名、模型名或关键工具，没有则空数组"],
  "verdict": "四选一：try（值得实操试用）| reference（有参考价值，留档即可）| skip_installed（已有更好替代或信息重复，可跳过）| entertainment（娱乐/生活类内容）",
  "advice": "1到2句直白实用的判断：值不值得投入时间尝试、可能有什么坑、或第一步该怎么做"
}}"""

    user_text = (
        f"作者：@{item.get('author') or '未知'}\n"
        f"来源：{item.get('source')} / 收藏夹：{item.get('collection_name') or '默认'}\n"
        f"类型：{item.get('media_type')}\n"
        f"标题：{item.get('title') or ''}\n"
        f"正文：{item.get('desc') or ''}\n"
        f"点赞：{item.get('like_count', 0)} · 收藏：{item.get('collect_count', 0)}"
    )

    content: Any = user_text
    if provider.get("supports_vision"):
        img_paths: list[str] = []
        if item.get("images_local"):
            img_paths = list(item["images_local"])[:4]
        elif item.get("cover_local"):
            img_paths = [item["cover_local"]]
        data_urls = [u for p in img_paths if (u := encode_image_data_url(p))]
        if data_urls:
            parts: list[dict[str, Any]] = [
                {"type": "text", "text": user_text + "\n（附原帖图片/封面，请一并识别图中的文字、项目名和界面细节）"}
            ]
            for du in data_urls:
                parts.append({"type": "image_url", "image_url": {"url": du}})
            content = parts

    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": content},
    ]

    try:
        if provider.get("kind") == "cli":
            cli_prompt = (
                f"{sys_prompt}\n\n"
                f"待分析内容：\n{user_text}\n\n"
                "请直接输出严格合法的 JSON 对象，不要调用工具，不要添加额外解释或代码块标记。"
            )
            raw_text = complete_cli_agent_prompt(cli_prompt, model_override=model, timeout=max(timeout, 120.0))
        else:
            raw_text = complete_openai(provider, model, messages, temperature=0.2, max_tokens=900, timeout=timeout)
        m = re.search(r"\{[\s\S]*\}", raw_text)
        if not m:
            return _triage_to_analysis(item, triage, skipped_deep=False) if triage else heuristic_fallback(item)
        parsed = json.loads(m.group(0))
        cat = str(parsed.get("category") or "").strip()
        if cat not in cat_labels:
            cat = triage["category"] if triage else heuristic_fallback(item)["category"]
        verdict = str(parsed.get("verdict") or (triage["verdict"] if triage else "reference")).strip()
        if verdict not in ("try", "reference", "skip_installed", "entertainment"):
            verdict = triage["verdict"] if triage else "reference"
        return {
            "category": cat,
            "subtags": [str(x).strip() for x in (parsed.get("subtags") or [])[:5] if str(x).strip()],
            "summary": str(parsed.get("summary") or "").strip(),
            "projects": [str(x).strip() for x in (parsed.get("projects") or [])[:6] if str(x).strip()],
            "verdict": verdict,
            "advice": str(parsed.get("advice") or "").strip(),
        }
    except Exception:
        return _triage_to_analysis(item, triage, skipped_deep=False) if triage else heuristic_fallback(item)


def generate_followups(item: dict[str, Any]) -> list[str]:
    projs = item.get("ai_projects") or []
    cat = item.get("category") or ""
    if projs:
        p0 = projs[0]
        return [
            f"「{p0}」的核心原理和本地上手步骤是什么？",
            f"和同类热门开源工具相比，「{p0}」有什么优势或坑点？",
            "帮我把这条视频拆成 3 步可执行实操清单",
        ]
    if cat == "游戏制作":
        return [
            "这条的核心实现原理拆成步骤怎么落地？",
            "在 Godot / Unity / Unreal 中实现类似效果有哪些性能注意点？",
            "帮我整理一份结构化设计参考清单",
        ]
    if cat == "生图与视频":
        return [
            "这套工作流的关键参数和硬件门槛是什么？",
            "怎样复现类似的画面质感与提示词结构？",
            "帮我提炼一套可直接复用的提示词模板",
        ]
    return [
        "帮我提炼这条视频最核心的 3 个可执行要点",
        "这个方案实际落地时有哪些容易踩的坑？",
        "如果我想立刻验证这个想法，第一步该做什么？",
    ]


def build_chat_messages(
    item: dict[str, Any],
    history: list[dict[str, Any]],
    user_message: str,
    attach_cover: bool = False,
) -> list[dict[str, Any]]:
    settings = load_ai_settings()
    assistant_name = settings.get("assistant_name") or "AI 助手"
    user_profile = (settings.get("user_profile") or "").strip()
    stage_zh = STAGE_LABEL_ZH.get(item.get("absorption_stage") or "unseen", "尚未细看")
    projs = "、".join(item.get("ai_projects") or []) or "无明确提取"

    profile_block = f"\n用户自定义背景信息：\n{user_profile}\n" if user_profile else ""
    sys_prompt = f"""你是「{assistant_name}」，正在协助用户一边回看这条抖音视频，一边做深度拆解、原理追问与落地规划。
请直接、客观、清晰地用中文回复，善用小标题、列表和 Markdown 表格让长内容易读，不空话敷衍。{profile_block}
当前视频上下文：
- 标题：{item.get('title') or '无'}
- 作者：@{item.get('author') or '未知'}
- 分类：{item.get('category') or '待归类'} · 当前吸收进度：{stage_zh}
- 原始文案：{item.get('desc') or '无'}
- AI 摘要：{item.get('ai_summary') or '暂未生成'}
- 行动建议：{item.get('ai_advice') or '无'}
- 提及项目/工具：{projs}
- 用户已写笔记：{item.get('user_note') or '无'}"""

    msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    for h in history[-14:]:
        role = h.get("role")
        if role in ("user", "assistant"):
            msgs.append({"role": role, "content": h.get("content", "")})

    user_content: Any = user_message
    if attach_cover and len(history) == 0:
        img_path = (item.get("images_local") or [item.get("cover_local") or ""])[0]
        du = encode_image_data_url(img_path)
        if du:
            user_content = [
                {"type": "text", "text": user_message},
                {"type": "image_url", "image_url": {"url": du}},
            ]
    msgs.append({"role": "user", "content": user_content})
    return msgs
