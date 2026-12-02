"""Celery：Redis 僅作 broker，不存任務結果（狀態以 MatchingBatch 為準）。

啟動：
  celery -A app.tasks.celery_app worker -l info -Q matching,default
  celery -A app.tasks.celery_app beat -l info       # 只能跑單一實例
"""
from celery import Celery

from app.core.config import get_settings

celery_app = Celery("dorm", broker=get_settings().redis_url, include=[
    "app.tasks.matching_task", "app.tasks.deadline_tasks"])

celery_app.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_routes={"app.tasks.matching_task.*": {"queue": "matching"}},
    task_always_eager=get_settings().celery_task_always_eager,   # 整合測試時同步執行
    task_eager_propagates=True,
    timezone="Asia/Taipei",
    beat_schedule={
        # 每 10 分鐘掃描一次逾期與提醒（Beat 只派發，不自行執行）
        "deadline-scan": {"task": "app.tasks.deadline_tasks.deadline_scan_task", "schedule": 600.0},
    },
)
