"""Celery tasks for sending exam-start email notifications to examination centers."""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.celery_app import celery_app
from app.config import get_settings
from app.database import SessionLocal
from app.services.notification_service import (
    process_due_exam_notifications,
    process_exam_start_notification,
)

logger = logging.getLogger(__name__)


@celery_app.task(
    name="app.tasks.notifications.send_exam_start_notification",
    bind=True,
    max_retries=3,
    default_retry_delay=10,
)
def send_exam_start_notification(self, release_request_id: int) -> Dict[str, Any]:
    """Send exam-start status email (authorized or missing-trustees alert) for a release request."""
    db = SessionLocal()
    try:
        return process_exam_start_notification(db, release_request_id)
    except Exception as exc:
        db.rollback()
        logger.warning(
            "Failed exam-start notification for ReleaseRequest #%s: %s",
            release_request_id,
            exc,
        )
        raise self.retry(exc=exc)
    finally:
        db.close()


@celery_app.task(name="app.tasks.notifications.check_due_exam_notifications")
def check_due_exam_notifications() -> Dict[str, Any]:
    """Periodic Celery Beat sweep to catch any due release requests needing center email alerts."""
    db = SessionLocal()
    try:
        return process_due_exam_notifications(db)
    finally:
        db.close()


def schedule_exam_start_notification(
    release_request_id: int, scheduled_release_at: datetime
) -> Optional[str]:
    """Enqueue a Celery task in Redis scheduled at the exam's UTC start time."""
    settings = get_settings()
    if not settings.CELERY_ENABLED:
        return None

    eta = (
        scheduled_release_at.astimezone(timezone.utc)
        if scheduled_release_at.tzinfo is not None
        else scheduled_release_at.replace(tzinfo=timezone.utc)
    )
    try:
        async_result = send_exam_start_notification.apply_async(
            args=[release_request_id],
            eta=eta,
            retry=False,
        )
        return async_result.id
    except Exception as exc:
        logger.warning(
            "Could not enqueue Celery exam-start task for ReleaseRequest #%s (will rely on Beat sweep): %s",
            release_request_id,
            exc,
        )
        return None
