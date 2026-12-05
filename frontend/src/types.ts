// 後端 API 回應型別（對應 backend/app/schemas.py 與各 API 回傳的 dict）

export type Role = "學生" | "宿舍管理員" | "開發者";

export type Me = {
  user_id: string; role: Role; name: string; academic_year: number;
  department?: string; year_level?: string; gender?: "男" | "女";
};

export type Schedule = {
  academic_year: number;
  team_initiate_deadline: string; team_reply_deadline: string;
  application_open_at: string; application_deadline: string; allocation_confirm_deadline: string;
};

export type Lifestyle = Record<string, string>;
export type Options = { lifestyle: Record<string, string[]>; interests: { interest_id: number; interest_name: string }[] };

export type Eligibility = {
  kind: "個人" | "組隊"; team_id: number | null;
  dorm_options: { dormitory_id: number; dormitory_name: string }[];
  privacy_notice: string; deadline: string;
};

export type Application = {
  application_id: number; application_student_id: string; team_application_id: number | null;
  academic_year: number; submitted_at: string; review_status: string; reviewed_at: string | null;
  rejection_reason: string | null; reviewed_by_admin: string | null;
  kind: "個人" | "組隊"; team_size: number; applicant_name: string; department: string; gender: string;
  matching_priority: string | null;
  lifestyle: (Lifestyle & { matching_priority: string }) | null;
  preferences: { preference_rank: number; dormitory_id: number; dormitory_name: string }[];
  interests: { interest_id: number }[];
};

export type Team = {
  team_application_id: number; team_status: string; leader: string; leader_name: string | null; leader_brief: string | null;
  members: { student_id: string; name: string | null; brief: string | null; decision: string; response_time: string | null }[];
  reply_deadline: string; leader_not_submitted: boolean; application_id: number | null;
};

/** 發起組隊時輸入學號查到的同學（GET /teams/candidates/{學號}） */
export type Candidate = { student_id: string; name: string; department: string; year_level: string };

export type Roommate = {
  display_name: string; department: string; year_level: string; bed_number: number;
  lifestyle: Lifestyle; interests: string[]; filled_by_leader: boolean; same_team: boolean;
};
export type MyResult = {
  dormitory_id: number; dormitory_name: string; room_number: string; capacity: number; bed_number: number;
  allocation_status: string; satisfaction: string | null; dissatisfaction_reason: string | null;
  preference_rank: number | null; my_interests: string[]; roommates: Roommate[]; confirm_deadline: string;
  expired: boolean;      // 逾期未確認（畫面視為已放棄）
  can_rate: boolean;     // 已確認或已放棄，且仍在床位確認期限內
};

export type Notification = {
  notification_id: number; notification_type: string; title: string; content: string;
  link_url: string | null; is_read: boolean; created_at: string;
};

export type Dorm = {
  dormitory_id: number; dormitory_name: string; gender_policy: "男" | "女"; total_floors: number;
  dormitory_status: string; description: string | null;
};
export type Room = {
  room_id: number; dormitory_id: number; room_number: string; capacity: 1 | 2 | 4; room_status: string; floor: number | null;
  occupied: number;      // 該學年度已公布結果中入住（未放棄）的人數
};
export type BedUsage = {
  dormitory_id: number; dormitory_name: string; gender_policy: "男" | "女"; dormitory_status: string;
  total_beds: number; allocated_beds: number; empty_beds: number;
};

export type QualityReport = {
  total_students: number; rooms_used: number; incompatible_rooms: number; single_rooms_used: number;
  empty_beds: number; unused_beds_total: number; cross_priority_rooms: number; unpreferred_count: number;
  first_choice_rate: number; avg_compatibility: number;
  random_baseline?: RandomBaseline;     // 測試媒合才有：隨機分配對照組
};
export type RandomBaseline = {
  runs?: number; seeds?: string; error?: string;
  first_choice_rate?: number; avg_compatibility?: number; incompatible_rooms?: number; unpreferred_count?: number;
  cross_priority_rooms?: number; rooms_used?: number; empty_beds?: number;
};
export type Batch = {
  batch_id: number; academic_year: number; version_id: number; execution_status: string;
  executed_at: string | null; params_snapshot: Record<string, unknown>; quality_report: QualityReport | null;
  error_log: string | null; published_at: string | null; published_by: string | null;
  version_code: string | null; operator_id: string | null; dataset_name: string | null;
};
export type Preflight = {
  ok: boolean; problems: string[]; pending_reviews: number; approved_applications: number; auto_approve_on_start: boolean;
  version: { version_id: number; version_code: string } | null;
  versions: { version_id: number; version_code: string; parameters: Params; is_locked: boolean; created_by: string; created_at: string }[];
};

export type Allocation = {
  student_id: string; name: string; gender: string; dormitory_id: number; dormitory_name: string;
  room_number: string; bed_number: number; allocation_status: string;
};

export type OpLog = {
  log_id: number; academic_year: number; operator_id: string; operator_name: string | null; operator_role: string;
  operation_type: string; target_type: string; target_id: string; result_status: string; created_at: string;
};

export type Params = Record<string, number>;
export type Version = {
  version_id: number; version_code: string; parameters: Params; target_academic_year: number;
  created_by: string; created_at: string; is_locked: boolean;
};
export type Dataset = {
  dataset_id: number; name: string; source: string; reference_year: number | null; generator_params: Record<string, unknown>;
  student_count: number; unit_count: number; created_by: string; created_at: string;
};

export type SatisfactionStats = {
  academic_year: number; published: boolean; participants?: number; by_status?: Record<string, number>;
  counts?: Record<string, number>; satisfied_rate?: number | null;
  by_priority?: Record<string, { counts: Record<string, number>; satisfied_rate: number | null }>;
  dissatisfaction_reasons?: string[]; quality_report?: QualityReport | null;
};
