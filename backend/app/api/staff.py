"""管理員後台 /api/admin/*、開發者控制台 /api/dev/*、共用統計 /api/stats（Controller 編排流程）。"""
from typing import Optional

from fastapi import APIRouter, Depends

from app import schemas
from app.core.database import UnitOfWork, get_uow
from app.core.enums import MatchingMode, Role
from app.core.errors import BusinessError
from app.core.security import CurrentUser, require_role
from app.repositories.core import DeadlineRepository, DormitoryRepository
from app.services.admin_services import AllocationQueryService, DormitoryService, ReviewService
from app.services.analysis_services import AlgorithmVersionService, SatisfactionStatsService
from app.services.common import NotificationService, OperationLogService, current_year
from app.services.deadline_scan import auto_approve_pending
from app.services.matching.job_service import MatchingJobService
from app.services.matching.loader import load_rooms
from app.services.matching.simulation_service import SimulationService
from app.services.matching.simulator import SimulationSpec
from app.services.schedule_service import Phase, ScheduleService

admin = APIRouter(prefix="/api/admin", tags=["宿舍管理員"])
dev = APIRouter(prefix="/api/dev", tags=["開發者"])
stats = APIRouter(prefix="/api/stats", tags=["統計"])

ADMIN = require_role(Role.ADMIN)
DEV = require_role(Role.DEVELOPER)
STAFF = require_role(Role.ADMIN, Role.DEVELOPER)


def dispatch_matching(batch_id: int, mode: MatchingMode) -> None:
    """交易 commit 後才派發 Celery；派發失敗則另開交易把批次記為失敗。"""
    from app.tasks.matching_task import run_matching_task
    try:
        run_matching_task.delay(batch_id, mode.value)
    except Exception as exc:
        uow = UnitOfWork(mode)
        try:
            with uow.transaction() as db:
                MatchingJobService(db, mode).mark_failed(batch_id, f"任務派發失敗：{exc}")
        finally:
            uow.close()
        raise BusinessError("DISPATCH_FAILED", "媒合任務派發失敗，請稍後再試")


