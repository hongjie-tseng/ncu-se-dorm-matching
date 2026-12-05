// 7.1 申請查詢與審核
// 串接：GET /admin/applications?year=、POST /admin/applications/{id}/review {approve, reason}
// 審核只在當學年度、住宿申請截止前進行；截止時仍待審核的申請由系統自動核准（後端排程）
import { useMemo, useState } from "react";
import { ApiError, post, qs } from "../../api";
import { Callout, Drawer, ErrorBox, fmt, Icon, Loading, PageHead, StatusTag, useToast } from "../../components/ui";
import { LIFESTYLE_LABELS } from "../../constants";
import { useApi } from "../../hooks";
import type { Application, Options, Schedule } from "../../types";
import { useYear, yearNote } from "../../year";

type App = Application;

export default function ApplicationsPage() {
  const Y = useYear();
  const { data, error: loadErr, reload, loading } = useApi<Application[]>(`/admin/applications${qs({ year: Y.year })}`);
  const { data: schedule } = useApi<Schedule | null>(`/admin/schedule${qs({ year: Y.year })}`);
  const { data: opts } = useApi<Options>("/meta/options");
  if (!data) return <Loading error={loadErr} onRetry={reload} />;
  const closed = !!schedule && Date.now() > +new Date(schedule.application_deadline);
  const note = yearNote(Y) ?? (closed ? `住宿申請已於 ${fmt(schedule!.application_deadline)} 截止，截止時仍待審核的申請已由系統自動核准，不能再審核。` : null);
  return <ApplicationsView key={Y.year} apps={data} reload={reload} loading={loading} schedule={schedule} opts={opts}
    canReview={Y.isCurrent && !closed} note={note} />;
}

