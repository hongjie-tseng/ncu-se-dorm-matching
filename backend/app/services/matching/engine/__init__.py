"""適性媒合引擎（純函式庫，只使用 Python 標準函式庫）。"""
from .engine import BedAssigner, MatchingEngine
from .feasibility import FeasibilityChecker
from .params import EngineParams
from .scorer import Scorer
from .types import (
    PRIORITY_INTEREST,
    PRIORITY_LIFESTYLE,
    Assignment,
    InfeasibleError,
    MatchingOutput,
    MatchingUnit,
    QualityReport,
    RoomSlot,
    Shortage,
)

__all__ = [
    "MatchingEngine", "BedAssigner", "FeasibilityChecker", "EngineParams", "Scorer",
    "MatchingUnit", "RoomSlot", "Assignment", "MatchingOutput", "QualityReport",
    "Shortage", "InfeasibleError", "PRIORITY_INTEREST", "PRIORITY_LIFESTYLE",
]