# ======================================================== 6.1 / 6.2
@admin.get("/dormitories", response_model=list[schemas.DormitoryOut])
def list_dorms(_: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    return DormitoryRepository(uow.session).list()


@admin.post("/dormitories", response_model=schemas.DormitoryOut, status_code=201)
def create_dorm(body: schemas.DormitoryIn, _: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        return DormitoryService(db).create_dormitory(body.dormitory_name, body.gender_policy, body.total_floors,
                                                     body.dormitory_status, body.description)


@admin.patch("/dormitories/{dormitory_id}", response_model=schemas.DormitoryOut)
def patch_dorm(dormitory_id: int, body: schemas.DormitoryPatch, _: CurrentUser = Depends(ADMIN),
               uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        return DormitoryService(db).update_dormitory(dormitory_id, **body.model_dump(exclude_none=True))


@admin.post("/dormitories/{dormitory_id}/rooms", response_model=schemas.RoomOut, status_code=201)
def create_room(dormitory_id: int, body: schemas.RoomIn, _: CurrentUser = Depends(ADMIN),
                uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        return DormitoryService(db).create_room(dormitory_id, body.room_number, body.capacity, body.room_status)


@admin.get("/dormitories/{dormitory_id}/rooms", response_model=list[schemas.RoomOut])
def list_rooms(dormitory_id: int, year: Optional[int] = None, _: CurrentUser = Depends(ADMIN),
               uow: UnitOfWork = Depends(get_uow)):
    return DormitoryService(uow.session).list_rooms(dormitory_id, year or current_year())


@admin.patch("/rooms/{room_id}", response_model=schemas.RoomOut)
def patch_room(room_id: int, status: str, _: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        svc = DormitoryService(db)
        room = svc.update_room_status(room_id, status, current_year())
        return {**schemas.RoomOut.model_validate(room).model_dump(), "occupied": svc.occupied_of(room.room_id,
                                                                                              current_year())}


@admin.get("/bed-usage")
def bed_usage(year: Optional[int] = None, _: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    return DormitoryService(uow.session).get_bed_usage(year or current_year())


# ======================================================== 學年度切換（管理員）
@admin.get("/years")
def years(_: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    """有資料（期程、申請或批次）的學年度＋當學年度；過去年度僅供查詢。"""
    return ScheduleService(uow.session).known_years(current_year())


# ======================================================== 7.1 審核
@admin.get("/applications", response_model=list[schemas.ApplicationOut])
def search_applications(year: Optional[int] = None, status: Optional[str] = None, kind: Optional[str] = None,
                        _: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    return ReviewService(uow.session).search(year or current_year(), status, kind)


@admin.post("/applications/{application_id}/review")
def review(application_id: int, body: schemas.ReviewIn, user: CurrentUser = Depends(ADMIN),
           uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        reviews = ReviewService(db)
        app = reviews.review(application_id, user.user_id, body.approve, body.reason)
        can_reapply = ScheduleService(db).in_phase(app.academic_year, Phase.APPLICATION)
        NotificationService(db).review_result(reviews.people_of(app), body.approve, app.rejection_reason,
                                              can_reapply)
        return {"application_id": app.application_id, "review_status": app.review_status}


# ======================================================== 7.2 正式媒合
@admin.get("/matching/preflight")
def preflight(_: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    """只做啟動前檢查（不建立批次）。"""
    return MatchingJobService(uow.session).preflight_report(current_year())


@admin.get("/matching", response_model=list[schemas.BatchOut])
def formal_batches(year: Optional[int] = None, _: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    svc = MatchingJobService(uow.session)
    return svc.describe(svc.batches.list(year or current_year()))


@admin.post("/matching", status_code=202)
def start_formal(body: Optional[schemas.FormalMatchingIn] = None, user: CurrentUser = Depends(ADMIN),
                 uow: UnitOfWork = Depends(get_uow)):
    year = current_year()
    with uow.transaction() as db:
        auto_approve_pending(db, year)            # 申請已截止仍待審核 → 先由系統自動核准（排程可能還沒掃到）
        batch_id = MatchingJobService(db).prepare_batch(
            year, user.user_id, user.role, body.version_id if body else None).batch_id
    dispatch_matching(batch_id, MatchingMode.FORMAL)
    return {"batch_id": batch_id}


@admin.get("/matching/{batch_id}", response_model=schemas.BatchOut)
def batch_status(batch_id: int, _: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    svc = MatchingJobService(uow.session)
    return svc.describe([svc.get_batch(batch_id)])[0]                  # 前端輪詢


@admin.post("/matching/{batch_id}/publish", response_model=schemas.BatchOut)
def publish(batch_id: int, user: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        svc = MatchingJobService(db)
        batch, students = svc.publish(batch_id, user.user_id)
        NotificationService(db).results_published(students)
        return svc.describe([batch])[0]


@admin.post("/matching/{batch_id}/void", response_model=schemas.BatchOut)
def void(batch_id: int, user: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        svc = MatchingJobService(db)
        return svc.describe([svc.void(batch_id, user.user_id, user.role)])[0]


# ======================================================== 7.3 / 7.4 / 7.5
@admin.get("/allocations")
def allocations(dormitory_id: Optional[int] = None, status: Optional[str] = None, year: Optional[int] = None,
                _: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    return AllocationQueryService(uow.session).query(year or current_year(), dormitory_id, status)


@admin.get("/operation-logs", response_model=list[schemas.OperationLogOut])
def operation_logs(year: Optional[int] = None, op_type: Optional[str] = None, status: Optional[str] = None,
                   _: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    return OperationLogService(uow.session).search_with_names(year or current_year(), op_type, status)


@admin.get("/schedule", response_model=Optional[schemas.ScheduleOut])
def get_schedule(year: Optional[int] = None, _: CurrentUser = Depends(ADMIN), uow: UnitOfWork = Depends(get_uow)):
    return DeadlineRepository(uow.session).get(year or current_year())


@admin.put("/schedule", response_model=schemas.ScheduleOut)
def set_schedule(body: schemas.ScheduleIn, year: Optional[int] = None, user: CurrentUser = Depends(ADMIN),
                 uow: UnitOfWork = Depends(get_uow)):
    year = year or current_year()
    if year < current_year():
        raise BusinessError("PAST_YEAR", f"{year} 學年度為過去年度，僅供查詢，不能修改期程")
    with uow.transaction() as db:
        return ScheduleService(db).set_schedule(year, user.user_id, body.model_dump())


# ======================================================== 8.1 版本
@dev.get("/versions", response_model=list[schemas.VersionOut])
def versions(_: CurrentUser = Depends(DEV), uow: UnitOfWork = Depends(get_uow)):
    return AlgorithmVersionService(uow.session).list_versions()


@dev.get("/versions/default-parameters")
def default_parameters(_: CurrentUser = Depends(DEV)):
    return AlgorithmVersionService.default_parameters()


@dev.post("/versions", response_model=schemas.VersionOut, status_code=201)
def create_version(body: schemas.VersionIn, user: CurrentUser = Depends(DEV), uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        return AlgorithmVersionService(db).create_version(body.version_code, body.parameters,
                                                          body.target_academic_year, user.user_id)


@dev.put("/versions/{version_id}", response_model=schemas.VersionOut)
def update_version(version_id: int, parameters: dict, _: CurrentUser = Depends(DEV),
                   uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        return AlgorithmVersionService(db).update_version(version_id, parameters)


# ======================================================== 8.5 學生資料模擬
@dev.post("/datasets", response_model=schemas.DatasetOut, status_code=201)
def create_dataset(body: schemas.DatasetIn, user: CurrentUser = Depends(DEV), uow: UnitOfWork = Depends(get_uow)):
    with uow.transaction() as db:
        return SimulationService(db).create_dataset(
            name=body.name, spec=SimulationSpec(**body.spec.model_dump(exclude_none=True)), source=body.source,
            reference_year=body.reference_year, rooms=load_rooms(db), created_by=user.user_id)


@dev.get("/datasets", response_model=list[schemas.DatasetOut])
def list_datasets(_: CurrentUser = Depends(DEV), uow: UnitOfWork = Depends(get_uow)):
    return SimulationService(uow.session).list()


@dev.get("/datasets/{dataset_id}/summary")
def dataset_summary(dataset_id: int, _: CurrentUser = Depends(DEV), uow: UnitOfWork = Depends(get_uow)):
    return SimulationService(uow.session).summary(dataset_id)


# ======================================================== 8.2 / 8.3 測試媒合與紀錄
@dev.post("/test-runs", status_code=202)
def test_run(body: schemas.TestRunIn, user: CurrentUser = Depends(DEV)):
    uow = UnitOfWork(MatchingMode.TEST)                      # 寫入 sim schema
    try:
        with uow.transaction() as db:
            batch_id = MatchingJobService(db, MatchingMode.TEST).prepare_batch(
                body.academic_year, user.user_id, user.role, body.version_id, body.dataset_id).batch_id
    finally:
        uow.close()
    dispatch_matching(batch_id, MatchingMode.TEST)
    return {"batch_id": batch_id, "schema": "sim"}


@dev.get("/batches", response_model=list[schemas.BatchOut])
def batches(year: Optional[int] = None, mode: MatchingMode = MatchingMode.FORMAL, _: CurrentUser = Depends(DEV)):
    uow = UnitOfWork(mode)
    try:
        svc = MatchingJobService(uow.session, mode)
        return svc.describe(svc.batches.list(year))
    finally:
        uow.close()


@dev.post("/test-runs/{batch_id}/void", response_model=schemas.BatchOut)
def void_test(batch_id: int, user: CurrentUser = Depends(DEV)):
    uow = UnitOfWork(MatchingMode.TEST)
    try:
        with uow.transaction() as db:
            svc = MatchingJobService(db, MatchingMode.TEST)
            return svc.describe([svc.void(batch_id, user.user_id, user.role)])[0]
    finally:
        uow.close()


# ======================================================== 8.4
@stats.get("/satisfaction")
def satisfaction(year: Optional[int] = None, _: CurrentUser = Depends(STAFF), uow: UnitOfWork = Depends(get_uow)):
    return SatisfactionStatsService(uow.session).stats(year or current_year())
