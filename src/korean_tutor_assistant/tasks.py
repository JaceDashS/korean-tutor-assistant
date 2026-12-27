"""UI 스레드를 막지 않고 한 번 실행하는 작업."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal


class _TaskSignals(QObject):
    result = Signal(object)
    error = Signal(str)


class Task(QRunnable):
    """워커 스레드에서 작업을 실행하고 결과나 오류 문구를 신호로 알린다."""

    def __init__(self, operation: Callable[[], Any]) -> None:
        super().__init__()
        self.operation = operation
        self.signals = _TaskSignals()

    def run(self) -> None:
        try:
            self.signals.result.emit(self.operation())
        except Exception as exc:
            self.signals.error.emit(f"{type(exc).__name__}: {exc}")
