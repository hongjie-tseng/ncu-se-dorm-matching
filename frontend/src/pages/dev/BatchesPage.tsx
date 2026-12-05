// 8.3 執行紀錄與錯誤紀錄查詢（正式／測試批次）
// 串接：GET /dev/batches?year=&mode=formal|test → BatchOut[]（含 params_snapshot、quality_report、error_log）
// 測試批次沒有「公布」：未作廢的那一個顯示為「目前」；狀態篩選只列全部／已作廢／失敗
import { useState } from "react";
import { BaselineCompare, QualityReportView } from "../../components/report";
import { Callout, Drawer, fmt, Icon, Loading, PageHead, pct, StatusTag } from "../../components/ui";
import { operatorLabel } from "../../constants";
import { useApi } from "../../hooks";
import type { Batch } from "../../types";

export default function BatchesPage() {
  const [mode, setMode] = useState<"formal" | "test">("test");
  const [status, setStatus] = useState("全部");
  const [open, setOpen] = useState<Batch | null>(null);
  const q = useApi<Batch[]>(`/dev/batches?mode=${mode}`);
  const list = (q.data ?? []).filter((b) => status === "全部" || b.execution_status === status);
  const label = (s: string) => (mode === "test" && s === "待公布" ? "目前" : s);
  const statuses = mode === "test" ? ["全部", "已作廢", "失敗"] : ["全部", "待公布", "已公布", "已作廢", "失敗"];
  const switchMode = (m: "formal" | "test") => { setMode(m); if (m === "test" && (status === "待公布" || status === "已公布")) setStatus("全部"); };

  return (
    <>
      <PageHead title="執行紀錄" desc="查詢每次媒合的參數、品質報告與錯誤訊息"
        right={<>
          <div className="tabs">
            <button className={`tab ${mode === "formal" ? "on" : ""}`} onClick={() => switchMode("formal")}>正式媒合</button>
            <button className={`tab ${mode === "test" ? "on" : ""}`} onClick={() => switchMode("test")}>測試媒合</button>
          </div>
          <select className="select" style={{ width: "auto" }} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="狀態">
            {statuses.map((s) => <option key={s} value={s}>狀態：{s}</option>)}
          </select>
          <button className="btn btn-ghost" onClick={q.reload}><Icon name="refresh" size={18} /></button>
        </>} />
      {!q.data && <Loading error={q.error} onRetry={q.reload} />}

      <div className="card">
        <div className="table-wrap to-cards">
          <table className="table">
            <thead><tr><th>批次</th><th>學年度</th><th>版本</th>{mode === "test" && <th>資料來源</th>}<th>執行時間</th><th>狀態</th><th>第一志願</th><th>相容度</th><th>不相容房</th><th></th></tr></thead>
            <tbody>
              {list.map((b) => (
                <tr key={b.batch_id}>
                  <td><b>#{b.batch_id}</b></td><td>{b.academic_year}</td><td>{b.version_code}</td>
                  {mode === "test" && <td className="small">{b.dataset_name ?? `${b.academic_year} 核准申請`}</td>}
                  <td className="muted">{fmt(b.executed_at)}</td><td><StatusTag s={label(b.execution_status)} /></td>
                  <td>{pct(b.quality_report?.first_choice_rate)}</td><td>{pct(b.quality_report?.avg_compatibility)}</td>
                  <td>{b.quality_report?.incompatible_rooms ?? "—"}</td>
                  <td><button className="btn btn-ghost btn-sm" onClick={() => setOpen(b)}>{b.error_log ? "錯誤" : "詳細"}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="m-list">
          {list.map((b) => (
            <div key={b.batch_id} className="m-item" onClick={() => setOpen(b)}>
              <div className="row between"><b>#{b.batch_id}・{b.version_code}</b><StatusTag s={label(b.execution_status)} /></div>
              <div className="small muted" style={{ marginTop: 6 }}>{fmt(b.executed_at)}{b.dataset_name && `・${b.dataset_name}`}</div>
              {b.quality_report && <div className="small" style={{ marginTop: 6 }}>第一志願 {pct(b.quality_report.first_choice_rate)}・相容度 {pct(b.quality_report.avg_compatibility)}</div>}
            </div>
          ))}
        </div>
        {q.data && list.length === 0 && <div className="empty">沒有符合條件的批次</div>}
      </div>

      {open && (
        <Drawer title={<>批次 #{open.batch_id} <StatusTag s={label(open.execution_status)} /></>} onClose={() => setOpen(null)}>
          <dl className="kv" style={{ marginBottom: 18 }}>
            <dt>模式</dt><dd>{mode === "formal" ? "正式媒合" : "測試媒合（sim）"}</dd>
            <dt>學年度</dt><dd>{open.academic_year}</dd>
            <dt>版本</dt><dd>{open.version_code}</dd>
            {mode === "test" && <><dt>資料來源</dt><dd>{open.dataset_name ?? `${open.academic_year} 學年度核准申請`}</dd></>}
            {mode === "formal" && <><dt>執行者</dt><dd>{operatorLabel(open.operator_id)}</dd></>}
            <dt>執行時間</dt><dd>{fmt(open.executed_at)}</dd>
            {open.published_at && <><dt>公布時間</dt><dd>{fmt(open.published_at)}（{operatorLabel(open.published_by)}）</dd></>}
          </dl>
          {open.error_log && <div style={{ marginBottom: 18 }}><Callout kind="err"><b>錯誤紀錄</b><div className="code" style={{ marginTop: 8, whiteSpace: "pre-wrap", background: "#2a0f12", color: "#ffd5d7" }}>{open.error_log}</div></Callout></div>}
          {open.quality_report && <><div className="card-title">品質報告</div><QualityReportView r={open.quality_report} compact /><BaselineCompare r={open.quality_report} /></>}
          <div className="card-title" style={{ marginTop: 18 }}>參數快照 <span className="sub">params_snapshot</span></div>
          <div className="code">{JSON.stringify(open.params_snapshot, null, 2)}</div>
        </Drawer>
      )}
    </>
  );
}
