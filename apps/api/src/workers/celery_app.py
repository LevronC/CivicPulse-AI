import os
from celery import Celery
from src.config import get_settings

settings = get_settings()

celery_app = Celery(
    "civicpulse_workers",
    broker=settings.redis.url,
    backend=settings.redis.url,
    include=["src.workers.celery_tasks"]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
)