function ApplicationsView({ apps, reload, loading, schedule, opts, canReview, note }: {
  apps: Application[]; reload: () => void; loading: boolean; schedule: Schedule | null; opts: Options | null;
  canReview: boolean; note: string | null;
}) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("全部");
  const [gender, setGender] = useState("全部");
  const [kind, setKind] = useState("全部");
  const [sel, setSel] = useState<number[]>([]);
  const [open, setOpen] = useState<App | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const toast = useToast();
  const interestName = (id: number) => opts?.interests.find((i) => i.interest_id === id)?.interest_name ?? `#${id}`;

  const rows = useMemo(() => apps.filter((a) =>
    (status === "全部" || a.review_status === status) && (gender === "全部" || a.gender === gender) &&
    (kind === "全部" || a.kind === kind) && (!q || a.applicant_name.includes(q) || a.application_student_id.includes(q))), [apps, q, status, gender, kind]);
  const count = (s: string) => apps.filter((a) => a.review_status === s).length;
  const pendingSel = sel.filter((id) => apps.find((a) => a.application_id === id)?.review_status === "待審核");

  const review = async (ids: number[], approve: boolean, why?: string) => {
    setBusy(true); setError(null);
    let ok = 0;
    try {
      for (const id of ids) {          // 後端一次審核一筆（每筆各自寫入操作紀錄與通知）
        await post(`/admin/applications/${id}/review`, { approve, reason: approve ? null : why });
        ok++;
      }
      setSel([]); setOpen(null); setRejecting(false); setReason("");
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
      if (ok) toast(`已${approve ? "核准" : "駁回"} ${ok} 筆申請`, approve ? "ok" : "warn");
      reload();
    }
  };
  const toggle = (id: number) => setSel(sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id]);
  // 表頭全選：一次勾選目前篩選結果中所有「待審核」的申請；再點一次全部取消
  const pendingRows = rows.filter((a) => a.review_status === "待審核").map((a) => a.application_id);
  const allSel = pendingRows.length > 0 && pendingRows.every((id) => sel.includes(id));
  const someSel = pendingRows.some((id) => sel.includes(id));
  const toggleAll = () => setSel(allSel ? sel.filter((id) => !pendingRows.includes(id)) : [...new Set([...sel, ...pendingRows])]);

  return (
    <>
      <PageHead title="申請查詢與審核" desc={schedule ? `${schedule.academic_year} 學年度・申請截止 ${fmt(schedule.application_deadline)}` : "尚未設定作業期程"}
        right={<button className="btn btn-ghost" onClick={reload} disabled={loading}><Icon name="refresh" size={18} />重新整理</button>} />
      {error && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}
      {note && <div className="year-banner"><Callout kind="warn">{note}</Callout></div>}

      <div className="grid c4" style={{ marginBottom: 18 }}>
        <Stat icon="form" label="申請總數" value={apps.length} bg="var(--primary-50)" fg="var(--primary)" />
        <Stat icon="clock" label="待審核" value={count("待審核")} bg="var(--amber-50)" fg="#b45309" onClick={() => setStatus("待審核")} />
        <Stat icon="check" label="已核准" value={count("核准")} bg="var(--green-50)" fg="var(--green)" onClick={() => setStatus("核准")} />
        <Stat icon="x" label="已駁回" value={count("駁回")} bg="var(--red-50)" fg="var(--red)" onClick={() => setStatus("駁回")} />
      </div>

      <div className="card">
        <div className="row" style={{ marginBottom: 16 }}>
          <div style={{ position: "relative", flex: "1 1 220px" }}>
            <span style={{ position: "absolute", left: 12, top: 11, color: "var(--ink-3)" }}><Icon name="search" size={20} /></span>
            <input className="input" style={{ paddingLeft: 40 }} placeholder="搜尋姓名或學號" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Sel value={status} set={setStatus} opts={["全部", "待審核", "核准", "駁回"]} label="狀態" />
          <Sel value={gender} set={setGender} opts={["全部", "男", "女"]} label="性別" />
          <Sel value={kind} set={setKind} opts={["全部", "個人", "組隊"]} label="方式" />
        </div>

        {canReview && pendingSel.length > 0 && (
          <div className="row between" style={{ background: "var(--primary-50)", borderRadius: 12, padding: "10px 14px", marginBottom: 14 }}>
            <b className="small" style={{ color: "var(--primary)" }}>已選取 {pendingSel.length} 筆待審核申請</b>
            <div className="row">
              <button className="btn btn-ghost btn-sm" onClick={() => setSel([])}>取消選取</button>
              <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => review(pendingSel, true)}><Icon name="check" size={16} />{busy ? "處理中…" : "批次核准"}</button>
            </div>
          </div>
        )}

        <div className="table-wrap to-cards">
          <table className="table">
            <thead><tr>
              <th style={{ width: 40 }}>
                {canReview && <input type="checkbox" style={{ accentColor: "var(--primary)", width: 16, height: 16 }} aria-label="全選待審核"
                  title="全選目前列表中的待審核申請" disabled={pendingRows.length === 0} checked={allSel}
                  ref={(el) => { if (el) el.indeterminate = someSel && !allSel; }} onChange={toggleAll} />}
              </th><th>申請編號</th><th>學生</th><th>系所</th><th>性別</th><th>方式</th><th>送出時間</th><th>宿舍志願</th><th>狀態</th><th></th>
            </tr></thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.application_id} className={sel.includes(a.application_id) ? "sel" : ""}>
                  <td>{canReview && <input type="checkbox" style={{ accentColor: "var(--primary)", width: 16, height: 16 }} disabled={a.review_status !== "待審核"}
                    checked={sel.includes(a.application_id)} onChange={() => toggle(a.application_id)} />}</td>
                  <td className="muted">#{a.application_id}</td>
                  <td><div className="row" style={{ gap: 10, flexWrap: "nowrap" }}><span className="avatar">{a.applicant_name[0]}</span><div><b>{a.applicant_name}</b><div className="small muted">{a.application_student_id}</div></div></div></td>
                  <td>{a.department}</td>
                  <td>{a.gender}</td>
                  <td><StatusTag s={a.kind} />{a.kind === "組隊" && <span className="small muted"> {a.team_size} 人</span>}</td>
                  <td className="muted">{fmt(a.submitted_at)}</td>
                  <td className="small">{a.preferences.map((p) => p.dormitory_name).join(" › ")}</td>
                  <td><StatusTag s={a.review_status} /></td>
                  <td><button className="btn btn-ghost btn-sm" onClick={() => setOpen(a)}>{canReview && a.review_status === "待審核" ? "審核" : "檢視"}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* 手機版：卡片清單 */}
        <div className="m-list">
          {rows.map((a) => (
            <div key={a.application_id} className="m-item" onClick={() => setOpen(a)}>
              <div className="row between" style={{ flexWrap: "nowrap" }}>
                <div className="row" style={{ gap: 10, flexWrap: "nowrap" }}><span className="avatar">{a.applicant_name[0]}</span><div><b>{a.applicant_name}</b><div className="small muted">{a.application_student_id}・{a.department}</div></div></div>
                <StatusTag s={a.review_status} />
              </div>
              <div className="row small muted" style={{ marginTop: 10 }}><StatusTag s={a.kind} />{a.gender}・{fmt(a.submitted_at)}</div>
            </div>
          ))}
        </div>
        {rows.length === 0 && <div className="empty">沒有符合條件的申請</div>}
        <div className="small muted" style={{ marginTop: 14 }}>共 {rows.length} 筆</div>
      </div>

      {open && (
        <Drawer title={<>申請 #{open.application_id}</>} onClose={() => { setOpen(null); setRejecting(false); }}
          footer={canReview && open.review_status === "待審核" ? (rejecting ? (
            <>
              <button className="btn btn-ghost" onClick={() => setRejecting(false)}>返回</button>
              <button className="btn btn-danger" disabled={!reason.trim() || busy} onClick={() => review([open.application_id], false, reason.trim())}>確認駁回</button>
            </>
          ) : (
            <>
              <button className="btn btn-danger" onClick={() => setRejecting(true)}><Icon name="x" size={18} />駁回</button>
              <button className="btn btn-primary" disabled={busy} onClick={() => review([open.application_id], true)}><Icon name="check" size={18} />核准</button>
            </>
          )) : undefined}>
          <div className="row" style={{ gap: 14, marginBottom: 20 }}>
            <span className="avatar lg">{open.applicant_name[0]}</span>
            <div><b style={{ fontSize: 17 }}>{open.applicant_name}</b><div className="small muted">{open.application_student_id}・{open.department}</div></div>
            <span style={{ marginLeft: "auto" }}><StatusTag s={open.review_status} /></span>
          </div>
          <dl className="kv">
            <dt>性別</dt><dd>{open.gender}</dd>
            <dt>申請方式</dt><dd>{open.kind}{open.kind === "組隊" && `（${open.team_size} 人，隊長代表送出）`}</dd>
            <dt>送出時間</dt><dd>{fmt(open.submitted_at)}</dd>
            <dt>媒合偏好</dt><dd>{open.matching_priority}</dd>
            <dt>宿舍志願</dt><dd>{open.preferences.map((p) => `${p.preference_rank}. ${p.dormitory_name}`).join("　")}</dd>
            <dt>興趣</dt><dd>{open.interests.map((i) => interestName(i.interest_id)).join("、")}</dd>
            {open.lifestyle && Object.entries(LIFESTYLE_LABELS).map(([k, label]) => (
              <span key={k} style={{ display: "contents" }}><dt>{label.replace(/（.*）/, "")}</dt><dd>{open.lifestyle?.[k]}</dd></span>
            ))}
            {open.reviewed_at && <><dt>審核時間</dt><dd>{fmt(open.reviewed_at)}（{open.reviewed_by_admin === "SYSTEM" ? "截止時系統自動核准" : open.reviewed_by_admin}）</dd></>}
            {open.rejection_reason && <><dt>駁回原因</dt><dd style={{ color: "var(--red)" }}>{open.rejection_reason}</dd></>}
          </dl>
          {rejecting && (
            <div className="field" style={{ marginTop: 22 }}>
              <label>駁回原因（必填，100 字內，會通知學生）</label>
              <div className="chips" style={{ marginBottom: 6 }}>
                {["重複申請", "資料填寫不完整", "不符申請資格"].map((r) => <button key={r} className={`chip ${reason === r ? "on" : ""}`} onClick={() => setReason(r)}>{r}</button>)}
              </div>
              <textarea className="textarea" maxLength={100} value={reason} onChange={(e) => setReason(e.target.value)} />
            </div>
          )}
        </Drawer>
      )}
    </>
  );
}

function Stat({ icon, label, value, bg, fg, onClick }: { icon: string; label: string; value: number; bg: string; fg: string; onClick?: () => void }) {
  return (
    <div className="card stat" style={{ marginTop: 0, cursor: onClick ? "pointer" : undefined }} onClick={onClick}>
      <span className="stat-icon" style={{ background: bg, color: fg }}><Icon name={icon} /></span>
      <div><div className="stat-value">{value}</div><div className="stat-label">{label}</div></div>
    </div>
  );
}

function Sel({ value, set, opts, label }: { value: string; set: (v: string) => void; opts: string[]; label: string }) {
  return (
    <select className="select" style={{ width: "auto", flex: "0 0 auto" }} value={value} onChange={(e) => set(e.target.value)} aria-label={label}>
      {opts.map((o) => <option key={o} value={o}>{label}：{o}</option>)}
    </select>
  );
}
