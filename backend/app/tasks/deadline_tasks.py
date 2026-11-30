import logging

from app.services.deadline_scan import scan_deadlines
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.deadline_tasks.deadline_scan_task")
def deadline_scan_task() -> None:
    log.info("deadline scan: %s", scan_deadlines())
