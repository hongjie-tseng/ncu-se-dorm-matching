// 品質報告與圖表小元件：7.2 正式媒合、8.2 測試媒合、8.3 執行紀錄共用
import { ReactNode } from "react";
import type { QualityReport, RandomBaseline } from "../types";
import { Icon, Modal } from "./ui";

export function Kpi({ label, value, sub, status, icon }: { label: string; value: ReactNode; sub?: string; status?: "warn"; icon?: ReactNode }) {
  return (
    <div className="card" style={{ marginTop: 0 }}>
      <div className="row between"><span className="stat-label" style={{ marginTop: 0 }}>{label}</span>
        {status === "warn" ? <span className="tag amber"><Icon name="warn" size={13} />需留意</span> : icon}
      </div>
      <div className="row" style={{ gap: 6, alignItems: "baseline", marginTop: 8 }}><span className="stat-value">{value}</span>{sub && <span className="small muted">{sub}</span>}</div>
    </div>
  );
}

export function Ring({ value, label, size = 120 }: { value: number; label: string; size?: number }) {
  const r = size / 2 - 10, c = 2 * Math.PI * r;
  return (
    <div style={{ textAlign: "center" }}>
      <div className="ring" style={{ width: size, height: size }} title={`${label}：${(value * 100).toFixed(1)}%`}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#e8eef6" strokeWidth="10" />
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--primary)" strokeWidth="10" strokeLinecap="round" strokeDasharray={`${c * value} ${c}`} />
        </svg>
        <div className="rv"><div><b>{Math.round(value * 100)}%</b></div></div>
      </div>
      <div className="small muted" style={{ marginTop: 8 }}>{label}</div>
    </div>
  );
}

// 單一數列的橫條（一個色相，每條都有數值標籤，滑過顯示完整數字）
export function HBars({ rows, unit = "" }: { rows: { label: string; value: number; max: number; tip?: string }[]; unit?: string }) {
  return (
    <div>
      {rows.map((r) => (
        <div key={r.label} className="hbar" title={r.tip ?? `${r.label}：${r.value}${unit}`}>
          <span>{r.label}</span>
          <div className="track"><div className="fill" style={{ width: `${r.max ? (r.value / r.max) * 100 : 0}%` }} /></div>
          <span className="val">{r.max ? Math.round((r.value / r.max) * 100) : 0}%</span>
        </div>
      ))}
    </div>
  );
}

export function QualityReportView({ r, compact }: { r: QualityReport; compact?: boolean }) {
  return (
    <>
      <div className={`grid ${compact ? "c2" : "c4"}`}>
        <Kpi label="分配人數" value={r.total_students.toLocaleString()} sub={`使用 ${r.rooms_used} 間房`} />
        <Kpi label="不相容同房" value={r.incompatible_rooms} sub="間" status={r.incompatible_rooms > 0 ? "warn" : undefined} />
        <Kpi label="非志願分配" value={r.unpreferred_count} sub="人" />
        <Kpi label="1 人房使用" value={r.single_rooms_used} sub="間" />
      </div>
      <div className="card" style={{ marginTop: 18 }}>
        <div className="card-title">志願與相容度</div>
        <div className="row" style={{ gap: 28, justifyContent: "space-around" }}>
          <Ring value={r.first_choice_rate} label="第一志願達成率" size={compact ? 100 : 120} />
          <Ring value={r.avg_compatibility} label="平均室友相容度" size={compact ? 100 : 120} />
        </div>
        <div className="divider" />
        <dl className="kv" style={{ gridTemplateColumns: "1fr auto" }}>
          <dt>跨偏好房數</dt><dd>{r.cross_priority_rooms} 間</dd>
          <dt>已使用房間內空床</dt><dd>{r.empty_beds} 床</dd>
          <dt>全部未分配床位</dt><dd>{r.unused_beds_total} 床</dd>
        </dl>
      </div>
    </>
  );
}

