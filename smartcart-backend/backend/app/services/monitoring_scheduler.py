"""
Automated price-monitoring scheduler for SmartCart AI.

Runs periodic collection cycles through `collector_service.run_collection`,
handles transient failures gracefully without stopping future cycles, and
exposes live scheduler state for `/api/monitoring/status`.
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

from app.services import collector_service

logger = logging.getLogger(__name__)


class MonitoringScheduler:
    """Thread-safe periodic price collection scheduler."""

    def __init__(self, runner: Callable[..., Dict[str, Any]] = collector_service.run_collection) -> None:
        self._runner = runner
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._interval_seconds: int = 1800
        self._pincode: Optional[str] = None
        self._last_run_at: Optional[str] = None
        self._last_error: Optional[str] = None
        self._cycles_completed: int = 0

    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def run_once(
        self,
        platform_id: Optional[int] = None,
        pincode: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        target_pin = pincode if pincode is not None else self._pincode
        try:
            summary = self._runner(platform_id=platform_id, pincode=target_pin)
            with self._lock:
                self._last_run_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                self._last_error = None
                self._cycles_completed += 1
            return summary
        except Exception as exc:
            logger.exception("Scheduled price collection cycle failed")
            with self._lock:
                self._last_run_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                self._last_error = str(exc)[:250]
            return None

    def start(
        self,
        interval_seconds: Optional[int] = None,
        pincode: Optional[str] = None,
        run_immediately: bool = False,
    ) -> bool:
        if interval_seconds is None:
            minutes = float(os.getenv("MONITOR_INTERVAL_MINUTES", "30"))
            interval_seconds = max(1, int(minutes * 60))
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive")

        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._interval_seconds = interval_seconds
            self._pincode = pincode if pincode is not None else (os.getenv("SMARTCART_DEFAULT_PINCODE") or None)
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop,
                args=(run_immediately,),
                name="smartcart-monitor-scheduler",
                daemon=True,
            )
            self._thread.start()
            return True

    def _loop(self, run_immediately: bool) -> None:
        if run_immediately and not self._stop_event.is_set():
            self.run_once()
        while not self._stop_event.wait(self._interval_seconds):
            self.run_once()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        with self._lock:
            thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        with self._lock:
            if self._thread is thread and (thread is None or not thread.is_alive()):
                self._thread = None

    def status(self) -> Dict[str, Any]:
        with self._lock:
            running = self._thread is not None and self._thread.is_alive()
            return {
                "running": running,
                "interval_seconds": self._interval_seconds,
                "pincode": self._pincode,
                "last_run_at": self._last_run_at,
                "last_error": self._last_error,
                "cycles_completed": self._cycles_completed,
            }


scheduler = MonitoringScheduler()
