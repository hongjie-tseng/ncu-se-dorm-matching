// 7.3 分配狀態查詢（已公布批次的床位確認情形）
// 串接：GET /admin/allocations?dormitory_id=&status= → { rows, counts }
import { useState } from "react";
import { qs } from "../../api";
import { Kpi } from "../../components/report";
import { Callout, fmt, Icon, Loading, PageHead, StatusTag, useToast } from "../../components/ui";
import { useApi } from "../../hooks";
import type { Allocation, Dorm, Schedule } from "../../types";
import { useYear, yearNote } from "../../year";

export default function AllocationsPage() {
  const Y = useYear();
  const allocQ = useApi<{ rows: Allocation[]; counts: Record<string, number> }>(`/admin/allocations${qs({ year: Y.year })}`);
  const dormsQ = useApi<Dorm[]>("/admin/dormitories");
  const { data: schedule } = useApi<Schedule | null>(`/admin/schedule${qs({ year: Y.year })}`);
  const note = yearNote(Y);
  const [dorm, setDorm] = useState(0);
  const [status, setStatus] = useState("全部");
  const [q, setQ] = useState("");
  const toast = useToast();
  if (!allocQ.data) return <Loading error={allocQ.error} onRetry={allocQ.reload} />;
  const all = allocQ.data.rows;
  const DORMS = dormsQ.data ?? [];
  const C = { 待確認: 0, 已確認: 0, 已放棄: 0, ...allocQ.data.counts };
  const total = all.length;
  const rows = all.filter((a) => (!dorm || a.dormitory_id === dorm) && (status === "全部" || a.allocation_status === status)
    && (!q || a.name.includes(q) || a.student_id.includes(q) || a.room_number.includes(q)));
  const pct = (n: number) => `${total ? ((n / total) * 100).toFixed(1) : "0.0"}%`;
  const exportCsv = () => {
    const head = "學號,姓名,性別,宿舍,房號,床號,狀態";
    const body = rows.map((a) => [a.student_id, a.name, a.gender, a.dormitory_name, a.room_number, a.bed_number, a.allocation_status].join(","));
    const blob = new Blob(["\ufeff" + [head, ...body].join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url; link.download = `分配狀態_${Y.year}學年度_${new Date().toISOString().slice(0, 10)}.csv`; link.click();
    URL.revokeObjectURL(url);
    toast(`已匯出 ${rows.length} 筆`);
  };
  if (total === 0) {
    return (
      <>
        <PageHead title="分配狀態" />
        {note && <div className="year-banner"><Callout kind="warn">{note}</Callout></div>}
        <div className="card empty"><div className="em-icon"><Icon name="bed" size={28} /></div>{Y.year} 學年度尚未公布正式媒合結果。</div>
      </>
    );
  }

  return (
    <>
      <PageHead title="分配狀態" desc={`${Y.year} 學年度已公布批次・床位確認截止 ${fmt(schedule?.allocation_confirm_deadline)}`}
        right={<>
          <button className="btn btn-ghost" onClick={allocQ.reload}><Icon name="refresh" size={18} />重新整理</button>
          <button className="btn btn-ghost" onClick={exportCsv}><Icon name="list" size={18} />匯出 CSV</button>
        </>} />
      {note && <div className="year-banner"><Callout kind="warn">{note}</Callout></div>}

      <div className="grid c4" style={{ marginBottom: 18 }}>
        <Kpi label="已分配人數" value={total.toLocaleString()} sub="人" />
        <Kpi label="已確認" value={C.已確認.toLocaleString()} sub={pct(C.已確認)} />
        <Kpi label="待確認" value={C.待確認.toLocaleString()} sub={pct(C.待確認)} />
        <Kpi label="已放棄" value={C.已放棄} sub={pct(C.已放棄)} />
      </div>

      <div className="card">
        <div className="row between small" style={{ marginBottom: 8 }}>
          <b>確認進度</b><span className="muted">已確認＋已放棄 {pct(C.已確認 + C.已放棄)}</span>
        </div>
        <div className="stack-bar" style={{ height: 14 }}>
          <span style={{ width: pct(C.已確認), background: "var(--primary)" }} title={`已確認 ${C.已確認}`} />
          <span style={{ width: pct(C.已放棄), background: "var(--accent)" }} title={`已放棄 ${C.已放棄}`} />
          <span style={{ flex: 1, background: "#e8eef6" }} title={`待確認 ${C.待確認}`} />
        </div>
        <div className="legend" style={{ marginTop: 10 }}>
          <span><i style={{ background: "var(--primary)" }} />已確認</span><span><i style={{ background: "var(--accent)" }} />已放棄</span><span><i style={{ background: "#e8eef6" }} />待確認</span>
        </div>
      </div>

      <div className="card">
        <div className="row" style={{ marginBottom: 16 }}>
          <div style={{ position: "relative", flex: "1 1 220px" }}>
            <span style={{ position: "absolute", left: 12, top: 11, color: "var(--ink-3)" }}><Icon name="search" size={20} /></span>
            <input className="input" style={{ paddingLeft: 40 }} placeholder="搜尋姓名、學號或房號" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <select className="select" style={{ width: "auto" }} value={dorm} onChange={(e) => setDorm(+e.target.value)} aria-label="宿舍">
            <option value={0}>宿舍：全部</option>
            {DORMS.map((d) => <option key={d.dormitory_id} value={d.dormitory_id}>{d.gender_policy}・{d.dormitory_name}</option>)}
          </select>
          <select className="select" style={{ width: "auto" }} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="狀態">
            {["全部", "待確認", "已確認", "已放棄"].map((s) => <option key={s} value={s}>狀態：{s}</option>)}
          </select>
        </div>
        <div className="table-wrap to-cards">
          <table className="table">
            <thead><tr><th>學生</th><th>性別</th><th>宿舍</th><th>房號</th><th>床號</th><th>狀態</th></tr></thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.student_id}>
                  <td><div className="row" style={{ gap: 10, flexWrap: "nowrap" }}><span className="avatar">{a.name[0]}</span><div><b>{a.name}</b><div className="small muted">{a.student_id}</div></div></div></td>
                  <td>{a.gender}</td><td>{a.dormitory_name}</td><td><b>{a.room_number}</b></td><td>{a.bed_number} 號床</td><td><StatusTag s={a.allocation_status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="m-list">
          {rows.map((a) => (
            <div key={a.student_id} className="m-item">
              <div className="row between" style={{ flexWrap: "nowrap" }}><b>{a.name}<span className="small muted">・{a.student_id}</span></b><StatusTag s={a.allocation_status} /></div>
              <div className="small muted" style={{ marginTop: 6 }}>{a.dormitory_name} {a.room_number}・{a.bed_number} 號床</div>
            </div>
          ))}
        </div>
        {rows.length === 0 && <div className="empty">沒有符合條件的資料</div>}
        <div className="small muted" style={{ marginTop: 14 }}>顯示 {rows.length} / {total} 筆</div>
      </div>
    </>
  );
}
