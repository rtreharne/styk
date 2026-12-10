"""Uploads waiting for the worker. The directory is memory-only (tmpfs) and shared with it.

A file is named after its job, never after anything the creator typed, and lives only until
the job ends. `sweep` removes any left behind by a worker that died.
"""

import time
from pathlib import Path

from django.conf import settings

# Longer than the longest a job may run.
STALE_SECONDS = 15 * 60
# Imported lectures also wait their turn behind each other.
IMPORT_STALE_SECONDS = 60 * 60


def _path(job_id, queued_long=False):
    return Path(settings.UPLOAD_DIR) / f"{'import' if queued_long else 'job'}-{job_id}"


def save(job_id, data, queued_long=False):
    _path(job_id, queued_long).write_bytes(data)


def read(job_id):
    path = _path(job_id)
    return (path if path.exists() else _path(job_id, True)).read_bytes()


def delete(job_id):
    for queued_long in (False, True):
        _path(job_id, queued_long).unlink(missing_ok=True)


def exists(job_id):
    return _path(job_id).exists() or _path(job_id, True).exists()


def sweep(now=None):
    now = now or time.time()
    for pattern, kept in (("job-*", STALE_SECONDS), ("import-*", IMPORT_STALE_SECONDS)):
        for path in Path(settings.UPLOAD_DIR).glob(pattern):
            try:
                if path.stat().st_mtime < now - kept:
                    path.unlink()
            except FileNotFoundError:
                pass
