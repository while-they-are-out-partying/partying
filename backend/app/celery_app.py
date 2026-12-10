"""Celery application configured with Redis broker/backend and Beat schedule."""

from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "ghostpaper",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks.notifications"],
)

celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
    broker_transport_options={
        "max_retries": 1,
        "interval_start": 0,
        "interval_step": 0,
        "interval_max": 0,
        "socket_timeout": 2,
        "socket_connect_timeout": 2,
    },
    beat_schedule={
        "check-due-exam-notifications": {
            "task": "app.tasks.notifications.check_due_exam_notifications",
            "schedule": float(settings.CELERY_BEAT_INTERVAL_SECONDS),
        },
    },
)
