from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class Logger:
    log_dir: Path
    log_path: Path | None = None

    def __post_init__(self) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._rotate()
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.log_path = self.log_dir / f"app_{timestamp}.log"
        self.log_path.touch(exist_ok=True)

    def _rotate(self) -> None:
        files = sorted(self.log_dir.glob("app_*.log"), key=lambda p: p.stat().st_mtime)
        while len(files) > 10:
            files[0].unlink(missing_ok=True)
            files = files[1:]

    def info(self, message: str) -> None:
        self._write("ИНФО", message)

    def warning(self, message: str) -> None:
        self._write("ПРЕДУПРЕДЕНИЕ", message)

    def error(self, message: str) -> None:
        self._write("ОШИБКА", message)

    def _write(self, level: str, message: str) -> None:
        if not self.log_path:
            return
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{timestamp} [{level}] {message}"
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
