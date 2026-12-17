"""Run slow work (like waiting for an AI reply) without freezing the window."""

import threading
from typing import Callable

from PySide6.QtCore import QObject, Signal


class BackgroundTask(QObject):
    """Runs one function at a time on a worker thread.

    done(job_id, result) or failed(job_id, message) arrive on the main
    thread. cancel() makes the current job's result be ignored (an HTTP
    request can't be interrupted safely, but nobody waits for it).
    """
    done = Signal(int, object)
    failed = Signal(int, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._job = 0
        self._busy = False
        self.done.connect(self._finished)
        self.failed.connect(self._finished)

    def is_busy(self) -> bool:
        return self._busy

    def start(self, fn: Callable[[], object]) -> int:
        self._job += 1
        job = self._job
        self._busy = True

        def work():
            try:
                result = fn()
            except Exception as e:   # reported to the user, never crashes the app
                self.failed.emit(job, str(e) or type(e).__name__)
            else:
                self.done.emit(job, result)

        threading.Thread(target=work, daemon=True).start()
        return job

    def cancel(self) -> None:
        self._job += 1          # results of older jobs are now ignored
        self._busy = False

    def current(self, job: int) -> bool:
        return job == self._job

    def _finished(self, job: int, _result) -> None:
        if job == self._job:
            self._busy = False
