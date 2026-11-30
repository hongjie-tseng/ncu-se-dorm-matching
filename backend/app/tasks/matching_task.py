from app.core.enums import MatchingMode
from app.services.matching.job_service import MatchingJobService
from app.tasks.celery_app import celery_app


@celery_app.task(name="app.tasks.matching_task.run_matching_task", time_limit=3600)
def run_matching_task(batch_id: int, mode: str) -> None:
    MatchingJobService.run_matching(batch_id, MatchingMode(mode))
