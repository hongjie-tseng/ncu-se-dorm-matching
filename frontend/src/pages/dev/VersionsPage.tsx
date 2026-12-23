// 8.1 演算法版本與參數維護
// 串接：GET /dev/versions、GET /dev/versions/default-parameters、POST /dev/versions、PUT /dev/versions/{id}
// 已用於正式媒合的版本會被鎖定（is_locked），只能複製成新版本
import { useState } from "react";
import { ApiError, auth, post, put } from "../../api";
import { Callout, ErrorBox, fmt, Icon, Loading, Modal, PageHead, useToast } from "../../components/ui";
import { PARAM_META } from "../../constants";
import { useApi } from "../../hooks";
import type { Params, Version } from "../../types";

export default function VersionsPage() {
  const vq = useApi<Version[]>("/dev/versions");
  const dq = useApi<Params>("/dev/versions/default-parameters");
  if (!vq.data || !dq.data) return <Loading error={vq.error ?? dq.error} onRetry={() => { vq.reload(); dq.reload(); }} />;
  return <VersionsView versions={vq.data} DEFAULT_PARAMS={dq.data} reload={vq.reload} />;
}

function VersionsView({ versions, DEFAULT_PARAMS, reload }: { versions: Version[]; DEFAULT_PARAMS: Params; reload: () => void }) {
  const year = auth.user()?.academic_year ?? 115;
  const [selId, setSelId] = useState(versions[0]?.version_id);
  const sel = versions.find((v) => v.version_id === selId) ?? versions[0];
  const [draft, setDraft] = useState<Params>(sel?.parameters ?? DEFAULT_PARAMS);
  const [showJson, setShowJson] = useState(false);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState<{ code: string; year: number | null }>({ code: "", year: null });   // year 為 null 時採預設年度
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const toast = useToast();
  // 當學年度已完成正式媒合時不可再套用新版本（文件 B 8.1），預設改為下一學年度
  const published = useApi<{ published: boolean }>(`/stats/satisfaction?year=${year}`).data?.published ?? false;
  const targetYear = form.year ?? (published ? year + 1 : year);
  const openCreate = () => { setError(null); setForm({ code: "", year: null }); setCreating(true); };
  const closeCreate = () => { setError(null); setCreating(false); };

  const pick = (id: number) => { setSelId(id); setDraft(versions.find((v) => v.version_id === id)!.parameters); setError(null); };
  const dirty = !!sel && JSON.stringify(draft) !== JSON.stringify(sel.parameters);
  const weightWarn = Math.abs((draft.primary_weight ?? 0) + (draft.secondary_weight ?? 0) - 1) > 1e-9;

  const act = async (fn: () => Promise<unknown>, msg: string, after?: (r: unknown) => void) => {
    setBusy(true); setError(null);
    try { const r = await fn(); toast(msg); after?.(r); reload(); }
    catch (e) { setError(e as ApiError); }
    finally { setBusy(false); }
  };
  const save = () => act(() => put(`/dev/versions/${sel.version_id}`, draft), "參數已儲存");
  const create = () => act(() => post<Version>("/dev/versions", { version_code: form.code.trim(), target_academic_year: targetYear, parameters: draft }),
    `已建立版本 ${form.code.trim()}`, (r) => { setSelId((r as Version).version_id); setCreating(false); });
  if (!sel) {
    return (
      <>
        <PageHead title="演算法版本" right={<button className="btn btn-primary" onClick={openCreate}><Icon name="plus" size={18} />建立新版本</button>} />
        <div className="card empty">尚未建立任何演算法版本</div>
      </>
    );
  }

  return (
    <>
      <PageHead title="演算法版本" desc="每個版本是一組媒合參數；正式媒合時整份參數會存入批次，確保結果可重現"
        right={<button className="btn btn-primary" onClick={openCreate}><Icon name="plus" size={18} />建立新版本</button>} />
      {error && !creating && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}

      <div className="grid side-l">
        <div className="stack">
          {versions.map((v) => (
            <button key={v.version_id} className={`role-opt ${selId === v.version_id ? "on" : ""}`} onClick={() => pick(v.version_id)}>
              <span className="ri" style={{ background: v.is_locked ? "#eef2f7" : "var(--primary-50)", color: v.is_locked ? "var(--ink-3)" : "var(--primary)" }}>
                <Icon name={v.is_locked ? "shield" : "code"} />
              </span>
              <span style={{ flex: 1, minWidth: 0 }}>
                <b>{v.version_code} <span className="tag gray" style={{ height: 20, fontSize: 11 }}>{v.target_academic_year}</span></b>
                <small>{v.created_by}・{fmt(v.created_at)}</small>
              </span>
              {v.is_locked && <span className="tag gray">已鎖定</span>}
            </button>
          ))}
        </div>

        <div className="card">
          <div className="row between" style={{ marginBottom: 6 }}>
            <div className="card-title" style={{ margin: 0 }}>{sel.version_code} 參數 <span className="sub">建立者 {sel.created_by}</span></div>
            <div className="row">
              <button className="btn btn-ghost btn-sm" onClick={() => setShowJson(!showJson)}><Icon name="code" size={16} />{showJson ? "表單" : "JSON"}</button>
              {!sel.is_locked && <>
                <button className="btn btn-ghost btn-sm" onClick={() => setDraft({ ...DEFAULT_PARAMS })}>還原預設</button>
                <button className="btn btn-primary btn-sm" disabled={!dirty || weightWarn || busy} onClick={save}>儲存</button>
              </>}
            </div>
          </div>
          {sel.is_locked && <div style={{ margin: "12px 0" }}><Callout kind="info">此版本已用於正式媒合，參數已鎖定。可於下方按鈕建立副本修改。</Callout></div>}
          {weightWarn && <div style={{ margin: "12px 0" }}><Callout kind="err">主要項目權重 + 次要項目權重應為 1（目前 {(draft.primary_weight + draft.secondary_weight).toFixed(2)}）</Callout></div>}

          {showJson ? <div className="code" style={{ marginTop: 12 }}>{JSON.stringify(draft, null, 2)}</div> : PARAM_META.map((g) => (
            <div key={g.group} style={{ marginTop: 16 }}>
              <div className="small" style={{ fontWeight: 700, color: "var(--primary)", marginBottom: 4 }}>{g.group}</div>
              {g.items.map((it) => {
                const changed = draft[it.key] !== DEFAULT_PARAMS[it.key];
                return (
                  <div key={it.key} className={`param-row ${changed ? "changed" : ""}`}>
                    <div>
                      <b style={{ fontSize: 14 }}>{it.label}</b> <code className="small muted">{it.key}</code>
                      {it.desc && <div className="small muted">{it.desc}</div>}
                      {changed && <div className="small" style={{ color: "var(--accent)" }}>預設 {DEFAULT_PARAMS[it.key]}</div>}
                    </div>
                    <input className="input" type="number" step={it.step} value={draft[it.key]} disabled={sel.is_locked}
                      onChange={(e) => setDraft({ ...draft, [it.key]: +e.target.value })} />
                  </div>
                );
              })}
            </div>
          ))}
          {sel.is_locked && !showJson && (
            <div className="row" style={{ marginTop: 16 }}>
              <button className="btn btn-ghost" onClick={openCreate}><Icon name="plus" size={18} />以此版本為基礎建立新版本</button>
            </div>
          )}
        </div>
      </div>

      {creating && (
        <Modal title="建立新版本" onClose={closeCreate}
          actions={<><button className="btn btn-ghost" onClick={closeCreate}>取消</button><button className="btn btn-primary" disabled={!form.code.trim() || busy} onClick={create}>建立</button></>}>
          新版本會複製 <b>{sel.version_code}</b> 目前畫面上的參數，建立後可再修改。新版本只適用於指定的學年度；正式媒合時，宿舍管理員可從適用該學年度的版本中選擇（預設為最新版本）。
          <div className="stack" style={{ marginTop: 14 }}>
            <div className="field"><label>版本代碼（20 字內）</label><input className="input" maxLength={20} placeholder="例如 v115.3" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} /></div>
            <div className="field"><label>目標學年度</label><input className="input" type="number" value={targetYear} onChange={(e) => setForm({ ...form, year: +e.target.value })} />
              {published && <span className="small muted">{year} 學年度已完成正式媒合，新版本請指定 {year + 1} 學年度以後。</span>}</div>
            <ErrorBox e={error} />
          </div>
        </Modal>
      )}
    </>
  );
}
