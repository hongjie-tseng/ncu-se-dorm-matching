"""[7.2] 正式媒合、[8.2] 測試媒合 共用的批次作業。

方法都只操作傳入的 Session；交易由呼叫端的 UnitOfWork 控制。
  prepare_batch  → 前置檢查、advisory lock、決定版本與資料來源、建立 MatchingBatch（執行中）
  （Controller commit 後派發 Celery）
  run_matching   → Worker：載入 → 引擎 → 驗證器 → 寫入（待公布）；失敗另開交易記為失敗
  publish / void → 公布或作廢
"""
from __future__ import annotations

import traceback
import zlib

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import UnitOfWork, advisory_xact_lock
from app.core.enums import BatchStatus, Gender, MatchingMode, OperationType, Role
from app.core.errors import BusinessError, Conflict, NotFound
from app.models import AlgorithmVersion, MatchingBatch
from app.repositories.core import (
    AlgorithmVersionRepository,
    ApplicationRepository,
    DormitoryRepository,
    MatchingBatchRepository,
    MatchingResultRepository,
)
from app.services.common import SYSTEM_OPERATOR, OperationLogService, now
from app.services.matching.baseline import RandomAllocationError, random_baseline
from app.services.matching.engine import EngineParams, MatchingEngine
from app.services.matching.loader import load_rooms, load_units
from app.services.matching.simulation_service import SimulationService
from app.services.matching.validator import ResultValidator
from app.services.schedule_service import Phase, ScheduleService

SOURCE_APPLICATIONS = "approved_applications"
SOURCE_SIMULATED = "simulated"


def _lock_key(year: int, mode: MatchingMode) -> int:
    return zlib.crc32(f"matching:{mode.value}:{year}".encode())


