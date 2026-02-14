from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QThread, Signal


class MonitoringWorker(QThread):
    result_ready = Signal(list)
    error = Signal(str)

    def __init__(self, poll_interval: int, poller: Callable[[], list]) -> None:
        super().__init__()
        self.poll_interval = poll_interval
        self.poller = poller
        self._running = True

    def run(self) -> None:
        while self._running and not self.isInterruptionRequested():
            try:
                updates = self.poller()
                if updates:
                    self.result_ready.emit(updates)
            except Exception as exc:
                self.error.emit(str(exc))
            if not self._running or self.isInterruptionRequested():
                break
            remaining_ms = max(0, int(self.poll_interval * 1000))
            step_ms = 100
            while (
                remaining_ms > 0
                and self._running
                and not self.isInterruptionRequested()
            ):
                QThread.msleep(min(step_ms, remaining_ms))
                remaining_ms -= step_ms

    def stop(self) -> None:
        self._running = False
        self.requestInterruption()
