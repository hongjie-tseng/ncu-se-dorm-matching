// 8.4 滿意度統計（宿舍管理員與開發者共用）
// 串接：GET /stats/satisfaction?year= → { published, participants, counts, by_status, satisfied_rate, by_priority, dissatisfaction_reasons, quality_report }
// 參與學生 = 正式批次所有分配到床位的學生（已確認、已放棄、逾期）；未填寫 = 參與學生 − 已填寫
// 管理員：年度跟著左下角的學年度切換；開發者：在本頁選年度
import { useState } from "react";
import { auth, qs } from "../../api";
import { Kpi, Ring } from "../../components/report";
import { Icon, Loading, PageHead, pct } from "../../components/ui";
import { useApi } from "../../hooks";
import type { SatisfactionStats } from "../../types";
import { useYear } from "../../year";

// 類別色：滿意 = 主色、不滿意 = 珊瑚、未填寫 = 灰（珊瑚對比較低，因此一律附數字與表格）
const C = { 滿意: "#1d5fb8", 不滿意: "#f2a516", 未填寫: "#d5dde8" } as const;
type K = keyof typeof C;
const cnt = (c: Record<string, number> | undefined, k: string) => c?.[k] ?? 0;

export default function StatsPage() {
  const thisYear = auth.user()?.academic_year ?? 115;
  const Y = useYear();
  const isAdmin = auth.user()?.role === "宿舍管理員";
  const [devYear, setDevYear] = useState(thisYear);
  const year = isAdmin ? Y.year : devYear;
  const setYear = isAdmin ? Y.setYear : setDevYear;
  const years = isAdmin ? Y.years.map((y) => y.academic_year) : [thisYear, thisYear - 1, thisYear - 2];
  const cur = useApi<SatisfactionStats>(`/stats/satisfaction${qs({ year })}`);
  const prevQ = useApi<SatisfactionStats>(`/stats/satisfaction${qs({ year: year - 1 })}`);

  const head = (
    <PageHead title="滿意度統計" desc="統計正式批次所有分配學生（已確認、已放棄、逾期）；未填寫 = 參與學生 − 已填寫；滿意率 = 滿意 ÷（滿意＋不滿意）"
      right={<select className="select" style={{ width: "auto" }} value={year} onChange={(e) => setYear(+e.target.value)} aria-label="學年度">
        {years.map((y) => <option key={y} value={y}>{y} 學年度</option>)}
      </select>} />
  );
  if (!cur.data) return <>{head}<Loading error={cur.error} onRetry={cur.reload} /></>;
  const s = cur.data;
  if (!s.published) {
    return <>{head}<div className="card empty"><div className="em-icon"><Icon name="chart" size={28} /></div>{year} 學年度尚未公布正式媒合結果，沒有滿意度資料。</div></>;
  }
  const prev = prevQ.data?.published ? prevQ.data : null;
  const total = s.participants ?? (Object.keys(C) as K[]).reduce((a, k) => a + cnt(s.counts, k), 0);
  const answered = cnt(s.counts, "滿意") + cnt(s.counts, "不滿意");
  const diff = prev && s.satisfied_rate != null && prev.satisfied_rate != null ? (s.satisfied_rate - prev.satisfied_rate) * 100 : null;
  const share = (n: number) => (total ? (n / total) * 100 : 0);
  const reasons = s.dissatisfaction_reasons ?? [];

  return (
    <>
      {head}
      <div className="grid c4" style={{ marginBottom: 18 }}>
        <Kpi label="整體滿意率" value={pct(s.satisfied_rate)}
          sub={diff === null ? undefined : `${diff >= 0 ? "▲" : "▼"} ${Math.abs(diff).toFixed(1)} 個百分點（較 ${year - 1}）`} />
        <Kpi label="已填寫" value={answered.toLocaleString()} sub={`填答率 ${total ? ((answered / total) * 100).toFixed(0) : 0}%`} />
        <Kpi label="滿意" value={cnt(s.counts, "滿意").toLocaleString()} sub="人" />
        <Kpi label="不滿意" value={cnt(s.counts, "不滿意").toLocaleString()} sub="人" />
      </div>

      <div className="grid c2">
        <div className="card">
          <div className="card-title">填答分布 <span className="sub">參與學生 {total.toLocaleString()} 人{s.by_status ? `（已確認 ${cnt(s.by_status, "已確認")}、已放棄 ${cnt(s.by_status, "已放棄")}、待確認 ${cnt(s.by_status, "待確認")}）` : ""}</span></div>
          {total === 0 ? <div className="small muted">此批次沒有分配到床位的學生。</div> : (
            <>
              <div className="stack-bar">
                {(Object.keys(C) as K[]).map((k) => (
                  <span key={k} style={{ width: `${share(cnt(s.counts, k))}%`, background: C[k] }} title={`${k}：${cnt(s.counts, k)} 人（${share(cnt(s.counts, k)).toFixed(1)}%）`} />
                ))}
              </div>
              <div className="legend" style={{ marginTop: 12 }}>
                {(Object.keys(C) as K[]).map((k) => <span key={k}><i style={{ background: C[k] }} />{k} {cnt(s.counts, k).toLocaleString()}（{share(cnt(s.counts, k)).toFixed(0)}%）</span>)}
              </div>
            </>
          )}
          <div className="divider" />
          <div className="row" style={{ justifyContent: "space-around" }}>
            {s.satisfied_rate != null ? <Ring value={s.satisfied_rate} label={`${year} 學年度滿意率`} /> : <span className="small muted">尚無人填寫滿意度</span>}
            {prev?.satisfied_rate != null && <Ring value={prev.satisfied_rate} label={`${year - 1} 學年度滿意率`} />}
          </div>
        </div>

        <div className="card">
          <div className="card-title">依媒合偏好比較 <span className="sub">協助判斷哪種偏好的配對效果較好</span></div>
          {Object.keys(s.by_priority ?? {}).length === 0 && <div className="small muted">尚無資料</div>}
          {Object.entries(s.by_priority ?? {}).map(([p, v]) => {
            const n = cnt(v.counts, "滿意") + cnt(v.counts, "不滿意");
            return (
              <div key={p} style={{ marginBottom: 18 }}>
                <div className="row between small" style={{ marginBottom: 6 }}><b>{p}</b><span className="muted">滿意率 <b style={{ color: "var(--ink)" }}>{pct(v.satisfied_rate)}</b>・{n} 人</span></div>
                <div className="stack-bar">
                  <span style={{ width: `${n ? (cnt(v.counts, "滿意") / n) * 100 : 0}%`, background: C.滿意 }} title={`滿意 ${cnt(v.counts, "滿意")}`} />
                  <span style={{ width: `${n ? (cnt(v.counts, "不滿意") / n) * 100 : 0}%`, background: C.不滿意 }} title={`不滿意 ${cnt(v.counts, "不滿意")}`} />
                </div>
              </div>
            );
          })}
          <div className="legend"><span><i style={{ background: C.滿意 }} />滿意</span><span><i style={{ background: C.不滿意 }} />不滿意</span></div>
          <table className="table" style={{ marginTop: 16, fontSize: 13 }}>
            <thead><tr><th>媒合偏好</th><th>滿意</th><th>不滿意</th><th>滿意率</th></tr></thead>
            <tbody>{Object.entries(s.by_priority ?? {}).map(([p, v]) => <tr key={p}><td>{p}</td><td>{cnt(v.counts, "滿意")}</td><td>{cnt(v.counts, "不滿意")}</td><td>{pct(v.satisfied_rate)}</td></tr>)}</tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <div className="card-title">不滿意原因 <span className="sub">學生自由填寫，共 {reasons.length} 則</span></div>
        {reasons.length === 0 ? <div className="small muted">目前沒有不滿意的回饋。</div> : (
          <div className="grid c2" style={{ gap: 10 }}>
            {reasons.map((r, i) => <div key={i} className="reason">「{r}」</div>)}
          </div>
        )}
      </div>
    </>
  );
}
