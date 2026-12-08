"""Single-lock, timeout-enforced, cancellable BrowserSessionManager.

Every browser interaction (login, incremental sync, profile refresh, on-demand
video URL refresh) passes through this single coordinator so the persistent
browser profile is NEVER contended by two overlapping Playwright instances.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from typing import Any, Callable

from backend.config import BASE_DIR, PROFILE_DIR


class BrowserBusyError(RuntimeError):
    """Raised when another browser session already owns the profile lock."""


class BrowserCancelledError(RuntimeError):
    """Raised when the user explicitly cancels or resets the active task."""


class BrowserSessionManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._active_proc: subprocess.Popen[str] | None = None
        self._active_kind: str = ""
        self._cancelled = False

    def active_kind(self) -> str:
        with self._state_lock:
            return self._active_kind

    def is_busy(self) -> bool:
        return self._lock.locked()

    def _cleanup_stale_profile_locks(self) -> None:
        """Remove stale Chromium Singleton* files only if no process uses PROFILE_DIR."""
        if not PROFILE_DIR.exists():
            return
        try:
            probe = subprocess.run(
                ["pgrep", "-f", str(PROFILE_DIR)],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if probe.returncode == 0 and probe.stdout.strip():
                return
        except Exception:
            return
        for name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
            p = PROFILE_DIR / name
            try:
                if p.exists() or p.is_symlink():
                    p.unlink(missing_ok=True)
            except Exception:
                pass

    def _terminate_proc_group(self, proc: subprocess.Popen[str] | None) -> None:
        if proc is None or proc.poll() is not None:
            return
        try:
            pgid = os.getpgid(proc.pid)
            os.killpg(pgid, signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
        deadline = time.time() + 2.5
        while proc.poll() is None and time.time() < deadline:
            time.sleep(0.1)
        if proc.poll() is None:
            try:
                pgid = os.getpgid(proc.pid)
                os.killpg(pgid, signal.SIGKILL)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def cancel_current(self) -> bool:
        """Force-terminate any running browser worker process group and release the lock."""
        with self._state_lock:
            proc = self._active_proc
            was_active = proc is not None and proc.poll() is None
            self._cancelled = True
        if proc is not None:
            self._terminate_proc_group(proc)
        return was_active

    def run_task(
        self,
        kind: str,
        payload: dict[str, Any] | None = None,
        timeout_sec: int = 180,
        progress_cb: Callable[[str], None] | None = None,
        progress_meta_cb: Callable[[str, int | None, int | None], None] | None = None,
        blocking: bool = False,
    ) -> dict[str, Any]:
        acquired = self._lock.acquire(blocking=blocking)
        if not acquired:
            cur = self.active_kind()
            label = {"login": "登录窗口", "sync": "同步任务", "refresh_profile": "资料刷新", "resolve_video": "视频解析"}.get(
                cur, "浏览器任务"
            )
            raise BrowserBusyError(f"当前已有{label}在运行，可在右上角通知中心查看或中止。")

        proc: subprocess.Popen[str] | None = None
        timed_out = False
        try:
            self._cleanup_stale_profile_locks()
            with self._state_lock:
                self._cancelled = False
                self._active_kind = kind

            env = os.environ.copy()
            env["PYTHONPATH"] = str(BASE_DIR) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
            proc = subprocess.Popen(
                [sys.executable, "-m", "backend.browser.worker"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                cwd=str(BASE_DIR),
                env=env,
                start_new_session=True,
            )
            with self._state_lock:
                self._active_proc = proc

            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(json.dumps({"kind": kind, "payload": payload or {}}, ensure_ascii=False))
            proc.stdin.close()

            def _watchdog() -> None:
                nonlocal timed_out
                deadline = time.time() + timeout_sec
                while proc.poll() is None and time.time() < deadline:
                    time.sleep(0.3)
                if proc.poll() is None:
                    timed_out = True
                    self._terminate_proc_group(proc)

            wd = threading.Thread(target=_watchdog, daemon=True)
            wd.start()

            result_data: dict[str, Any] | None = None
            worker_error = ""
            for raw in proc.stdout:
                line = raw.strip()
                if not line or not line.startswith("{"):
                    continue
                try:
                    evt = json.loads(line)
                except Exception:
                    continue
                etype = evt.get("event")
                if etype == "progress":
                    msg = str(evt.get("message") or "")
                    cur = evt.get("current") if isinstance(evt.get("current"), int) else None
                    tot = evt.get("total") if isinstance(evt.get("total"), int) else None
                    if progress_meta_cb:
                        progress_meta_cb(msg, cur, tot)
                    elif progress_cb:
                        progress_cb(msg)
                elif etype == "result":
                    result_data = evt.get("data") if isinstance(evt.get("data"), dict) else {}
                elif etype == "error":
                    worker_error = str(evt.get("message") or "浏览器任务失败")

            stderr_text = ""
            if proc.stderr:
                try:
                    stderr_text = proc.stderr.read().strip()
                except Exception:
                    pass
            try:
                proc.wait(timeout=3)
            except Exception:
                self._terminate_proc_group(proc)

            with self._state_lock:
                was_cancelled = self._cancelled

            if was_cancelled:
                raise BrowserCancelledError("已手动中止当前浏览器任务")
            if timed_out:
                raise TimeoutError(f"浏览器任务超过 {timeout_sec} 秒未完成，已自动中止并释放锁")
            if worker_error:
                raise RuntimeError(worker_error)
            if result_data is None:
                hint = stderr_text.splitlines()[-1][:200] if stderr_text else "浏览器子进程异常退出"
                raise RuntimeError(hint)
            return result_data
        finally:
            self._terminate_proc_group(proc)
            with self._state_lock:
                self._active_proc = None
                self._active_kind = ""
                self._cancelled = False
            self._cleanup_stale_profile_locks()
            self._lock.release()


browser_manager = BrowserSessionManager()
