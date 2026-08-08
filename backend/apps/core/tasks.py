"""
Core background tasks.

`ping` exists to prove the Redis broker and a Celery worker are actually wired
end-to-end (Foundation Definition of Done). Real background work — reports, PDFs,
bulk notifications, imports — arrives with the modules that need it.
"""

from celery import shared_task
from django.utils import timezone


@shared_task(name="core.ping")
def ping():
    """Trivial round-trip task. Returns a timestamped ack."""
    return {"pong": True, "at": timezone.now().isoformat()}
