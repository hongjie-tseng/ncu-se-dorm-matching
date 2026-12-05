// 7.2 正式媒合：前置檢查 → 選擇版本並啟動（回傳 batch_id）→ 輪詢批次狀態 → 檢視品質報告 → 公布／作廢
// 串接：GET /admin/matching/preflight、GET /admin/matching?year=（歷次批次）、POST /admin/matching {version_id}、
//       GET /admin/matching/{batch_id}（輪詢）、POST .../publish、POST .../void、GET /admin/bed-usage?year=
// 非當學年度（左下角切換）只顯示該年度的批次與品質報告，不能執行
import { useEffect, useState } from "react";
import { api, ApiError, post, qs } from "../../api";
import { HBars, QualityReportView, VoidModal } from "../../components/report";
import { Callout, ErrorBox, fmt, Icon, Loading, Modal, PageHead, StatusTag, useToast } from "../../components/ui";
import { operatorLabel, PARAM_META } from "../../constants";
import { usePolling } from "../../hooks";
import type { Batch, BedUsage, Preflight, Schedule } from "../../types";
import { useYear, yearNote } from "../../year";

const FLOW = ["待執行", "執行中", "待公布", "已公布"];
const RUNNING = ["待執行", "執行中"];

// 與後端 MatchingJobService.preflight_problems 的檢查項目一致
const CHECKS = [
  "住宿申請期限已截止",
  "所有申請皆已審核（沒有待審核）",
  "男、女生宿舍各至少 3 棟啟用",
  "房床資料完整",
  "本學年度尚無已公布的正式批次",
  "本學年度沒有執行中或待公布的批次",
];

type Data = { pre: Preflight | null; batches: Batch[]; beds: BedUsage[]; schedule: Schedule | null };

export default function MatchingPage() {
  const Y = useYear();
  return <MatchingView key={Y.year} year={Y.year} readOnly={!Y.isCurrent} note={yearNote(Y)} />;
}

