"""SQLite persistence layer for Douyin Butler (fully schema-compatible with existing DBs)."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from typing import Any

from backend.config import (
    DATA_DIR,
    DB_PATH,
    MEDIA_DIR,
    NOTES_DIR,
    PROFILE_DIR,
    active_media_dir,
    is_media_storage_mounted,
)
from backend.storage.notes import export_markdown_note

DEFAULT_CATEGORIES = [
    ("ai-models", "AI与模型调优", 10),
    ("game-dev", "游戏制作", 20),
    ("media-gen", "生图与视频", 30),
    ("dev-tools", "效率工具与插件", 40),
    ("hardware", "硬件与数码", 50),
    ("design", "设计审美", 60),
    ("lifestyle", "生活与娱乐", 70),
    ("uncategorized", "待归类", 99),
]


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    active_media_dir()
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)


def get_conn() -> sqlite3.Connection:
    ensure_dirs()
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS categories (
                slug TEXT PRIMARY KEY,
                label TEXT NOT NULL UNIQUE,
                sort_order INTEGER NOT NULL DEFAULT 50,
                is_system INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS items (
                aweme_id TEXT PRIMARY KEY,
                source TEXT NOT NULL DEFAULT 'collection',
                collection_name TEXT NOT NULL DEFAULT '',
                media_type TEXT NOT NULL DEFAULT 'video',
                title TEXT NOT NULL DEFAULT '',
                desc TEXT NOT NULL DEFAULT '',
                author TEXT NOT NULL DEFAULT '',
                author_uid TEXT NOT NULL DEFAULT '',
                share_url TEXT NOT NULL DEFAULT '',
                cover_local TEXT NOT NULL DEFAULT '',
                images_local_json TEXT NOT NULL DEFAULT '[]',
                like_count INTEGER NOT NULL DEFAULT 0,
                collect_count INTEGER NOT NULL DEFAULT 0,
                published_at TEXT NOT NULL DEFAULT '',
                collected_at TEXT NOT NULL DEFAULT '',
                synced_at TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT '待归类',
                subtags_json TEXT NOT NULL DEFAULT '[]',
                ai_summary TEXT NOT NULL DEFAULT '',
                ai_projects_json TEXT NOT NULL DEFAULT '[]',
                ai_verdict TEXT NOT NULL DEFAULT 'pending',
                ai_advice TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'inbox',
                user_note TEXT NOT NULL DEFAULT '',
                is_demo INTEGER NOT NULL DEFAULT 0,
                raw_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);
            CREATE INDEX IF NOT EXISTS idx_items_status ON items(status);
            CREATE INDEX IF NOT EXISTS idx_items_verdict ON items(ai_verdict);
            CREATE INDEX IF NOT EXISTS idx_items_synced ON items(synced_at DESC);

            CREATE TABLE IF NOT EXISTS sync_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT NOT NULL,
                finished_at TEXT NOT NULL DEFAULT '',
                mode TEXT NOT NULL DEFAULT 'collection',
                new_count INTEGER NOT NULL DEFAULT 0,
                skipped_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'running',
                message TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS account_profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                nickname TEXT NOT NULL DEFAULT '',
                unique_id TEXT NOT NULL DEFAULT '',
                avatar_local TEXT NOT NULL DEFAULT '',
                following_count INTEGER NOT NULL DEFAULT 0,
                follower_count INTEGER NOT NULL DEFAULT 0,
                total_favorited INTEGER NOT NULL DEFAULT 0,
                logged_in INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS item_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                aweme_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                engine TEXT NOT NULL DEFAULT 'default',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_msg_aweme ON item_messages(aweme_id, id);

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                level TEXT NOT NULL DEFAULT 'info',
                category TEXT NOT NULL DEFAULT 'system',
                title TEXT NOT NULL DEFAULT '',
                message TEXT NOT NULL DEFAULT '',
                action_type TEXT NOT NULL DEFAULT '',
                action_label TEXT NOT NULL DEFAULT '',
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_notif_created ON notifications(id DESC);
            """
        )
        existing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(items)").fetchall()}
        for col, ddl in [
            ("video_local", "TEXT NOT NULL DEFAULT ''"),
            ("absorption_stage", "TEXT NOT NULL DEFAULT 'unseen'"),
            ("cli_session_id", "TEXT NOT NULL DEFAULT ''"),
            ("stream_url", "TEXT NOT NULL DEFAULT ''"),
            ("stream_url_at", "INTEGER NOT NULL DEFAULT 0"),
        ]:
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE items ADD COLUMN {col} {ddl}")
        for slug, label, order in DEFAULT_CATEGORIES:
            conn.execute(
                "INSERT OR IGNORE INTO categories (slug, label, sort_order, is_system) VALUES (?, ?, ?, 1)",
                (slug, label, order),
            )
        conn.commit()


