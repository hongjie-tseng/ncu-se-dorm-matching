// 7.4 操作紀錄查詢（OperationLog 只可新增，不提供修改或刪除）
// 串接：GET /admin/operation-logs?op_type=&status=
import { useState } from "react";
import { qs } from "../../api";
import { Callout, fmt, Icon, Loading, PageHead } from "../../components/ui";
import { OP_TYPES, operatorLabel } from "../../constants";
import { useApi } from "../../hooks";
import type { OpLog } from "../../types";
import { useYear } from "../../year";

const TYPE_COLOR: Record<string, string> = { 組隊狀態變更: "purple", 申請審核: "teal", 正式媒合: "coral", 床位確認與放棄: "green", 期程設定: "amber" };
const ROLE_COLOR: Record<string, string> = { 宿舍管理員: "coral", 學生: "purple", 系統: "gray", 開發者: "teal" };

export default function LogsPage() {
  const [type, setType] = useState("全部");
  const [role, setRole] = useState("全部");
  const [q, setQ] = useState("");
  const Y = useYear();
  const { data, error, reload, loading } = useApi<OpLog[]>(`/admin/operation-logs${qs({ year: Y.year })}`);
  if (!data) return <Loading error={error} onRetry={reload} />;
  const rows = data.filter((l) => (type === "全部" || l.operation_type === type) && (role === "全部" || l.operator_role === role)
    && (!q || (l.operator_name ?? "").includes(q) || l.operator_id.includes(q) || l.target_id.includes(q)));

  return (
    <>
      <PageHead title="操作紀錄" desc={`${Y.year} 學年度・所有關鍵操作皆自動記錄（共 ${data.length} 筆）`}
        right={<button className="btn btn-ghost" onClick={reload} disabled={loading}><Icon name="refresh" size={18} />重新整理</button>} />
      <div style={{ marginBottom: 18 }}><Callout kind="info"><b>紀錄僅可新增。</b>系統與資料庫層皆禁止修改或刪除操作紀錄，以確保稽核完整性。</Callout></div>

      <div className="card">
        <div className="chips" style={{ marginBottom: 14 }}>
          {["全部", ...OP_TYPES].map((t) => <button key={t} className={`chip ${type === t ? "on" : ""}`} onClick={() => setType(t)} style={{ height: 34 }}>{t}</button>)}
        </div>
        <div className="row" style={{ marginBottom: 16 }}>
          <div style={{ position: "relative", flex: "1 1 220px" }}>
            <span style={{ position: "absolute", left: 12, top: 11, color: "var(--ink-3)" }}><Icon name="search" size={20} /></span>
            <input className="input" style={{ paddingLeft: 40 }} placeholder="搜尋操作者或目標編號" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <select className="select" style={{ width: "auto" }} value={role} onChange={(e) => setRole(e.target.value)} aria-label="角色">
            {["全部", "宿舍管理員", "學生", "開發者", "系統"].map((r) => <option key={r} value={r}>角色：{r}</option>)}
          </select>
        </div>

        <div className="table-wrap to-cards">
          <table className="table">
            <thead><tr><th>#</th><th>時間</th><th>操作者</th><th>角色</th><th>操作類型</th><th>目標</th><th>結果</th></tr></thead>
            <tbody>
              {rows.map((l) => (
                <tr key={l.log_id}>
                  <td className="muted">{l.log_id}</td>
                  <td className="muted">{fmt(l.created_at)}</td>
                  <td><b>{l.operator_name ?? operatorLabel(l.operator_id)}</b><div className="small muted">{l.operator_id}</div></td>
                  <td><span className={`tag ${ROLE_COLOR[l.operator_role] ?? "gray"}`}>{l.operator_role}</span></td>
                  <td><span className={`tag ${TYPE_COLOR[l.operation_type] ?? "gray"}`}>{l.operation_type}</span></td>
                  <td className="small"><span className="muted">{l.target_type}</span> #{l.target_id}</td>
                  <td><b>{l.result_status}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="m-list">
          {rows.map((l) => (
            <div key={l.log_id} className="m-item">
              <div className="row between" style={{ flexWrap: "nowrap" }}><span className={`tag ${TYPE_COLOR[l.operation_type] ?? "gray"}`}>{l.operation_type}</span><span className="small muted">{fmt(l.created_at)}</span></div>
              <div style={{ marginTop: 8, fontSize: 14 }}><b>{l.operator_name ?? operatorLabel(l.operator_id)}</b> → {l.target_type} #{l.target_id}：<b>{l.result_status}</b></div>
            </div>
          ))}
        </div>
        {rows.length === 0 && <div className="empty">沒有符合條件的紀錄</div>}
      </div>
    </>
  );
}
