"""演算法參數（對應 AlgorithmVersion.parameters 的 JSON）。

開發者在 8.1 建立新版本時只改這份 JSON；正式媒合時整份存入
MatchingBatch.params_snapshot，確保結果可重現。
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, fields


@dataclass(frozen=True)
class EngineParams:
    # --- 相容性計分 ---
    # 雙方偏好相同時：主要項目權重／次要項目權重（各項先正規化到 0～1）
    primary_weight: float = 0.7
    secondary_weight: float = 0.3
    # 雙方偏好不同時：兩項各占一半（文件 C：「偏好不同時，兩項各占一半」）
    cross_weight: float = 0.5
    # 共同興趣數 + 相同生活習慣題數 <= 此值 → 不相容（文件 C：≤ 1）
    incompatible_threshold: int = 1

    # --- 宿舍志願計分（每位學生）---
    pref_score_1: float = 3.0
    pref_score_2: float = 2.0
    pref_score_3: float = 1.0
    pref_score_none: float = 0.0

    # --- 交換改良整體分數 = compat_weight * 室友相容度總和 + dorm_weight * 志願分數總和 ---
    compat_weight: float = 10.0
    dorm_weight: float = 1.0
    max_swap_passes: int = 3

    def pref_score(self, rank: int | None) -> float:
        return {1: self.pref_score_1, 2: self.pref_score_2, 3: self.pref_score_3}.get(
            rank, self.pref_score_none
        )

    @classmethod
    def from_dict(cls, data: dict | None) -> "EngineParams":
        data = data or {}
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"未知的演算法參數：{sorted(unknown)}")
        return cls(**data)

    def to_dict(self) -> dict:
        return asdict(self)