def item_exists(aweme_id: str) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT 1 FROM items WHERE aweme_id = ?", (aweme_id,)).fetchone()
        return row is not None


def _row_to_dict(row: sqlite3.Row, *, check_disk: bool = True) -> dict[str, Any]:
    d = dict(row)
    for k, out_k in [
        ("images_local_json", "images_local"),
        ("subtags_json", "subtags"),
        ("ai_projects_json", "ai_projects"),
    ]:
        try:
            d[out_k] = json.loads(d.pop(k) or "[]")
        except Exception:
            d[out_k] = []
    d.pop("raw_json", None)
    aid = d.get("aweme_id", "")
    vlocal = d.get("video_local") or ""
    if check_disk:
        mdir = active_media_dir()
        if not vlocal and aid and (mdir / aid / "video.mp4").is_file():
            vlocal = f"{aid}/video.mp4"
        d["video_local"] = vlocal
        d["has_video"] = bool(vlocal and (mdir / vlocal).is_file())
    else:
        d["video_local"] = vlocal
        d["has_video"] = bool(vlocal)
    d["can_preview"] = bool(
        d.get("media_type") != "images"
        and (d["has_video"] or bool((d.get("stream_url") or "").strip()))
    )
    if not d.get("absorption_stage"):
        d["absorption_stage"] = "mastered" if d.get("status") == "done" else "unseen"
    return d


