// 4.1 查詢分配結果與室友資訊 / 4.2 確認或放棄床位 / 4.3 滿意度
// 串接：GET /results/mine、POST /results/mine/confirm、/forfeit、/satisfaction {satisfied, reason}
// 室友資訊為 RoommateProfileDTO：姓名、系所、年級、床號與問卷（不含學號、帳號）
// 床位確認期限已過仍未確認者，後端回傳「已放棄」（expired = true）
import { Fragment, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, post } from "../../api";
import { Callout, ErrorBox, fmt, Icon, Loading, Modal, PageHead, StatusTag, useToast } from "../../components/ui";
import { LIFESTYLE_LABELS } from "../../constants";
import { useApi } from "../../hooks";
import type { MyResult } from "../../types";

export default function ResultPage() {
  const { data, error, reload } = useApi<MyResult>("/results/mine");
  const nav = useNavigate();
  if (error && (error.code === "NOT_PUBLISHED" || error.code === "NO_ALLOCATION")) {
    return (
      <>
        <PageHead title="分配結果" />
        <div className="card empty">
          <div className="em-icon"><Icon name="bed" size={28} /></div>
          {error.code === "NOT_PUBLISHED" ? "本學年度的分配結果尚未公布，公布時會通知你。" : "你在本學年度沒有分配結果。"}
          <div style={{ marginTop: 14 }}><button className="btn btn-ghost" onClick={() => nav("/student/status")}>查看申請進度</button></div>
        </div>
      </>
    );
  }
  if (!data) return <Loading error={error} onRetry={reload} />;
  return <ResultView r={data} reload={reload} />;
}

