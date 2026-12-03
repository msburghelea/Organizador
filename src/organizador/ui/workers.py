"""Run slow work (scanning, moving files, calling the AI) off the UI thread."""

from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    finished = Signal(object)
    failed = Signal(str)


class Worker(QRunnable):
    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self) -> None:
        try:
            result = self.fn()
        except Exception as exc:  # shown to the user instead of crashing the app
            traceback.print_exc()
            self.signals.failed.emit(str(exc) or exc.__class__.__name__)
        else:
            self.signals.finished.emit(result)


class TaskRunner:
    """Keeps workers alive until they finish and wires their callbacks."""

    def __init__(self) -> None:
        self._pool = QThreadPool.globalInstance()
        self._active: set[Worker] = set()

    def run(self, fn: Callable[[], Any], on_done: Callable[[Any], None], on_error: Callable[[str], None]) -> None:
        worker = Worker(fn)
        worker.setAutoDelete(False)
        self._active.add(worker)

        def finish(callback: Callable[[Any], None], value: Any) -> None:
            self._active.discard(worker)
            callback(value)

        worker.signals.finished.connect(lambda result: finish(on_done, result))
        worker.signals.failed.connect(lambda message: finish(on_error, message))
        self._pool.start(worker)

    @property
    def busy(self) -> bool:
        return bool(self._active)
