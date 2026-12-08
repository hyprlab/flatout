"""Periodic housekeeping.

``run_once`` is called by the thread that ``__init__._start_worker`` starts,
every ``worker_minutes`` (an admin setting whose default is the WORKER_MINUTES
environment variable). It runs in the web process, so keep it short and let it
fail loudly: the caller logs the traceback and tries again next cycle.

Repository work doesn't run here: it is queued as jobs and run by its own
thread (jobs.py), as soon as it is asked for.
"""
import logging
import time

from flask import Flask

from .models import db

log = logging.getLogger(__name__)


def run_once(app: Flask) -> None:
    with app.app_context():
        started = time.monotonic()
        try:
            touched = _work()
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        finally:
            db.session.remove()
        log.info("background pass: %d rows in %.2fs", touched, time.monotonic() - started)


def _work() -> int:
    """Forget the daily visitor hashes once they are old enough not to
    matter for any count, drop uploads sent in pieces that nobody finished
    within a day, and read a Flatout Hub's projects again if they are due.
    Returns how many things were removed, for the log."""
    from pathlib import Path
    from flask import current_app
    from . import chunks, stats
    from . import hub
    data = Path(current_app.config["DATA_DIR"])
    removed = stats.prune() + chunks.prune(data / "uploads") + chunks.prune(data / "restore")
    # The Flatout Hub's projects, for the footer: read again when 15 minutes old.
    try:
        hub.refresh()
    except Exception:
        log.exception("Flatout Hub projects refresh failed")
    return removed