// 媒合算法 vs. 隨機分配對照組（測試媒合 8.2、執行紀錄 8.3）
// 隨機分配只遵守性別、容量、同隊同房，固定種子多次執行取平均；用來檢驗媒合算法是否優於隨機。
const BASE_ROWS: { key: keyof QualityReport & keyof RandomBaseline; label: string; kind: "pct" | "num"; better: "high" | "low"; unit?: string }[] = [
  { key: "first_choice_rate", label: "第一志願達成率", kind: "pct", better: "high" },
  { key: "avg_compatibility", label: "平均室友相容度", kind: "pct", better: "high" },
  { key: "incompatible_rooms", label: "不相容同房", kind: "num", better: "low", unit: "間" },
  { key: "unpreferred_count", label: "非志願分配", kind: "num", better: "low", unit: "人" },
  { key: "cross_priority_rooms", label: "跨偏好房數", kind: "num", better: "low", unit: "間" },
  { key: "rooms_used", label: "使用房間數", kind: "num", better: "low", unit: "間" },
  { key: "empty_beds", label: "已使用房間內空床", kind: "num", better: "low", unit: "床" },
];

export function BaselineCompare({ r }: { r: QualityReport }) {
  const b = r.random_baseline;
  if (!b) return null;
  const show = (v: number | undefined, kind: "pct" | "num", unit = "") =>
    v == null ? "—" : kind === "pct" ? `${(v * 100).toFixed(1)}%` : `${Number.isInteger(v) ? v : v.toFixed(1)} ${unit}`;
  return (
    <div className="card" style={{ marginTop: 18 }}>
      <div className="card-title">與隨機分配比較 <span className="sub">{b.error ? "" : `隨機分配執行 ${b.runs} 次（種子 ${b.seeds}）取平均`}</span></div>
      {b.error ? <div className="small muted">無法產生隨機分配對照：{b.error}</div> : (
        <>
          <div className="table-wrap">
            <table className="table cmp">
              <thead><tr><th>指標</th><th>媒合算法</th><th>隨機分配</th><th>差距</th></tr></thead>
              <tbody>
                {BASE_ROWS.map((row) => {
                  const a = r[row.key] as number, rv = b[row.key];
                  const d = rv == null ? null : a - rv;
                  const good = d == null || Math.abs(d) < 1e-9 ? null : (row.better === "high" ? d > 0 : d < 0);
                  return (
                    <tr key={row.key}>
                      <td>{row.label}<span className="small muted">（{row.better === "high" ? "越高越好" : "越低越好"}）</span></td>
                      <td className={good === true ? "better" : good === false ? "worse" : ""}><b>{show(a, row.kind, row.unit)}</b></td>
                      <td>{show(rv, row.kind, row.unit)}</td>
                      <td className="small">{d == null ? "—" : row.kind === "pct" ? `${d >= 0 ? "+" : ""}${(d * 100).toFixed(1)} 個百分點` : `${d >= 0 ? "+" : ""}${Number.isInteger(d) ? d : d.toFixed(1)}`}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="small muted" style={{ marginTop: 10 }}>隨機分配只遵守性別、房間容量與同隊同房，不考慮志願、生活習慣、興趣與媒合偏好；綠色表示媒合算法較好、紅色表示較差。</div>
        </>
      )}
    </div>
  );
}

// 作廢批次確認（正式媒合 7.2、測試媒合 8.2 共用）。作廢會寫入操作紀錄；文件未定義作廢原因欄位，故不另外填寫。
export function VoidModal({ batchId, busy, onClose, onConfirm }: { batchId: number; busy?: boolean; onClose: () => void; onConfirm: () => void }) {
  return (
    <Modal title={`作廢批次 #${batchId}？`} onClose={onClose}
      actions={<>
        <button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-danger" disabled={busy} onClick={onConfirm}>確認作廢</button>
      </>}>
      此批次的分配結果會被捨棄，學生不會看到；作廢後可以重新執行。作廢動作會記錄在操作紀錄中。
    </Modal>
  );
}
