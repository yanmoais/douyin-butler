"""Unified notification hub & active background task state tracker."""
from __future__ import annotations

import threading
import time
from typing import Any

from backend.storage.db import (
    clear_notifications,
    insert_notification,
    list_notifications,
    mark_notifications_read,
)


class TaskNotificationHub:
    """Thread-safe active task tracker + persistent bell notification center."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._task: dict[str, Any] = {
            "running": False,
            "kind": "",
            "title": "",
            "current": 0,
            "total": 0,
            "message": "空闲",
            "started_at": 0.0,
            "can_cancel": False,
            "last_result": None,
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            out = dict(self._task)
        if out["running"] and out["started_at"]:
            out["elapsed_sec"] = max(0, int(time.time() - out["started_at"]))
        else:
            out["elapsed_sec"] = 0
        return out

    def start_task(self, kind: str, title: str, message: str, total: int = 0, can_cancel: bool = True) -> None:
        with self._lock:
            self._task.update(
                {
                    "running": True,
                    "kind": kind,
                    "title": title,
                    "current": 0,
                    "total": total,
                    "message": message,
                    "started_at": time.time(),
                    "can_cancel": can_cancel,
                }
            )

    def update_task(self, message: str | None = None, current: int | None = None, total: int | None = None) -> None:
        with self._lock:
            if message is not None:
                self._task["message"] = message
            if current is not None:
                self._task["current"] = current
            if total is not None:
                self._task["total"] = total

    def finish_task(self, message: str, last_result: Any = None) -> None:
        with self._lock:
            self._task.update(
                {
                    "running": False,
                    "kind": "",
                    "title": "",
                    "current": 0,
                    "total": 0,
                    "message": message,
                    "started_at": 0.0,
                    "can_cancel": False,
                    "last_result": last_result,
                }
            )

    def notify(
        self,
        title: str,
        message: str,
        level: str = "info",
        category: str = "system",
        action_type: str = "",
        action_label: str = "",
    ) -> dict[str, Any]:
        return insert_notification(
            title=title,
            message=message,
            level=level,
            category=category,
            action_type=action_type,
            action_label=action_label,
        )

    def list(self, limit: int = 50) -> dict[str, Any]:
        data = list_notifications(limit=limit)
        data["active_task"] = self.snapshot()
        return data

    def mark_read(self, notif_id: int | None = None) -> int:
        return mark_notifications_read(notif_id)

    def clear(self) -> int:
        return clear_notifications()


hub = TaskNotificationHub()
