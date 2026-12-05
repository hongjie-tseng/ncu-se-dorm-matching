// 7.5 作業期程設定
// 串接：GET /admin/schedule、PUT /admin/schedule（body 欄位同 ScheduleIn）
// 前端先做順序檢查提示，最終以後端驗證為準（例如床位確認期限須晚於公布時間）
// 依左下角選定的學年度查詢／儲存（?year=）；過去年度唯讀，未來年度可先設定
import { useState } from "react";
import { ApiError, put, qs } from "../../api";
import { Callout, ErrorBox, fmt, Icon, Loading, PageHead, useToast } from "../../components/ui";
import { useApi } from "../../hooks";
import type { Schedule } from "../../types";
import { useYear, yearNote } from "../../year";

type Key = "team_initiate_deadline" | "team_reply_deadline" | "application_open_at" | "application_deadline" | "allocation_confirm_deadline";
const FIELDS: { key: Key; label: string; desc: string; color: string; bg: string }[] = [
  { key: "application_open_at", label: "住宿申請開放", desc: "學生可開始組隊與填寫住宿申請", color: "var(--teal)", bg: "var(--teal-50)" },
  { key: "team_initiate_deadline", label: "發起組隊截止", desc: "隊長發起組隊的最後時間", color: "var(--primary)", bg: "var(--primary-50)" },
  { key: "team_reply_deadline", label: "回覆組隊截止", desc: "逾期未全員同意的隊伍自動取消", color: "var(--primary)", bg: "var(--primary-50)" },
  { key: "application_deadline", label: "住宿申請截止", desc: "截止後才能執行正式媒合", color: "var(--accent)", bg: "var(--accent-50)" },
  { key: "allocation_confirm_deadline", label: "床位確認截止", desc: "逾期未確認視為放棄；須晚於結果公布時間", color: "var(--green)", bg: "var(--green-50)" },
];
// 後端存 UTC；datetime-local 輸入框用本地時間
const pad = (n: number) => String(n).padStart(2, "0");
const toLocal = (iso: string) => {
  const d = new Date(iso);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};
const empty = Object.fromEntries(FIELDS.map((f) => [f.key, ""])) as Record<Key, string>;

export default function SchedulePage() {
  const Y = useYear();
  const { data, error, loading, reload } = useApi<Schedule | null>(`/admin/schedule${qs({ year: Y.year })}`);
  if (loading && data === null && !error) return <Loading />;
  if (error) return <Loading error={error} onRetry={reload} />;
  const init = data ? Object.fromEntries(FIELDS.map((f) => [f.key, toLocal(data[f.key])])) as Record<Key, string> : empty;
  return <ScheduleForm key={`${Y.year}|${JSON.stringify(init)}`} init={init} isNew={!data} year={Y.year}
    readOnly={Y.isPast} note={yearNote(Y)} onSaved={() => { reload(); Y.reloadYears(); }} />;
}

function ScheduleForm({ init, isNew, year, readOnly, note, onSaved }: {
  init: Record<Key, string>; isNew: boolean; year: number; readOnly: boolean; note: string | null; onSaved: () => void;
}) {
  const [v, setV] = useState<Record<Key, string>>(init);
  const saved = init;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const toast = useToast();
  const dirty = JSON.stringify(v) !== JSON.stringify(saved);
  const complete = FIELDS.every((f) => v[f.key]);
  const save = async () => {
    setBusy(true); setError(null);
    try {
      await put(`/admin/schedule${qs({ year })}`, Object.fromEntries(FIELDS.map((f) => [f.key, new Date(v[f.key]).toISOString()])));
      toast("期程已儲存"); onSaved();
    } catch (e) { setError(e as ApiError); } finally { setBusy(false); }
  };

  const errors: string[] = [];
  const t = (k: Key) => +new Date(v[k]);
  if (t("team_initiate_deadline") < t("application_open_at")) errors.push("「發起組隊截止」不可早於「住宿申請開放」");
  if (t("team_initiate_deadline") > t("team_reply_deadline")) errors.push("「發起組隊截止」須早於「回覆組隊截止」");
  if (t("team_reply_deadline") > t("application_deadline")) errors.push("「回覆組隊截止」須早於「住宿申請截止」，隊長才來得及送出申請");
  if (t("application_open_at") >= t("application_deadline")) errors.push("「住宿申請開放」須早於「住宿申請截止」");
  if (t("allocation_confirm_deadline") <= t("application_deadline")) errors.push("「床位確認截止」須晚於「住宿申請截止」與結果公布時間");

  const now = Date.now();
  const cur = isNew ? 0 : FIELDS.findIndex((f) => +new Date(saved[f.key]) > now);

  return (
    <>
      <PageHead title="作業期程" desc={`設定 ${year} 學年度各階段時間；儲存後立即生效，並寫入操作紀錄`}
        right={readOnly ? undefined : <>
          <button className="btn btn-ghost" disabled={!dirty || busy} onClick={() => setV(saved)}>還原</button>
          <button className="btn btn-primary" disabled={!dirty || !complete || errors.length > 0 || busy} onClick={save}><Icon name="check" size={18} />{busy ? "儲存中…" : "儲存期程"}</button>
        </>} />
      {note && <div className="year-banner"><Callout kind="warn">{note}</Callout></div>}
      {isNew && !readOnly && <div style={{ marginBottom: 16 }}><Callout kind="warn">{year} 學年度尚未設定作業期程，請填寫全部欄位後儲存。</Callout></div>}
      {isNew && readOnly && <div style={{ marginBottom: 16 }}><Callout kind="warn">{year} 學年度沒有作業期程紀錄。</Callout></div>}
      {error && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}

      <div className="grid side">
        <div className="card">
          <div className="card-title">各階段時間</div>
          {FIELDS.map((f, i) => (
            <div key={f.key} className="sched-row">
              <span className="sn" style={{ background: f.bg, color: f.color }}>{i + 1}</span>
              <div><b style={{ fontSize: 15 }}>{f.label}</b><div className="small muted">{f.desc}</div></div>
              <input className="input" type="datetime-local" value={v[f.key]} disabled={readOnly} onChange={(e) => setV({ ...v, [f.key]: e.target.value })} />
            </div>
          ))}
          {errors.length > 0 && !readOnly && <div style={{ marginTop: 14 }}><Callout kind="err">{errors.map((e) => <div key={e}>{e}</div>)}</Callout></div>}
        </div>

        <div className="card">
          <div className="card-title">目前進度</div>
          <div className="timeline">
            {FIELDS.map((f, i) => (
              <div key={f.key} className={`tl-item ${i < cur || cur === -1 ? "done" : i === cur ? "cur" : ""}`}>
                <span className="tl-dot">{i < cur || cur === -1 ? <Icon name="check" size={15} stroke={2.6} /> : i === cur ? <Icon name="clock" size={15} /> : null}</span>
                <div className="tl-body"><h4>{f.label}</h4><p>{saved[f.key] ? fmt(saved[f.key]) : "未設定"}</p></div>
              </div>
            ))}
          </div>
          <div style={{ marginTop: 18 }}><Callout kind="warn">公布媒合結果時，系統會再次檢查「床位確認截止」是否晚於公布時間。</Callout></div>
        </div>
      </div>
    </>
  );
}
