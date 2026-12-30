"""Standalone job worker: `python -m app.worker` (use with WORKER_ENABLED=false on the API)."""

import logging
import signal

from . import handlers  # noqa: F401 - registers job handlers
from .jobs import Worker

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    worker = Worker()
    signal.signal(signal.SIGTERM, lambda *_: worker.stop())
    worker.start()
    try:
        while worker.is_alive():
            worker.join(1)
    except KeyboardInterrupt:
        worker.stop()
