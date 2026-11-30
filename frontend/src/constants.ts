// 只屬於畫面的常數（標籤文字、配色、參數說明）。業務資料一律向後端查詢。

export const LIFESTYLE_LABELS: Record<string, string> = {
  bedtime_preference: "睡眠時間", ac_usage_preference: "冷氣使用", preferred_ac_temperature: "冷氣溫度",
  snoring: "是否打呼", cleaning_frequency: "整潔習慣（清掃頻率）", noise_tolerance: "房內可講電話／開會",
  wake_up_preference: "起床時間",
};

// 宿舍卡片配色：依宿舍順序輪替（純外觀）
const HUES: [string, string][] = [
  ["#9cc4ff", "#3b7ddd"], ["#ffd88a", "#f59e0b"], ["#b7e4a5", "#16a34a"],
  ["#ffb199", "#ff7a59"], ["#a596ff", "#5b4bdb"], ["#7ee0d2", "#14b8a6"],
];
export const dormHue = (dormitoryId: number) => HUES[(dormitoryId - 1 + HUES.length) % HUES.length];

// 8.1 演算法參數的分組與說明（鍵名對應後端 EngineParams）
export const PARAM_META: { group: string; items: { key: string; label: string; step: number; desc: string }[] }[] = [
  { group: "相容性計分", items: [
    { key: "primary_weight", label: "主要項目權重", step: 0.05, desc: "雙方偏好相同時，主要項目（興趣或生活習慣）的權重" },
    { key: "secondary_weight", label: "次要項目權重", step: 0.05, desc: "雙方偏好相同時，次要項目的權重" },
    { key: "cross_weight", label: "偏好不同時權重", step: 0.05, desc: "雙方偏好不同時，兩項各占的權重" },
    { key: "incompatible_threshold", label: "不相容門檻", step: 1, desc: "共同興趣數 + 相同生活習慣題數 ≤ 此值即視為不相容" },
  ] },
  { group: "宿舍志願計分", items: [
    { key: "pref_score_1", label: "第 1 志願分數", step: 0.5, desc: "" },
    { key: "pref_score_2", label: "第 2 志願分數", step: 0.5, desc: "" },
    { key: "pref_score_3", label: "第 3 志願分數", step: 0.5, desc: "" },
    { key: "pref_score_none", label: "非志願分數", step: 0.5, desc: "" },
  ] },
  { group: "交換改良", items: [
    { key: "compat_weight", label: "相容度權重", step: 1, desc: "整體分數 = 相容度權重 × 室友相容度總和 + 志願權重 × 志願分數總和" },
    { key: "dorm_weight", label: "志願權重", step: 0.5, desc: "" },
    { key: "max_swap_passes", label: "最多交換輪數", step: 1, desc: "" },
  ] },
];

// 7.4 操作類型（對應後端 OperationType）
export const OP_TYPES = ["組隊狀態變更", "申請審核", "正式媒合", "床位確認與放棄", "期程設定"];

export const ROLE_HOME = { 學生: "/student/status", 宿舍管理員: "/admin/applications", 開發者: "/dev/versions" } as const;

/** 後端角色帳號在畫面上的稱呼（職員姓名由 Portal 管理，本系統不存） */
export const operatorLabel = (id: string | null | undefined, name?: string | null) =>
  name ? `${name}（${id}）` : id === "admin" ? "宿舍管理員" : id === "dev" ? "開發者" : id === "SYSTEM" ? "系統排程" : id ?? "—";