function ResultView({ r, reload }: { r: MyResult; reload: () => void }) {
  const status = r.allocation_status;
  const [modal, setModal] = useState<"confirm" | "forfeit" | null>(null);
  const [typed, setTyped] = useState("");
  const [sat, setSat] = useState<boolean | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const toast = useToast();
  const left = useCountdown(r.confirm_deadline);
  const satDone = !!r.satisfaction;

  const beds = Array.from({ length: r.capacity }, (_, i) => i + 1);
  const others = r.roommates;
  const run = async (path: string, body: unknown, msg: string, kind: "ok" | "warn" = "ok") => {
    setBusy(true); setError(null);
    try { await post(path, body); toast(msg, kind); setModal(null); setTyped(""); reload(); }
    catch (e) { setError(e as ApiError); setModal(null); }
    finally { setBusy(false); }
  };

  return (
    <>
      <PageHead title="分配結果" desc={`床位確認期限：${fmt(r.confirm_deadline)}`} right={<StatusTag s={status} />} />
      {error && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}

      <div className="hero">
        <div className="grid c2" style={{ position: "relative", zIndex: 1, alignItems: "center" }}>
          <div>
            <span className="tag" style={{ background: "rgba(255,255,255,.18)", color: "#fff" }}>{r.preference_rank ? `第 ${r.preference_rank} 志願` : "非志願分配"}</span>
            <h2 style={{ fontSize: 34, margin: "12px 0 4px" }}>{r.dormitory_name} {r.room_number}</h2>
            <p className="muted">{r.capacity} 人房・你的床位是 <b style={{ color: "#fff" }}>{r.bed_number} 號床</b></p>
            {status === "待確認" && (
              <>
                <p className="muted small" style={{ margin: "18px 0 8px" }}>距離確認截止（{fmt(r.confirm_deadline)}）</p>
                <div className="countdown">
                  {[["天", left.d], ["時", left.h], ["分", left.m]].map(([u, v]) => (
                    <div key={u} className="cd-box"><b>{v}</b><small>{u}</small></div>
                  ))}
                </div>
                {new Date(r.confirm_deadline).toDateString() === new Date().toDateString() && (
                  <p style={{ marginTop: 10, fontWeight: 700, color: "#ffd36b" }}>注意今日須完成確認！</p>
                )}
              </>
            )}
          </div>
          <div className="room-visual">
            {beds.map((b) => (
              <div key={b} className={`bed ${b === r.bed_number ? "me" : ""}`}>
                <div className="row" style={{ gap: 6 }}><Icon name="bed" size={16} />{b} 號床</div>
                <div style={{ marginTop: 6, fontSize: 14 }}>{b === r.bed_number ? "你" : others.find((m) => m.bed_number === b)?.display_name ?? "—"}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {status === "待確認" && (
        <div className="card" style={{ marginTop: 18 }}>
          <div className="row between">
            <div>
              <b style={{ fontSize: 16 }}>確認你的床位</b>
              <p className="small muted" style={{ marginTop: 4 }}>逾期未確認將視為放棄床位；放棄後空出的床位不會再分配。</p>
            </div>
            <div className="row">
              <button className="btn btn-ghost" onClick={() => setModal("forfeit")}>放棄床位</button>
              <button className="btn btn-primary btn-lg" onClick={() => setModal("confirm")}><Icon name="check" size={18} />確認入住</button>
            </div>
          </div>
        </div>
      )}
      {status === "已放棄" && <div style={{ marginTop: 18 }}><Callout kind="err">{r.expired ? "你未於床位確認期限內確認，已視為放棄此床位。" : "你已放棄此床位。"}如需協助請洽住宿服務組。</Callout></div>}

      <h3 style={{ margin: "26px 0 14px", fontSize: 18 }}>你的室友{others.length === 0 && <span className="small muted">（目前沒有室友）</span>}</h3>
      <div className="grid c3">
        {others.map((m) => {
          const shared = m.interests.filter((x) => r.my_interests.includes(x));
          return (
            <div key={m.bed_number} className="card" style={{ marginTop: 0 }}>
              <div className="row" style={{ gap: 12, marginBottom: 14 }}>
                <span className="avatar lg" style={{ background: m.same_team ? undefined : "linear-gradient(135deg, var(--teal), #7ee0d2)" }}>{m.display_name[0]}</span>
                <div>
                  <b style={{ fontSize: 16 }}>{m.display_name}</b> <span className="small muted">{m.department}{m.year_level}・{m.bed_number} 號床</span>
                  <div className="mini-tags" style={{ marginTop: 4 }}>
                    {m.same_team ? <span className="tag purple">隊友</span> : <span className="tag teal">新室友</span>}
                    {m.filled_by_leader && <span className="tag gray">問卷由隊長填寫</span>}
                  </div>
                </div>
              </div>
              <dl className="kv" style={{ fontSize: 13.5, gridTemplateColumns: "auto 1fr", margin: 0 }}>
                {Object.entries(m.lifestyle).map(([k, v]) => (<Fragment key={k}><dt>{(LIFESTYLE_LABELS[k] ?? k).replace(/（.*）/, "")}</dt><dd>{v}</dd></Fragment>))}
              </dl>
              <div className="divider" style={{ margin: "14px 0" }} />
              <div className="small muted">興趣{shared.length > 0 && <>・<b style={{ color: "var(--accent)" }}>{shared.length} 項和你相同</b></>}</div>
              <div className="mini-tags">
                {m.interests.map((it) => <span key={it} className={`tag ${shared.includes(it) ? "coral" : "gray"}`}>{shared.includes(it) && "♥ "}{it}</span>)}
              </div>
            </div>
          );
        })}
      </div>

      {(r.can_rate || satDone) && (
        <div className="card" style={{ marginTop: 18 }}>
          <div className="card-title">室友配對滿意度 <span className="sub">協助我們改進明年的媒合演算法</span></div>
          {satDone ? (
            <Callout kind="ok">感謝你的回饋！你填寫的是「{r.satisfaction}」{r.dissatisfaction_reason ? `：${r.dissatisfaction_reason}` : ""}。</Callout>
          ) : (
            <>
              <div className="sat-opts">
                <button className={`big-opt ${sat === true ? "on" : ""}`} onClick={() => setSat(true)}>
                  <div className="bi" style={{ background: "var(--green-50)", color: "var(--green)", fontSize: 22 }}>😊</div><b>滿意</b>
                  <div className="small muted">室友作息與興趣都蠻合得來</div>
                </button>
                <button className={`big-opt ${sat === false ? "on" : ""}`} onClick={() => setSat(false)}>
                  <div className="bi" style={{ background: "var(--red-50)", color: "var(--red)", fontSize: 22 }}>😕</div><b>不滿意</b>
                  <div className="small muted">配對結果和期待有落差</div>
                </button>
              </div>
              <div className="field" style={{ marginTop: 16 }}>
                <label>原因{sat === false ? "（必填，200 字內）" : "（選填，200 字內）"}</label>
                <textarea className="textarea" maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />
                <span className="small muted" style={{ textAlign: "right" }}>{reason.length} / 200</span>
              </div>
              <button className="btn btn-primary" disabled={sat === null || busy || (sat === false && !reason.trim())}
                onClick={() => run("/results/mine/satisfaction", { satisfied: sat, reason: reason.trim() || null }, "已送出滿意度")}>送出</button>
            </>
          )}
        </div>
      )}

      {modal === "confirm" && (
        <Modal title="確認入住此床位？" onClose={() => setModal(null)}
          actions={<>
            <button className="btn btn-ghost" onClick={() => setModal(null)}>再想想</button>
            <button className="btn btn-primary" disabled={busy} onClick={() => run("/results/mine/confirm", undefined, "床位已確認")}>確認入住</button>
          </>}>
          確認 {r.dormitory_name} {r.room_number} 室 {r.bed_number} 號床。確認後即可填寫室友滿意度。
        </Modal>
      )}
      {modal === "forfeit" && (
        <Modal title="確定要放棄床位？" onClose={() => { setModal(null); setTyped(""); }}
          actions={<>
            <button className="btn btn-ghost" onClick={() => { setModal(null); setTyped(""); }}>返回</button>
            <button className="btn btn-danger" disabled={typed !== "放棄" || busy} onClick={() => run("/results/mine/forfeit", undefined, "已放棄床位", "warn")}>確定放棄</button>
          </>}>
          放棄後<b>無法復原</b>，本學年度不會再為你重新分配床位。請輸入「放棄」以確認。
          <input className="input" style={{ marginTop: 12 }} value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="放棄" />
        </Modal>
      )}
    </>
  );
}

function useCountdown(iso: string) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 30_000); return () => clearInterval(t); }, []);
  const ms = Math.max(0, +new Date(iso) - now);
  return { d: Math.floor(ms / 864e5), h: Math.floor(ms / 36e5) % 24, m: Math.floor(ms / 6e4) % 60 };
}
