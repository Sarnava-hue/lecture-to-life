"""Keep native PDF operations from overlapping in the same API or worker process."""

from contextlib import contextmanager
from threading import RLock

_lock = RLock()


@contextmanager
def pdf_operation():
    with _lock:
        yield
