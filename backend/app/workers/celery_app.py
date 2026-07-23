import os
from celery import Celery
from celery.schedules import crontab
from app.core.config import settings

# Initialize Celery app
celery_app = Celery(
    "welfare_tasks",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL
)

# Optional configuration overrides
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Africa/Nairobi",
    enable_utc=True,
    
    # Configure periodic schedules (Celery Beat)
    beat_schedule={
        # Automatically check device locks every midnight
        "evaluate-device-loans-midnight": {
            "task": "app.workers.tasks.evaluate_device_loans_task",
            "schedule": crontab(hour=0, minute=0), # Daily at midnight
        },
        # Ledger Reconciliation Report daily
        "reconcile-general-ledger-daily": {
            "task": "app.workers.tasks.reconcile_ledger_task",
            "schedule": crontab(hour=1, minute=0), # Daily at 1:00 AM
        }
    }
)

# Autodiscover tasks
celery_app.autodiscover_tasks(["app.workers"])