def upsert_item(item: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    aweme_id = str(item["aweme_id"])
    with get_conn() as conn:
        existing = conn.execute("SELECT * FROM items WHERE aweme_id = ?", (aweme_id,)).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE items SET
                    collection_name = CASE WHEN ? != '' THEN ? ELSE collection_name END,
                    like_count = CASE WHEN ? > 0 THEN ? ELSE like_count END,
                    collect_count = CASE WHEN ? > 0 THEN ? ELSE collect_count END,
                    cover_local = CASE WHEN ? != '' THEN ? ELSE cover_local END,
                    stream_url = CASE WHEN ? != '' THEN ? ELSE stream_url END,
                    stream_url_at = CASE WHEN ? > 0 THEN ? ELSE stream_url_at END
                WHERE aweme_id = ?
                """,
                (
                    item.get("collection_name", ""),
                    item.get("collection_name", ""),
                    int(item.get("like_count", 0) or 0),
                    int(item.get("like_count", 0) or 0),
                    int(item.get("collect_count", 0) or 0),
                    int(item.get("collect_count", 0) or 0),
                    item.get("cover_local", ""),
                    item.get("cover_local", ""),
                    item.get("stream_url", ""),
                    item.get("stream_url", ""),
                    int(item.get("stream_url_at", 0) or 0),
                    int(item.get("stream_url_at", 0) or 0),
                    aweme_id,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM items WHERE aweme_id = ?", (aweme_id,)).fetchone()
            return _row_to_dict(row)

        conn.execute(
            """
            INSERT INTO items (
                aweme_id, source, collection_name, media_type, title, desc,
                author, author_uid, share_url, cover_local, images_local_json,
                like_count, collect_count, published_at, collected_at, synced_at,
                category, subtags_json, ai_summary, ai_projects_json, ai_verdict,
                ai_advice, status, user_note, is_demo, raw_json, stream_url, stream_url_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                aweme_id,
                item.get("source", "collection"),
                item.get("collection_name", ""),
                item.get("media_type", "video"),
                item.get("title", ""),
                item.get("desc", ""),
                item.get("author", ""),
                item.get("author_uid", ""),
                item.get("share_url", f"https://www.douyin.com/video/{aweme_id}"),
                item.get("cover_local", ""),
                json.dumps(item.get("images_local", []), ensure_ascii=False),
                int(item.get("like_count", 0) or 0),
                int(item.get("collect_count", 0) or 0),
                item.get("published_at", ""),
                item.get("collected_at", now),
                item.get("synced_at", now),
                item.get("category", "待归类"),
                json.dumps(item.get("subtags", []), ensure_ascii=False),
                item.get("ai_summary", ""),
                json.dumps(item.get("ai_projects", []), ensure_ascii=False),
                item.get("ai_verdict", "pending"),
                item.get("ai_advice", ""),
                item.get("status", "inbox"),
                item.get("user_note", ""),
                int(item.get("is_demo", 0) or 0),
                json.dumps(item.get("raw", {}), ensure_ascii=False),
                item.get("stream_url", ""),
                int(item.get("stream_url_at", 0) or 0),
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM items WHERE aweme_id = ?", (aweme_id,)).fetchone()
        out = _row_to_dict(row)
    export_markdown_note(out)
    return out


def save_analysis(aweme_id: str, analysis: dict[str, Any]) -> dict[str, Any] | None:
    cat = analysis.get("category") or "待归类"
    verdict = analysis.get("verdict") or "reference"
    with get_conn() as conn:
        row = conn.execute("SELECT status FROM items WHERE aweme_id = ?", (aweme_id,)).fetchone()
        if not row:
            return None
        cur_status = row["status"]
        new_status = cur_status
        if cur_status == "inbox" and verdict == "try":
            new_status = "try"
        elif cur_status == "inbox" and verdict == "skip_installed":
            new_status = "done"

        conn.execute(
            """
            UPDATE items SET
                category = ?,
                subtags_json = ?,
                ai_summary = ?,
                ai_projects_json = ?,
                ai_verdict = ?,
                ai_advice = ?,
                status = ?
            WHERE aweme_id = ?
            """,
            (
                cat,
                json.dumps(analysis.get("subtags", []), ensure_ascii=False),
                analysis.get("summary", ""),
                json.dumps(analysis.get("projects", []), ensure_ascii=False),
                verdict,
                analysis.get("advice", ""),
                new_status,
                aweme_id,
            ),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM items WHERE aweme_id = ?", (aweme_id,)).fetchone()
        out = _row_to_dict(updated)
    export_markdown_note(out)
    return out


def update_item_fields(aweme_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
    allowed = {
        "status",
        "category",
        "user_note",
        "ai_verdict",
        "collection_name",
        "absorption_stage",
        "cli_session_id",
        "video_local",
        "stream_url",
        "stream_url_at",
    }
    sets = []
    vals = []
    if patch.get("absorption_stage") == "mastered" and "status" not in patch:
        patch["status"] = "done"
    elif patch.get("absorption_stage") == "trying" and "status" not in patch:
        patch["status"] = "try"
    for k, v in patch.items():
        if k in allowed and v is not None:
            sets.append(f"{k} = ?")
            vals.append(v)
    if not sets:
        return get_item(aweme_id)
    vals.append(aweme_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE items SET {', '.join(sets)} WHERE aweme_id = ?", vals)
        conn.commit()
        row = conn.execute("SELECT * FROM items WHERE aweme_id = ?", (aweme_id,)).fetchone()
        if not row:
            return None
        out = _row_to_dict(row)
    export_markdown_note(out)
    return out


def get_item(aweme_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM items WHERE aweme_id = ?", (aweme_id,)).fetchone()
        return _row_to_dict(row) if row else None


def delete_item(aweme_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM items WHERE aweme_id = ?", (aweme_id,))
        conn.commit()
        return cur.rowcount > 0


def list_items(
    q: str = "",
    category: str = "",
    source: str = "",
    collection: str = "",
    verdict: str = "",
    status: str = "",
    exclude_entertainment: bool = False,
    limit: int = 200,
) -> list[dict[str, Any]]:
    clauses = []
    params: list[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            "(title LIKE ? OR desc LIKE ? OR author LIKE ? OR ai_summary LIKE ? OR ai_advice LIKE ? OR subtags_json LIKE ? OR ai_projects_json LIKE ? OR user_note LIKE ?)"
        )
        params.extend([like] * 8)
    if category:
        clauses.append("category = ?")
        params.append(category)
    elif exclude_entertainment:
        clauses.append("category != '生活与娱乐'")
    if source:
        clauses.append("source = ?")
        params.append(source)
    if collection:
        clauses.append("collection_name = ?")
        params.append(collection)
    if verdict:
        clauses.append("ai_verdict = ?")
        params.append(verdict)
    if status:
        clauses.append("status = ?")
        params.append(status)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT * FROM items {where} ORDER BY synced_at DESC, rowid ASC LIMIT ?"
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
        msg_counts = {
            r["aweme_id"]: r["n"]
            for r in conn.execute("SELECT aweme_id, COUNT(*) AS n FROM item_messages GROUP BY aweme_id").fetchall()
        }
        out = []
        for r in rows:
            d = _row_to_dict(r, check_disk=False)
            d["msg_count"] = msg_counts.get(d["aweme_id"], 0)
            out.append(d)
        return out


def backfill_video_local_flags() -> int:
    """One-time async background scan to populate missing `video_local` flags in SQLite."""
    mdir = active_media_dir()
    updated = 0
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT aweme_id FROM items WHERE (video_local IS NULL OR video_local = '') AND media_type = 'video'"
        ).fetchall()
    hits: list[tuple[str, str]] = []
    for r in rows:
        aid = r["aweme_id"]
        if aid and (mdir / aid / "video.mp4").is_file():
            hits.append((f"{aid}/video.mp4", aid))
    if hits:
        with get_conn() as conn:
            conn.executemany("UPDATE items SET video_local = ? WHERE aweme_id = ?", hits)
            conn.commit()
            updated = len(hits)
    return updated


def list_messages(aweme_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, aweme_id, role, content, engine, created_at FROM item_messages WHERE aweme_id = ? ORDER BY id ASC",
            (aweme_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def add_message(aweme_id: str, role: str, content: str, engine: str = "default") -> dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO item_messages (aweme_id, role, content, engine, created_at) VALUES (?, ?, ?, ?, ?)",
            (aweme_id, role, content, engine, now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, aweme_id, role, content, engine, created_at FROM item_messages WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)


def clear_messages(aweme_id: str) -> int:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM item_messages WHERE aweme_id = ?", (aweme_id,))
        conn.commit()
        return cur.rowcount


def save_profile(profile: dict[str, Any], reset_fields: bool = False) -> dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        cur = conn.execute("SELECT * FROM account_profile WHERE id = 1").fetchone()
        prev = {} if reset_fields else (dict(cur) if cur else {})
        nickname = profile.get("nickname") if reset_fields else (profile.get("nickname") or prev.get("nickname", ""))
        unique_id = profile.get("unique_id") if reset_fields else (profile.get("unique_id") or prev.get("unique_id", ""))
        avatar_local = profile.get("avatar_local") if reset_fields else (profile.get("avatar_local") or prev.get("avatar_local", ""))
        following_count = int(profile.get("following_count", prev.get("following_count", 0)) or 0)
        follower_count = int(profile.get("follower_count", prev.get("follower_count", 0)) or 0)
        total_favorited = int(profile.get("total_favorited", prev.get("total_favorited", 0)) or 0)
        logged_in = 1 if profile.get("logged_in", True) else 0
        conn.execute(
            """
            INSERT INTO account_profile (
                id, nickname, unique_id, avatar_local, following_count, follower_count, total_favorited, logged_in, updated_at
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                nickname = excluded.nickname,
                unique_id = excluded.unique_id,
                avatar_local = excluded.avatar_local,
                following_count = excluded.following_count,
                follower_count = excluded.follower_count,
                total_favorited = excluded.total_favorited,
                logged_in = excluded.logged_in,
                updated_at = excluded.updated_at
            """,
            (nickname or "", unique_id or "", avatar_local or "", following_count, follower_count, total_favorited, logged_in, now),
        )
        conn.commit()
    return get_profile()


def get_profile() -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM account_profile WHERE id = 1").fetchone()
        if row:
            d = dict(row)
            d["logged_in"] = bool(d.get("logged_in"))
            return d
    return {
        "nickname": "",
        "unique_id": "",
        "avatar_local": "",
        "following_count": 0,
        "follower_count": 0,
        "total_favorited": 0,
        "logged_in": False,
        "updated_at": "",
    }


def get_overview() -> dict[str, Any]:
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        useful_total = conn.execute("SELECT COUNT(*) FROM items WHERE category != '生活与娱乐'").fetchone()[0]
        entertainment_count = conn.execute("SELECT COUNT(*) FROM items WHERE category = '生活与娱乐'").fetchone()[0]
        demo_count = conn.execute("SELECT COUNT(*) FROM items WHERE is_demo = 1").fetchone()[0]
        fallback_count = conn.execute(
            """
            SELECT COUNT(*) FROM items
            WHERE category != '生活与娱乐'
              AND (ai_summary = '' OR ai_advice LIKE '%自动降级%' OR ai_advice LIKE '%规则初步归类%')
            """
        ).fetchone()[0]
        cats = [
            dict(r)
            for r in conn.execute(
                """
                SELECT c.slug, c.label, c.sort_order, c.is_system,
                       COALESCE(cnt.n, 0) AS count
                FROM categories c
                LEFT JOIN (SELECT category, COUNT(*) AS n FROM items GROUP BY category) cnt
                  ON cnt.category = c.label
                ORDER BY c.sort_order ASC, c.label ASC
                """
            ).fetchall()
        ]
        known = {c["label"] for c in cats}
        for r in conn.execute("SELECT category, COUNT(*) AS n FROM items GROUP BY category").fetchall():
            if r["category"] and r["category"] not in known:
                cats.append({"slug": r["category"], "label": r["category"], "sort_order": 90, "is_system": 0, "count": r["n"]})

        sources = {
            r["source"]: r["n"]
            for r in conn.execute(
                "SELECT source, COUNT(*) AS n FROM items WHERE category != '生活与娱乐' GROUP BY source"
            ).fetchall()
        }
        statuses = {
            r["status"]: r["n"]
            for r in conn.execute(
                "SELECT status, COUNT(*) AS n FROM items WHERE category != '生活与娱乐' GROUP BY status"
            ).fetchall()
        }
        verdicts = {
            r["ai_verdict"]: r["n"]
            for r in conn.execute(
                "SELECT ai_verdict, COUNT(*) AS n FROM items WHERE category != '生活与娱乐' GROUP BY ai_verdict"
            ).fetchall()
        }
        collections = [
            {"name": r["collection_name"], "count": r["n"]}
            for r in conn.execute(
                "SELECT collection_name, COUNT(*) AS n FROM items WHERE collection_name != '' AND category != '生活与娱乐' GROUP BY collection_name ORDER BY n DESC"
            ).fetchall()
        ]
        last_sync_row = conn.execute("SELECT * FROM sync_runs ORDER BY id DESC LIMIT 1").fetchone()
        last_sync = dict(last_sync_row) if last_sync_row else None
        unread_notifications = conn.execute("SELECT COUNT(*) FROM notifications WHERE is_read = 0").fetchone()[0]

    return {
        "total": total,
        "useful_total": useful_total,
        "entertainment_count": entertainment_count,
        "fallback_count": fallback_count,
        "demo_count": demo_count,
        "categories": cats,
        "sources": sources,
        "statuses": statuses,
        "verdicts": verdicts,
        "collections": collections,
        "last_sync": last_sync,
        "profile": get_profile(),
        "has_chrome_profile": (PROFILE_DIR / "Default").exists(),
        "unread_notifications": unread_notifications,
        "media_mounted": is_media_storage_mounted(),
        "data_dir": str(DATA_DIR),
        "media_dir": str(MEDIA_DIR),
    }


def add_category(label: str) -> dict[str, Any]:
    clean = label.strip()
    if not clean:
        raise ValueError("分类名不能为空")
    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", clean).strip("-").lower() or f"cat-{int(datetime.now().timestamp())}"
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO categories (slug, label, sort_order, is_system) VALUES (?, ?, 80, 0)",
            (slug, clean),
        )
        conn.commit()
    return {"slug": slug, "label": clean}


def start_sync_run(mode: str) -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO sync_runs (started_at, mode, status) VALUES (?, ?, 'running')",
            (now, mode),
        )
        conn.commit()
        return int(cur.lastrowid)


def finish_sync_run(run_id: int, status: str, new_count: int, skipped_count: int, message: str) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE sync_runs SET finished_at = ?, status = ?, new_count = ?, skipped_count = ?, message = ?
            WHERE id = ?
            """,
            (now, status, new_count, skipped_count, message, run_id),
        )
        conn.commit()


# --- Notifications persistence ---

def insert_notification(
    title: str,
    message: str,
    level: str = "info",
    category: str = "system",
    action_type: str = "",
    action_label: str = "",
) -> dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO notifications (level, category, title, message, action_type, action_label, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (level, category, title.strip(), message.strip(), action_type, action_label, now),
        )
        # Keep table bounded to latest 150 records
        conn.execute(
            "DELETE FROM notifications WHERE id NOT IN (SELECT id FROM notifications ORDER BY id DESC LIMIT 150)"
        )
        conn.commit()
        row = conn.execute("SELECT * FROM notifications WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def list_notifications(limit: int = 50) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM notifications ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        unread = conn.execute("SELECT COUNT(*) FROM notifications WHERE is_read = 0").fetchone()[0]
    items = []
    for r in rows:
        d = dict(r)
        d["is_read"] = bool(d.get("is_read"))
        items.append(d)
    return {"items": items, "unread_count": unread}


def mark_notifications_read(notif_id: int | None = None) -> int:
    with get_conn() as conn:
        if notif_id is not None:
            cur = conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
        else:
            cur = conn.execute("UPDATE notifications SET is_read = 1 WHERE is_read = 0")
        conn.commit()
        return cur.rowcount


def clear_notifications() -> int:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM notifications")
        conn.commit()
        return cur.rowcount
