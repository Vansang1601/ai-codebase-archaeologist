"""Bounded per-process admission for generation and streaming."""
from contextlib import contextmanager
from functools import lru_cache
from threading import BoundedSemaphore


class InferenceBusy(RuntimeError):
    """The bounded inference queue is full or its wait deadline expired."""


class Admission:
    def __init__(self, active: int, queued: int, timeout: float):
        self.capacity = BoundedSemaphore(active + queued)
        self.running = BoundedSemaphore(active)
        self.timeout = timeout

    @contextmanager
    def slot(self):
        if not self.capacity.acquire(blocking=False):
            raise InferenceBusy("Inference queue is full")
        try:
            if not self.running.acquire(timeout=self.timeout):
                raise InferenceBusy("Inference queue wait expired")
            try:
                yield
            finally:
                self.running.release()
        finally:
            self.capacity.release()


@lru_cache(maxsize=4)
def admission(active: int, queued: int, timeout: float) -> Admission:
    return Admission(active, queued, timeout)
