// 8.2 測試媒合 + 8.5 學生資料模擬（結果寫入 sim schema，與正式資料隔離，學生看不到）
// 串接：POST /dev/test-runs {academic_year, version_id, dataset_id}、GET /dev/batches?mode=test（輪詢）、
//       POST /dev/test-runs/{id}/void、POST /dev/datasets {name, source, reference_year, spec}、GET /dev/datasets、GET /dev/versions
import { ChangeEvent, useEffect, useState } from "react";
import { api, ApiError, auth, post } from "../../api";
import { BaselineCompare, QualityReportView, VoidModal } from "../../components/report";
import { Callout, Drawer, ErrorBox, fmt, Icon, Loading, PageHead, StatusTag, useToast } from "../../components/ui";
import { usePolling } from "../../hooks";
import type { Batch, Dataset, Version } from "../../types";
import { PhaseBar } from "../admin/MatchingPage";

const FORMAL_SOURCE = 0;   // dataset_id 不填 → 使用該學年度核准申請
const RUNNING = ["待執行", "執行中"];
type Data = { versions: Version[]; datasets: Dataset[]; batches: Batch[] };

export default function TestRunsPage() {
  const year = auth.user()?.academic_year ?? 115;
  const [d, setD] = useState<Data | null>(null);
  const [loadErr, setLoadErr] = useState<ApiError | null>(null);
  const [version, setVersion] = useState<number | null>(null);
  const [source, setSource] = useState<number>(FORMAL_SOURCE);
  const [voiding, setVoiding] = useState(false);
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const toast = useToast();

  const load = () =>
    Promise.all([api<Version[]>("/dev/versions"), api<Dataset[]>("/dev/datasets"), api<Batch[]>(`/dev/batches?mode=test&year=${year}`)])
      .then(([versions, datasets, batches]) => {
        setD({ versions, datasets, batches }); setLoadErr(null);
        setVersion((v) => v ?? versions.find((x) => x.target_academic_year === year)?.version_id ?? versions[0]?.version_id ?? null);
      })
      .catch((e) => setLoadErr(e as ApiError));
  useEffect(() => { load(); }, []);

  const latest = d?.batches[0] ?? null;
  const running = !!latest && RUNNING.includes(latest.execution_status);
  const waiting = latest?.execution_status === "待公布";
  usePolling(load, 1500, running);

  if (!d) return <Loading error={loadErr} onRetry={load} />;

  const act = async (fn: () => Promise<unknown>, msg: string, kind: "ok" | "warn" = "ok", after?: (r: unknown) => void) => {
    setBusy(true); setError(null);
    try { const r = await fn(); toast(msg, kind); after?.(r); await load(); }
    catch (e) { setError(e as ApiError); }
    finally { setBusy(false); }
  };
  const start = () => act(() => post("/dev/test-runs", { academic_year: year, version_id: version, dataset_id: source || null }), "已建立測試批次，背景執行中");
  const voidIt = () => act(() => post(`/dev/test-runs/${latest!.batch_id}/void`), "測試批次已作廢", "warn", () => setVoiding(false));
  const srcName = source === FORMAL_SOURCE ? `${year} 學年度核准申請` : d.datasets.find((x) => x.dataset_id === source)?.name;

  return (
    <>
      <PageHead title="測試媒合" desc="用任一版本與資料來源試跑媒合；結果存於隔離的測試區，不影響正式資料、也不會通知學生"
        right={<button className="btn btn-ghost" onClick={load}><Icon name="refresh" size={18} />重新整理</button>} />
      {error && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}

      <div className="grid side">
        <div className="card">
          <div className="card-title">執行測試</div>
          <div className="grid c2" style={{ gap: 14 }}>
            <div className="field"><label>演算法版本</label>
              <select className="select" value={version ?? ""} onChange={(e) => setVersion(+e.target.value)} disabled={running}>
                {d.versions.map((v) => <option key={v.version_id} value={v.version_id}>{v.version_code}（{v.target_academic_year} 學年度）</option>)}
              </select></div>
            <div className="field"><label>資料來源</label>
              <select className="select" value={source} onChange={(e) => setSource(+e.target.value)} disabled={running}>
                <option value={FORMAL_SOURCE}>{year} 學年度核准申請（真實資料）</option>
                {d.datasets.map((x) => <option key={x.dataset_id} value={x.dataset_id}>模擬：{x.name}（{x.student_count.toLocaleString()} 人）</option>)}
              </select></div>
          </div>
          {waiting && <div style={{ marginTop: 14 }}><Callout kind="warn">上一個測試批次 #{latest!.batch_id} 尚未作廢；每個學年度同時只能保留一個測試批次，請先檢視結果並作廢後再執行。</Callout></div>}
          <button className="btn btn-accent btn-block" style={{ marginTop: 18 }} disabled={running || waiting || busy || !version} onClick={start}>
            <Icon name="play" size={18} />{busy ? "建立中…" : "開始測試媒合"}
          </button>

          {latest && (
            <div style={{ marginTop: 24 }}>
              <div className="row between" style={{ marginBottom: 16 }}>
                <b>最近一次：批次 #{latest.batch_id} <span className="small muted">・{latest.version_code}・{latest.dataset_name ?? `${latest.academic_year} 學年度核准申請`}</span></b>
                {!waiting && <StatusTag s={latest.execution_status} />}
              </div>
              <PhaseBar labels={["待執行", "執行中", "完成"]}
                idx={running ? (latest.execution_status === "待執行" ? 0 : 1) : 2} all={!running} running={latest.execution_status === "執行中"} />
              {running && <div className="row small muted" style={{ marginTop: 16, gap: 8 }}><span className="spin" style={{ display: "grid" }}><Icon name="refresh" size={16} /></span>背景執行中…</div>}
              {latest.execution_status === "失敗" && latest.error_log && (
                <div style={{ marginTop: 16 }}><Callout kind="err"><b>執行失敗</b><div className="small" style={{ whiteSpace: "pre-wrap" }}>{latest.error_log.split("\n").slice(0, 3).join("\n")}</div></Callout></div>
              )}
            </div>
          )}
        </div>

        <div className="card">
          <div className="row between" style={{ marginBottom: 12 }}>
            <div className="card-title" style={{ margin: 0 }}>模擬資料集 <span className="sub">8.5</span></div>
            <button className="btn btn-primary btn-sm" onClick={() => setCreating(true)}><Icon name="plus" size={16} />產生</button>
          </div>
          {d.datasets.length === 0 && <div className="small muted">尚未產生模擬資料集。</div>}
          <div className="stack" style={{ gap: 8 }}>
            {d.datasets.map((x) => (
              <button key={x.dataset_id} className={`role-opt ${source === x.dataset_id ? "on" : ""}`} style={{ padding: "10px 12px" }} onClick={() => setSource(x.dataset_id)} disabled={running}>
                <span style={{ flex: 1, minWidth: 0 }}>
                  <b style={{ fontSize: 14 }}>{x.name}</b>
                  <small>{x.source}{x.reference_year ? `（參考 ${x.reference_year}）` : ""}・{x.student_count.toLocaleString()} 人／{x.unit_count.toLocaleString()} 單位・{fmt(x.created_at)}</small>
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {latest?.quality_report && waiting && (
        <>
          <div className="row between" style={{ margin: "26px 0 14px" }}>
            <h3 style={{ fontSize: 18 }}>測試結果 <span className="small muted">（資料來源：{latest.dataset_name ?? srcName}）</span></h3>
            <button className="btn btn-danger btn-sm" disabled={busy} onClick={() => setVoiding(true)}>作廢此測試</button>
          </div>
          <QualityReportView r={latest.quality_report} />
          <BaselineCompare r={latest.quality_report} />
          <div style={{ marginTop: 14 }}><Callout kind="info">測試結果不會公布。比較不同版本的報告可到「執行紀錄」切換到「測試媒合」查看。</Callout></div>
        </>
      )}

      {voiding && latest && <VoidModal batchId={latest.batch_id} busy={busy} onClose={() => setVoiding(false)} onConfirm={voidIt} />}

      {creating && <DatasetForm busy={busy} onClose={() => setCreating(false)} onCreate={(body) =>
        act(() => post<Dataset>("/dev/datasets", body), `已產生資料集「${body.name}」`, "ok", (r) => { setSource((r as Dataset).dataset_id); setCreating(false); })} />}
    </>
  );
}

type DatasetBody = {
  name: string; source: string; reference_year: number | null;
  spec: { fill_ratio: number; team_size_weights: Record<string, number>; min_interests: number; max_interests: number; submit_spread_days: number };
};
function DatasetForm({ busy, onClose, onCreate }: { busy: boolean; onClose: () => void; onCreate: (d: DatasetBody) => void }) {
  const [f, setF] = useState({ name: "", source: "均勻分布", reference_year: (auth.user()?.academic_year ?? 115) - 1, fill_ratio: 0.9, w1: 70, w2: 15, w3: 8, w4: 7, min_i: 1, max_i: 5, spread: 14 });
  const num = (k: keyof typeof f, min = 0) => (e: ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: Math.max(min, +e.target.value) });
  const valid = f.name.trim() && f.min_i <= f.max_i && f.w1 + f.w2 + f.w3 + f.w4 > 0;

  return (
    <Drawer title="產生模擬學生資料" onClose={onClose}
      footer={<><button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-primary" disabled={!valid || busy} onClick={() => onCreate({
          name: f.name.trim(), source: f.source, reference_year: f.source === "歷年分布" ? f.reference_year : null,
          spec: { fill_ratio: f.fill_ratio, team_size_weights: { 1: f.w1, 2: f.w2, 3: f.w3, 4: f.w4 }, min_interests: f.min_i, max_interests: f.max_i, submit_spread_days: f.spread },
        })}>{busy ? "產生中…" : "產生資料集"}</button></>}>
      <div className="stack" style={{ gap: 16 }}>
        <div className="field"><label>名稱（50 字內）</label><input className="input" maxLength={50} placeholder="例如 均勻分布 80%" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
        <div className="field"><label>分布來源</label>
          <div className="chips">{["均勻分布", "歷年分布"].map((s) => <button key={s} className={`chip ${f.source === s ? "on" : ""}`} onClick={() => setF({ ...f, source: s })}>{s}</button>)}</div>
          {f.source === "歷年分布" && <input className="input" type="number" value={f.reference_year} onChange={num("reference_year")} aria-label="參考學年度" />}
        </div>
        <div className="field"><label>申請時間分散（天）</label><input className="input" type="number" value={f.spread} onChange={num("spread", 1)} /></div>
        <div className="field">
          <label>學生人數：可用床位的 {Math.round(f.fill_ratio * 100)}%</label>
          <input type="range" min={0.5} max={0.95} step={0.05} value={f.fill_ratio} onChange={(e) => setF({ ...f, fill_ratio: +e.target.value })} />
          <span className="small muted">依目前可用床位計算，學生數一定少於床位數。</span>
        </div>
        <div className="field"><label>隊伍人數比重（1／2／3／4 人）</label>
          <div className="grid c4" style={{ gap: 8 }}>
            {(["w1", "w2", "w3", "w4"] as const).map((k, i) => <input key={k} className="input" type="number" value={f[k]} onChange={num(k)} aria-label={`${i + 1} 人`} />)}
          </div>
        </div>
        <div className="grid c2" style={{ gap: 12 }}>
          <div className="field"><label>每人最少興趣數</label><input className="input" type="number" min={1} max={11} value={f.min_i} onChange={num("min_i", 1)} /></div>
          <div className="field"><label>每人最多興趣數</label><input className="input" type="number" min={1} max={11} value={f.max_i} onChange={num("max_i", 1)} /></div>
        </div>
        <Callout kind="info">產生的資料一定放得下：學生數少於床位數，各種人數的隊伍也不會超過對應房型的數量。</Callout>
      </div>
    </Drawer>
  );
}