function MatchingView({ year, readOnly, note }: { year: number; readOnly: boolean; note: string | null }) {
  const [d, setD] = useState<Data | null>(null);
  const [versionId, setVersionId] = useState<number | null>(null);
  const [loadErr, setLoadErr] = useState<ApiError | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [modal, setModal] = useState<"publish" | "void" | null>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  const load = () =>
    Promise.all([readOnly ? Promise.resolve(null) : api<Preflight>("/admin/matching/preflight"), api<Batch[]>(`/admin/matching${qs({ year })}`),
      api<BedUsage[]>(`/admin/bed-usage${qs({ year })}`), api<Schedule | null>(`/admin/schedule${qs({ year })}`)])
      .then(([pre, batches, beds, schedule]) => {
        setD({ pre, batches, beds, schedule }); setLoadErr(null);
        setVersionId((v) => (v && pre?.versions.some((x) => x.version_id === v) ? v : pre?.version?.version_id ?? null));
      })
      .catch((e) => setLoadErr(e as ApiError));
  useEffect(() => { load(); }, []);

  // 目前批次：最新一筆；已作廢／失敗的批次視為「可重新執行」
  const latest = d?.batches[0] ?? null;
  const current = latest && !["已作廢", "失敗"].includes(latest.execution_status) ? latest : null;
  const running = !!current && RUNNING.includes(current.execution_status);

  // 背景媒合執行中：每 1.5 秒輪詢批次狀態
  usePolling(async () => {
    if (!current) return;
    try {
      const b = await api<Batch>(`/admin/matching/${current.batch_id}`);
      if (!RUNNING.includes(b.execution_status)) {
        toast(b.execution_status === "待公布" ? "媒合完成，請檢視品質報告" : `批次${b.execution_status}`, b.execution_status === "待公布" ? "ok" : "warn");
        load();
      }
    } catch { /* 下一輪再試 */ }
  }, 1500, running);

  if (!d) return <Loading error={loadErr} onRetry={load} />;

  const act = async (fn: () => Promise<unknown>, msg: string, kind: "ok" | "warn" = "ok") => {
    setBusy(true); setError(null);
    try { await fn(); toast(msg, kind); setModal(null); await load(); }
    catch (e) { setError(e as ApiError); setModal(null); await load(); }
    finally { setBusy(false); }
  };
  const start = () => act(() => post("/admin/matching", { version_id: versionId }), "已建立媒合批次，背景執行中");
  const publish = () => act(() => post(`/admin/matching/${current!.batch_id}/publish`), "結果已公布，學生將收到通知");
  const voidBatch = () => act(() => post(`/admin/matching/${current!.batch_id}/void`), "批次已作廢，可重新執行", "warn");

  const phase = current?.execution_status ?? "idle";
  const idx = FLOW.indexOf(phase);
  const R = current?.quality_report ?? null;
  const totalBeds = d.beds.reduce((s, x) => s + x.total_beds, 0);
  const pre = d.pre;

  return (
    <>
      <PageHead title="正式媒合" desc={`${year} 學年度・依核准申請產生宿舍分配結果`}
        right={<button className="btn btn-ghost" onClick={load}><Icon name="refresh" size={18} />重新整理</button>} />
      {error && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}
      {note && <div className="year-banner"><Callout kind="warn">{note}</Callout></div>}

      {!current ? (readOnly || !pre ? (
        <div className="card empty"><div className="em-icon"><Icon name="sparkle" size={28} /></div>{year} 學年度沒有正式媒合結果。</div>
      ) : (
        <div className="grid side">
          <div className="card">
            <div className="card-title">執行前檢查
              <span className={`tag ${pre.ok ? "green" : "red"}`} style={{ marginLeft: "auto" }}>{pre.ok ? "全部通過" : `${pre.problems.length} 項未通過`}</span>
            </div>
            {pre.ok
              ? CHECKS.map((c) => (
                <div key={c} className="check-item">
                  <span className="ck" style={{ background: "var(--green-50)", color: "var(--green)" }}><Icon name="check" size={15} stroke={2.6} /></span>{c}
                </div>))
              : pre.problems.map((p) => (
                <div key={p} className="check-item">
                  <span className="ck" style={{ background: "var(--red-50)", color: "var(--red)" }}><Icon name="x" size={15} stroke={2.6} /></span>{p}
                </div>))}
            {!pre.ok && <p className="small muted" style={{ marginTop: 10 }}>其餘檢查項目皆已通過。修正上述問題後即可執行。</p>}
            {pre.auto_approve_on_start && pre.pending_reviews > 0 && (
              <div style={{ marginTop: 14 }}><Callout kind="info">住宿申請已截止，仍有 {pre.pending_reviews} 筆待審核申請；啟動正式媒合時系統會先自動核准。</Callout></div>
            )}
            {latest && <div style={{ marginTop: 14 }}><Callout kind="warn">上一個批次 #{latest.batch_id} {latest.execution_status}{latest.error_log ? `：${latest.error_log.split("\n")[0]}` : ""}，可重新執行。</Callout></div>}
          </div>
          <div className="card">
            <div className="card-title">執行設定</div>
            <div className="small" style={{ fontWeight: 600, color: "var(--ink-2)", marginBottom: 8 }}>演算法版本 <span className="muted" style={{ fontWeight: 400 }}>（滑鼠移到版本上可查看權重）</span></div>
            {pre.versions.length === 0 && <div className="small" style={{ color: "var(--red)", marginBottom: 12 }}>尚無適用 {year} 學年度的版本，請開發者先建立。</div>}
            <div className="stack" role="radiogroup" aria-label="演算法版本" style={{ gap: 8, marginBottom: 16 }}>
              {pre.versions.map((v, i) => (
                <div key={v.version_id} role="radio" aria-checked={versionId === v.version_id} tabIndex={0}
                  className={`role-opt ver-opt ${versionId === v.version_id ? "on" : ""}`} style={{ padding: "10px 12px", cursor: "pointer" }}
                  onClick={() => setVersionId(v.version_id)}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setVersionId(v.version_id); } }}>
                  <span className="ri" style={{ width: 34, height: 34, background: "var(--primary-50)", color: "var(--primary)" }}><Icon name={v.is_locked ? "shield" : "code"} size={18} /></span>
                  <span style={{ flex: 1, minWidth: 0 }}>
                    <b style={{ fontSize: 14 }}>{v.version_code}</b>
                    <small>{v.created_by}・{fmt(v.created_at)}{i === 0 ? "・最新" : ""}{v.is_locked ? "・已鎖定" : ""}</small>
                  </span>
                  {versionId === v.version_id && <span className="tag purple">已選擇</span>}
                  <span className="ver-pop" role="tooltip">
                    <b style={{ color: "var(--ink)" }}>{v.version_code} 權重與參數</b>
                    <table><tbody>
                      {PARAM_META.map((g) => [
                        <tr key={g.group} className="grp"><td colSpan={2}>{g.group}</td></tr>,
                        ...g.items.map((it) => <tr key={it.key}><td>{it.label}</td><td>{v.parameters[it.key] ?? "—"}</td></tr>),
                      ])}
                    </tbody></table>
                  </span>
                </div>
              ))}
            </div>
            <dl className="kv" style={{ gridTemplateColumns: "auto 1fr" }}>
              <dt>核准申請</dt><dd>{pre.approved_applications} 件</dd>
              <dt>待審核</dt><dd>{pre.pending_reviews} 件</dd>
              <dt>可用床位</dt><dd>{totalBeds.toLocaleString()} 床</dd>
            </dl>
            <div className="small muted" style={{ margin: "14px 0 18px", lineHeight: 1.7 }}>
              可從「適用本學年度」的演算法版本中選擇（預設為最新版本），執行後該版本即鎖定。管理員只能選擇版本，不能修改參數。執行期間無法重複啟動；完成後需檢視品質報告再決定公布。
            </div>
            <button className="btn btn-accent btn-lg btn-block" disabled={!pre.ok || busy || !versionId} onClick={start}><Icon name="play" size={18} />{busy ? "建立批次中…" : "開始正式媒合"}</button>
          </div>
        </div>
      )) : (
        <div className="card">
          <div className="row between" style={{ marginBottom: 22 }}>
            <div>
              <div className="card-title" style={{ margin: 0 }}>批次 #{current.batch_id} <StatusTag s={phase} /></div>
              <div className="small muted" style={{ marginTop: 4 }}>版本 {current.version_code}・由 {operatorLabel(current.operator_id)} 於 {fmt(current.executed_at)} 啟動</div>
            </div>
            {phase === "待公布" && !readOnly && (
              <div className="row">
                <button className="btn btn-danger" disabled={busy} onClick={() => setModal("void")}>作廢重跑</button>
                <button className="btn btn-primary" disabled={busy} onClick={() => setModal("publish")}><Icon name="send" size={18} />公布結果</button>
              </div>
            )}
          </div>
          <PhaseBar idx={idx} all={phase === "已公布"} running={phase === "執行中"} />
          {running && (
            <div style={{ marginTop: 26 }}>
              <div className="row small muted" style={{ marginBottom: 8, gap: 8 }}>
                <span className="spin" style={{ display: "grid" }}><Icon name="refresh" size={16} /></span>背景媒合執行中，完成後會自動顯示品質報告…
              </div>
              <div className="progress"><span style={{ width: "100%", opacity: .45 }} /></div>
              <p className="small muted" style={{ marginTop: 10 }}>可以離開此頁，媒合會在背景繼續執行。</p>
            </div>
          )}
          {phase === "已公布" && R && (
            <div style={{ marginTop: 22 }}><Callout kind="ok">結果已於 {fmt(current.published_at)} 公布，已通知 {R.total_students.toLocaleString()} 位學生於 {fmt(d.schedule?.allocation_confirm_deadline)} 前確認床位。</Callout></div>
          )}
        </div>
      )}

      {R && (phase === "待公布" || phase === "已公布") && (
        <>
          <h3 style={{ margin: "26px 0 14px", fontSize: 18 }}>品質報告</h3>
          <div className="grid side">
            <div><QualityReportView r={R} /></div>
            <div className="card">
              <div className="card-title">各宿舍床位使用 <span className="sub">已分配 / 可用</span></div>
              {phase === "待公布" && <p className="small muted">公布後才會計入各宿舍的已分配床位。</p>}
              {(["男", "女"] as const).map((g) => (
                <div key={g} style={{ marginBottom: 10 }}>
                  <div className="small muted" style={{ margin: "4px 0" }}>{g}生宿舍</div>
                  <HBars rows={d.beds.filter((x) => x.gender_policy === g).map((x) => ({
                    label: x.dormitory_name, value: x.allocated_beds, max: x.total_beds, tip: `${x.dormitory_name}：${x.allocated_beds} / ${x.total_beds} 床` }))} />
                </div>
              ))}
              <table className="table" style={{ marginTop: 8, fontSize: 13 }}>
                <thead><tr><th>宿舍</th><th>已分配</th><th>可用</th></tr></thead>
                <tbody>{d.beds.map((x) => <tr key={x.dormitory_id}><td>{x.dormitory_name}</td><td>{x.allocated_beds}</td><td>{x.total_beds}</td></tr>)}</tbody>
              </table>
            </div>
          </div>
        </>
      )}

      <div className="card" style={{ marginTop: 18 }}>
        <div className="card-title">歷次批次 <span className="sub">{year} 學年度</span></div>
        {d.batches.length === 0 ? <div className="small muted">尚未執行過正式媒合</div> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>批次</th><th>版本</th><th>執行時間</th><th>執行者</th><th>狀態</th><th>錯誤紀錄</th></tr></thead>
              <tbody>
                {d.batches.map((b) => (
                  <tr key={b.batch_id}>
                    <td><b>#{b.batch_id}</b></td><td>{b.version_code}</td><td className="muted">{fmt(b.executed_at)}</td>
                    <td>{operatorLabel(b.operator_id)}</td><td><StatusTag s={b.execution_status} /></td>
                    <td className="muted" style={{ whiteSpace: "normal", minWidth: 160 }}>{b.error_log ? b.error_log.split("\n")[0] : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {modal === "publish" && (
        <Modal title="公布媒合結果？" onClose={() => setModal(null)}
          actions={<><button className="btn btn-ghost" onClick={() => setModal(null)}>取消</button><button className="btn btn-primary" disabled={busy} onClick={publish}>確認公布</button></>}>
          公布後所有學生會收到分配結果通知，<b>本學年度無法再執行正式媒合</b>。
        </Modal>
      )}
      {modal === "void" && current && <VoidModal batchId={current.batch_id} busy={busy} onClose={() => setModal(null)} onConfirm={voidBatch} />}
    </>
  );
}

export function PhaseBar({ idx, all, running, labels = FLOW }: { idx: number; all?: boolean; running?: boolean; labels?: string[] }) {
  return (
    <div className="phase">
      {labels.map((f, i) => {
        const isDone = i < idx || all, cur = i === idx && !all;
        return (
          <div key={f} className={`ph ${isDone ? "done" : cur ? "cur" : ""}`}>
            <div className="pd">{isDone ? <Icon name="check" size={16} stroke={2.6} /> : cur ? <span className={running ? "spin" : ""} style={{ display: "grid" }}><Icon name={running ? "refresh" : "clock"} size={16} /></span> : i + 1}</div>
            {f}
          </div>
        );
      })}
    </div>
  );
}
