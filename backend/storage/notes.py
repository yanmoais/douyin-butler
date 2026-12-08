"""Markdown note exporter for synced Douyin items."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from backend.config import NOTES_DIR


def export_markdown_note(item: dict[str, Any]) -> None:
    """Write a clean, portable Markdown summary note for an item."""
    if item.get("is_demo"):
        return
    try:
        cat_safe = re.sub(r'[\\/:*?"<>|]+', "_", item.get("category") or "待归类")
        cat_dir = NOTES_DIR / cat_safe
        cat_dir.mkdir(parents=True, exist_ok=True)
        day = (item.get("synced_at") or datetime.now().strftime("%Y-%m-%d"))[:10]
        fname = f"{day}_{item['aweme_id']}.md"
        tags = ", ".join(item.get("subtags") or [])
        projects = "\n".join(f"- {p}" for p in (item.get("ai_projects") or [])) or "- 无"
        md = f"""# {item.get('title') or item.get('desc', '')[:40] or item['aweme_id']}

- 作者：@{item.get('author') or '未知'}
- 来源：{item.get('source')} {('· ' + item['collection_name']) if item.get('collection_name') else ''}
- 分类：{item.get('category')}
- 评级：{item.get('ai_verdict')} / 状态：{item.get('status')}
- 原链：{item.get('share_url')}
- 标签：{tags or '无'}

## 核心摘要

{item.get('ai_summary') or '暂未分析'}

## 提及项目与工具

{projects}

## 行动建议

{item.get('ai_advice') or '暂无建议'}

## 原始文案

{item.get('desc') or '无'}

## 个人备注

{item.get('user_note') or '无'}
"""
        (cat_dir / fname).write_text(md, encoding="utf-8")
    except Exception:
        pass
