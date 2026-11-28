"""Uploads waiting for the worker. The directory is memory-only (tmpfs) and shared with it.

A file is named after its job, never after anything the creator typed, and lives only until
the job ends. `sweep` removes any left behind by a worker that died.
"""

import time
from pathlib import Path

from django.conf import settings

# Longer than the longest a job may run.
STALE_SECONDS = 15 * 60


def _path(job_id):
    return Path(settings.UPLOAD_DIR) / f"job-{job_id}"


def save(job_id, data):
    _path(job_id).write_bytes(data)


def read(job_id):
    return _path(job_id).read_bytes()


def delete(job_id):
    _path(job_id).unlink(missing_ok=True)


def exists(job_id):
    return _path(job_id).exists()


def sweep(now=None):
    cutoff = (now or time.time()) - STALE_SECONDS
    for path in Path(settings.UPLOAD_DIR).glob("job-*"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except FileNotFoundError:
            pass