class MatchingJobService:
    def __init__(self, db: Session, mode: MatchingMode = MatchingMode.FORMAL):
        """db 必須以相同 mode 建立（UnitOfWork(mode)）。"""
        self.db, self.mode = db, mode
        self.batches = MatchingBatchRepository(db)
        self.results = MatchingResultRepository(db)
        self.versions = AlgorithmVersionRepository(db)
        self.apps = ApplicationRepository(db)
        self.dorms = DormitoryRepository(db)
        self.schedule = ScheduleService(db)
        self.oplog = OperationLogService(db)

    # ------------------------------------------------------------ 建立批次
    def prepare_batch(self, year: int, operator_id: str, operator_role: str,
                      version_id: int | None = None, dataset_id: int | None = None) -> MatchingBatch:
        advisory_xact_lock(self.db, _lock_key(year, self.mode))
        if self.mode == MatchingMode.FORMAL:
            if dataset_id is not None:
                raise BusinessError("FORMAL_NO_SIM", "正式媒合只能使用核准的住宿申請")
            self.preflight_check(year)
        elif self.batches.in_progress(year):
            raise Conflict("IN_PROGRESS", "此學年度已有執行中或待公布的測試批次，請先作廢")

        version = self.resolve_version(year, version_id)
        params = EngineParams.from_dict(version.parameters)          # 參數不合法會在此擋下
        source = ({"type": SOURCE_SIMULATED, "dataset_id": SimulationService(self.db).get(dataset_id).dataset_id}
                  if dataset_id else {"type": SOURCE_APPLICATIONS, "academic_year": year})
        batch = MatchingBatch(academic_year=year, version_id=version.version_id,
                              params_snapshot={"engine": params.to_dict(), "data_source": source},
                              execution_status=BatchStatus.RUNNING.value, executed_at=now())
        try:
            self.batches.create(batch)
        except IntegrityError:
            raise Conflict("IN_PROGRESS", "此學年度已有進行中或已公布的批次")
        if self.mode == MatchingMode.FORMAL:
            version.is_locked = True                                  # 用於正式媒合即鎖定
            self.oplog.record(year=year, operator_id=operator_id, operator_role=operator_role,
                              op_type=OperationType.MATCHING, target_type="MatchingBatch",
                              target_id=batch.batch_id)
        return batch

    def preflight_check(self, year: int) -> None:
        problems = self.preflight_problems(year)
        if problems:
            raise BusinessError("PREFLIGHT_FAILED", "正式媒合啟動前檢查未通過", details={"problems": problems})

    def preflight_report(self, year: int) -> dict:
        """[7.2] 只做啟動前檢查、不建立批次，供管理員在按下「執行」前檢視。"""
        version = self.versions.latest_for_year(year)
        problems = self.preflight_problems(year)
        return {"ok": not problems, "problems": problems,
                "pending_reviews": self.apps.count_pending(year),
                # 申請已截止但仍有待審核：啟動正式媒合時會先由系統自動核准
                "auto_approve_on_start": self.schedule.in_phase(year, Phase.AFTER_APPLICATION),
                "approved_applications": len(self.apps.list_approved(year)),
                "version": {"version_id": version.version_id, "version_code": version.version_code}
                if version else None,
                # 可選的版本：只限適用本學年度的版本（管理員只能選、不能改參數）
                "versions": [{"version_id": v.version_id, "version_code": v.version_code,
                              "parameters": v.parameters, "is_locked": v.is_locked, "created_by": v.created_by,
                              "created_at": v.created_at} for v in self.versions.list_for_year(year)]}

    def describe(self, batches: list[MatchingBatch]) -> list[dict]:
        """批次 + 衍生資訊（版本代碼、啟動者、測試資料集名稱），不改資料表。"""
        codes = {v.version_id: v.version_code for v in self.versions.list()}
        operators = self.oplog.repo.first_operator("MatchingBatch", [b.batch_id for b in batches]) \
            if self.mode == MatchingMode.FORMAL else {}
        sims = SimulationService(self.db)
        out = []
        for b in batches:
            src = (b.params_snapshot or {}).get("data_source", {})
            ds_name = None
            if src.get("type") == SOURCE_SIMULATED:
                try:
                    ds_name = sims.get(src["dataset_id"]).name
                except Exception:
                    ds_name = f"資料集 #{src.get('dataset_id')}"
            out.append({**{c.name: getattr(b, c.name) for c in MatchingBatch.__table__.columns},
                        "version_code": codes.get(b.version_id), "operator_id": operators.get(str(b.batch_id)),
                        "dataset_name": ds_name})
        return out

    def preflight_problems(self, year: int) -> list[str]:
        problems = []
        if not self.schedule.in_phase(year, Phase.AFTER_APPLICATION):
            problems.append("住宿申請期限尚未截止")
        pending = self.apps.count_pending(year)
        if pending and not self.schedule.in_phase(year, Phase.AFTER_APPLICATION):
            problems.append(f"尚有 {pending} 筆申請待審核")     # 截止後的待審核會在啟動時自動核准
        for g in Gender:
            if self.dorms.count_active(g.value) < 3:
                problems.append(f"{g.value}生啟用中宿舍少於 3 棟")
        try:
            if not load_rooms(self.db):
                problems.append("沒有可用房間")
        except Exception as e:                       # 床位數與容量不符等
            problems.append(f"房床資料不完整：{e}")
        if self.batches.exists_published(year):
            problems.append("該學年度已有已公布的正式批次，不得重新執行")
        if self.batches.in_progress(year):
            problems.append("該學年度已有執行中或待公布的批次，請先公布或作廢")
        return problems

    def resolve_version(self, year: int, version_id: int | None) -> AlgorithmVersion:
        if self.mode == MatchingMode.FORMAL:
            # 管理員可從「適用本學年度」的版本中選擇；未指定時用最新版本
            v = self.versions.get(version_id) if version_id else self.versions.latest_for_year(year)
            if v is None:
                raise BusinessError("NO_VERSION", f"沒有適用 {year} 學年度的演算法版本，請開發者先建立")
            if v.target_academic_year != year:
                raise BusinessError("VERSION_YEAR", f"版本 {v.version_code} 適用 {v.target_academic_year} 學年度，"
                                                    f"不能用於 {year} 學年度正式媒合")
            return v
        v = self.versions.get(version_id) if version_id else self.versions.latest_for_year(year)
        if v is None:
            raise NotFound("NO_VERSION", "查無演算法版本")
        return v

    def mark_failed(self, batch_id: int, message: str) -> None:
        b = self.batches.lock(batch_id)
        if b is not None:
            b.execution_status = BatchStatus.FAILED.value
            b.error_log = message[:20000]
            if self.mode == MatchingMode.FORMAL:
                self.oplog.record(year=b.academic_year, operator_id=SYSTEM_OPERATOR,
                                  operator_role=Role.SYSTEM.value, op_type=OperationType.MATCHING,
                                  target_type="MatchingBatch", target_id=batch_id, success=False)

    # ------------------------------------------------------------ Worker 執行
    @staticmethod
    def run_matching(batch_id: int, mode: MatchingMode) -> None:
        """由 Celery Worker 呼叫。成功 → 待公布；任何失敗 → 整批回復並在新交易中記為失敗。"""
        uow = UnitOfWork(mode)
        try:
            with uow.transaction() as db:
                svc = MatchingJobService(db, mode)
                batch = svc.batches.lock(batch_id)
                if batch is None or batch.execution_status != BatchStatus.RUNNING.value:
                    return
                source = batch.params_snapshot["data_source"]
                units = (SimulationService(db).load_units(source["dataset_id"])
                         if source["type"] == SOURCE_SIMULATED else load_units(db, batch.academic_year))
                rooms = load_rooms(db)
                output = MatchingEngine().run(units, rooms, EngineParams.from_dict(batch.params_snapshot["engine"]))

                violations = ResultValidator().validate(output.assignments, units, rooms)
                if violations:
                    raise RuntimeError("結果驗證未通過：\n" + "\n".join(map(str, violations[:50])))

                svc.results.save_all(batch_id, [{"student_id": a.student_id, "bed_id": a.bed_id}
                                                for a in output.assignments])
                report = output.report.to_dict()
                if mode == MatchingMode.TEST:
                    # 測試媒合附上「隨機分配」對照組（同一批資料，固定種子取平均），比較引擎是否優於隨機
                    try:
                        report["random_baseline"] = random_baseline(
                            units, rooms, EngineParams.from_dict(batch.params_snapshot["engine"]))
                    except RandomAllocationError as e:
                        report["random_baseline"] = {"error": str(e)}
                batch.quality_report = report
                batch.execution_status = BatchStatus.PENDING_PUBLISH.value
                if mode == MatchingMode.FORMAL:
                    svc.oplog.record(year=batch.academic_year, operator_id=SYSTEM_OPERATOR,
                                     operator_role=Role.SYSTEM.value, op_type=OperationType.MATCHING,
                                     target_type="MatchingBatch", target_id=batch_id)
        except Exception as exc:
            with uow.transaction() as db:
                MatchingJobService(db, mode).mark_failed(batch_id, f"{exc}\n\n{traceback.format_exc()}")
        finally:
            uow.close()

    # ------------------------------------------------------------ 公布／作廢
    def get_batch(self, batch_id: int) -> MatchingBatch:
        b = self.batches.get(batch_id)
        if b is None:
            raise NotFound("NOT_FOUND", "查無此批次")
        return b

    def publish(self, batch_id: int, admin_id: str) -> tuple[MatchingBatch, list[str]]:
        """回傳 (批次, 要通知的學生)；通知由呼叫端交給 NotificationService。"""
        if self.mode != MatchingMode.FORMAL:
            raise BusinessError("TEST_BATCH", "測試批次不可公布")
        b = self.batches.lock(batch_id)
        if b is None or b.execution_status != BatchStatus.PENDING_PUBLISH.value:
            raise Conflict("NOT_PUBLISHABLE", "只有「待公布」的批次可以公布")
        if not self.schedule.in_phase(b.academic_year, Phase.CONFIRM):
            raise BusinessError("CONFIRM_DEADLINE", "床位確認期限須晚於公布時間，請先調整作業期程")
        b.execution_status = BatchStatus.PUBLISHED.value
        b.published_at, b.published_by = now(), admin_id
        self.oplog.record(year=b.academic_year, operator_id=admin_id, operator_role=Role.ADMIN.value,
                          op_type=OperationType.MATCHING, target_type="MatchingBatch", target_id=batch_id)
        return b, [r.MatchingResult.student_id for r in self.results.list(batch_id)]

    def void(self, batch_id: int, operator_id: str, operator_role: str) -> MatchingBatch:
        b = self.batches.lock(batch_id)
        if b is None or b.execution_status not in (BatchStatus.PENDING_PUBLISH.value, BatchStatus.FAILED.value):
            raise Conflict("NOT_VOIDABLE", "只有「待公布」或「失敗」的批次可以作廢")
        b.execution_status = BatchStatus.VOIDED.value
        if self.mode == MatchingMode.FORMAL:
            self.oplog.record(year=b.academic_year, operator_id=operator_id, operator_role=operator_role,
                              op_type=OperationType.MATCHING, target_type="MatchingBatch", target_id=batch_id)
        return b
