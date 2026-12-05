// 3.1 發起組隊 / 3.2 回覆組隊邀請
// 串接：GET /teams/mine、GET /teams/candidates/{學號}（加入時立即查姓名、系所、年級與資格）、
//       POST /teams {member_student_ids}、POST /teams/{id}/reply {accept}、GET /meta/schedule
import { ReactNode, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, auth, post } from "../../api";
import { Callout, ErrorBox, fmt, Icon, Loading, Modal, PageHead, StatusTag, useToast } from "../../components/ui";
import type { Candidate, Schedule, Team } from "../../types";

export default function TeamPage() {
  const me = auth.user()!;
  const nav = useNavigate();
  const toast = useToast();
  const [teams, setTeams] = useState<Team[] | null>(null);
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const [loadErr, setLoadErr] = useState<ApiError | null>(null);
  const [tab, setTab] = useState<"mine" | "invite">("mine");
  const [ids, setIds] = useState<Candidate[]>([]);
  const [input, setInput] = useState("");
  const [looking, setLooking] = useState(false);
  const [confirm, setConfirm] = useState<null | { id: number; accept: boolean }>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const load = () => {
    setLoadErr(null);
    Promise.all([api<Team[]>("/teams/mine"), api<Schedule | null>("/meta/schedule")])
      .then(([t, s]) => { setTeams(t); setSchedule(s); })
      .catch((e) => setLoadErr(e as ApiError));
  };
  useEffect(load, []);
  if (!teams) return <Loading error={loadErr} onRetry={load} />;

  const active = teams.filter((t) => t.team_status !== "已取消");
  const myDecision = (t: Team) => t.members.find((m) => m.student_id === me.user_id)?.decision;
  const team = active.find((t) => t.leader === me.user_id || myDecision(t) === "同意") ?? null;
  const invites = active.filter((t) => myDecision(t) === "待確認");
  const cancelled = teams.filter((t) => t.team_status === "已取消").slice(-1)[0];
  const isLeader = team?.leader === me.user_id;
  const canInitiate = schedule ? Date.now() <= +new Date(schedule.team_initiate_deadline) : false;

  const addId = async () => {
    const v = input.trim().toUpperCase();
    if (!/^[A-Z0-9]\d{8}$/.test(v)) return toast("請輸入 9 碼學號", "warn");
    if (v === me.user_id) return toast("不需要輸入自己的學號", "warn");
    if (ids.some((c) => c.student_id === v) || ids.length >= 3) return;
    setLooking(true); setError(null);
    try {   // 立即查出同學姓名、系所、年級；不符資格（性別不同、已有申請或隊伍…）直接顯示原因
      const c = await api<Candidate>(`/teams/candidates/${encodeURIComponent(v)}`);
      setIds((l) => [...l, c]); setInput("");
    } catch (e) { setError(e as ApiError); } finally { setLooking(false); }
  };
  const create = async () => {
    setBusy(true); setError(null);
    try {
      await post("/teams", { member_student_ids: ids.map((c) => c.student_id) });
      setIds([]); toast("已送出組隊邀請"); load();
    } catch (e) { setError(e as ApiError); } finally { setBusy(false); }
  };
  const reply = async (id: number, accept: boolean) => {
    setBusy(true); setError(null);
    try {
      await post(`/teams/${id}/reply`, { accept });
      toast(accept ? "已同意加入隊伍" : "已婉拒邀請"); setTab("mine"); load();
    } catch (e) { setError(e as ApiError); } finally { setBusy(false); setConfirm(null); }
  };

  const accepted = team ? team.members.filter((m) => m.decision === "同意").length : 0;

  return (
    <>
      <PageHead title="組隊" desc={schedule ? `發起截止 ${fmt(schedule.team_initiate_deadline)}・回覆截止 ${fmt(schedule.team_reply_deadline)}` : "尚未設定作業期程"}
        right={
          <div className="tabs">
            <button className={`tab ${tab === "mine" ? "on" : ""}`} onClick={() => setTab("mine")}>我的隊伍</button>
            <button className={`tab ${tab === "invite" ? "on" : ""}`} onClick={() => setTab("invite")}>
              收到的邀請{invites.length > 0 && <span className="count">{invites.length}</span>}
            </button>
          </div>
        } />

      {error && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}

      {tab === "mine" && (team ? (
        <div className="grid side">
          <div className="card">
            <div className="row between" style={{ marginBottom: 18 }}>
              <div className="card-title" style={{ margin: 0 }}>隊伍 #{team.team_application_id}</div>
              <StatusTag s={team.team_status} />
            </div>
            <div className="row between small" style={{ marginBottom: 8 }}>
              <span className="muted">成員回覆進度</span><b>{accepted} / {team.members.length} 已同意</b>
            </div>
            <div className="progress" style={{ marginBottom: 20 }}><span style={{ width: `${(accepted / team.members.length) * 100}%` }} /></div>

            <div className="stack">
              <Member name={team.leader_name ?? team.leader} id={withBrief(team.leader, team.leader_brief)}
                right={<span className="tag purple">隊長{isLeader ? "（你）" : ""}</span>} />
              {team.members.map((m) => (
                <Member key={m.student_id} name={`${m.name ?? m.student_id}${m.student_id === me.user_id ? "（你）" : ""}`}
                  id={withBrief(m.student_id, m.brief)} right={<StatusTag s={m.decision} />} />
              ))}
            </div>
            {team.team_status === "已成立" && (
              <>
                <div className="divider" />
                {team.application_id
                  ? <Callout kind="ok">隊長已送出住宿申請（#{team.application_id}），可到「申請進度」查看內容。</Callout>
                  : isLeader
                    ? <div className="row between"><span className="small muted">隊伍已成立，請代表全隊送出住宿申請。</span>
                        <button className="btn btn-primary btn-sm" onClick={() => nav("/student/apply")}>填寫申請</button></div>
                    : <Callout kind="warn">隊長尚未送出住宿申請。</Callout>}
              </>
            )}
          </div>
          <div className="card">
            <div className="card-title">接下來</div>
            <div className="timeline">
              <Tl done title="發起組隊" desc={`已邀請 ${team.members.length} 位成員`} />
              <Tl done={team.team_status === "已成立"} cur={team.team_status === "待成員確認"} title="等待成員回覆"
                desc={`${fmt(team.reply_deadline)} 前全員同意即成立`} />
              <Tl done={!!team.application_id} cur={team.team_status === "已成立" && !team.application_id} title="隊長送出住宿申請"
                desc={`${fmt(schedule?.application_deadline)} 前，由隊長代表全隊填寫問卷`} />
            </div>
            <div style={{ marginTop: 18 }}><Callout kind="warn">任一成員拒絕或逾期未回覆，隊伍將自動取消；申請截止時仍未送出申請的隊伍也會取消。</Callout></div>
          </div>
        </div>
      ) : (
        <div className="grid side">
          <div className="card">
            <div className="card-title">發起組隊 <span className="sub">邀請 1～3 位同性別同學，最多 4 人同房</span></div>
            {cancelled && <div style={{ marginBottom: 14 }}><Callout kind="warn">你之前的隊伍 #{cancelled.team_application_id} 已取消，可以重新組隊或改為個人申請。</Callout></div>}
            {!canInitiate && <div style={{ marginBottom: 14 }}><Callout kind="warn">目前不在組隊發起期間{schedule ? `（截止於 ${fmt(schedule.team_initiate_deadline)}）` : ""}。</Callout></div>}
            <div className="row" style={{ flexWrap: "nowrap" }}>
              <input className="input" placeholder="輸入同學學號，例如 115000003" value={input} maxLength={9}
                onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && !looking && addId()} disabled={ids.length >= 3 || !canInitiate} />
              <button className="btn btn-ghost" onClick={addId} disabled={ids.length >= 3 || !canInitiate || looking}><Icon name="plus" size={18} />{looking ? "查詢中…" : "加入"}</button>
            </div>
            <div className="stack" style={{ marginTop: 16 }}>
              <Member name={`${me.name}（你）`} id={withBrief(me.user_id, `${me.department ?? ""}${me.year_level ?? ""}`)} right={<span className="tag purple">隊長</span>} />
              {ids.map((c) => (
                <Member key={c.student_id} name={c.name} id={withBrief(c.student_id, `${c.department}${c.year_level}`)}
                  right={<>
                    <span className="tag amber">待邀請</span>
                    <button className="btn btn-ghost btn-sm" onClick={() => setIds(ids.filter((x) => x.student_id !== c.student_id))} aria-label="移除"><Icon name="x" size={16} /></button>
                  </>} />
              ))}
              {Array.from({ length: 3 - ids.length }).map((_, i) => (
                <div key={i} style={{ border: "1.5px dashed var(--line)", borderRadius: 14, padding: 14, textAlign: "center" }} className="small muted">空位</div>
              ))}
            </div>
            <button className="btn btn-primary btn-block" style={{ marginTop: 18 }} disabled={ids.length === 0 || busy || !canInitiate} onClick={create}>
              <Icon name="send" size={18} />{busy ? "送出中…" : `送出邀請（${ids.length + 1} 人隊伍）`}
            </button>
          </div>
          <div className="card">
            <div className="card-title">組隊須知</div>
            <ul className="small" style={{ paddingLeft: 18, lineHeight: 2, color: "var(--ink-2)", margin: 0 }}>
              <li>隊員須為同性別、在學，且尚未有有效申請或隊伍</li>
              <li>全員同意後隊伍成立，由隊長送出住宿申請</li>
              <li>隊伍成員會共用隊長填寫的問卷內容</li>
              <li>媒合時同一隊伍保證分在同一間房</li>
            </ul>
          </div>
        </div>
      ))}

      {tab === "invite" && (invites.length === 0 ? (
        <div className="card empty"><div className="em-icon"><Icon name="mail" size={28} /></div>目前沒有待回覆的邀請</div>
      ) : (
        <div className="grid c2">
          {invites.map((iv) => {
            const leaderName = iv.leader_name ?? iv.leader;
            return (
              <div className="card" key={iv.team_application_id} style={{ marginTop: 0 }}>
                <div className="row" style={{ gap: 14, marginBottom: 16 }}>
                  <span className="avatar lg" style={{ background: "linear-gradient(135deg, var(--accent), #f8c14a)" }}>{leaderName[0]}</span>
                  <div><b style={{ fontSize: 16 }}>{leaderName} 邀請你組隊</b><div className="small muted">{iv.leader_brief ? `${iv.leader_brief}・` : ""}隊伍 #{iv.team_application_id}</div></div>
                </div>
                <div className="small muted" style={{ marginBottom: 8 }}>隊伍成員（{iv.members.length + 1} 人）</div>
                <div className="mini-tags" style={{ marginBottom: 16 }}>
                  <span className="tag purple">{leaderName}（隊長）</span>
                  {iv.members.map((m) => <span key={m.student_id} className="tag gray">{m.student_id === me.user_id ? "你" : `${m.name ?? m.student_id}${m.brief ? ` ${m.brief}` : ""}`}・{m.decision}</span>)}
                </div>
                <Callout kind="info">請於 {fmt(iv.reply_deadline)} 前回覆。同意後，將由隊長代表你填寫住宿申請。</Callout>
                <div className="row" style={{ marginTop: 16 }}>
                  <button className="btn btn-ghost" style={{ flex: 1 }} onClick={() => setConfirm({ id: iv.team_application_id, accept: false })}>婉拒</button>
                  <button className="btn btn-primary" style={{ flex: 1 }} onClick={() => setConfirm({ id: iv.team_application_id, accept: true })}><Icon name="check" size={18} />同意加入</button>
                </div>
              </div>
            );
          })}
        </div>
      ))}

      {confirm && (
        <Modal title={confirm.accept ? "同意加入隊伍？" : "婉拒這個邀請？"} onClose={() => setConfirm(null)}
          actions={<>
            <button className="btn btn-ghost" onClick={() => setConfirm(null)}>返回</button>
            <button className={`btn ${confirm.accept ? "btn-primary" : "btn-danger"}`} disabled={busy}
              onClick={() => reply(confirm.id, confirm.accept)}>{confirm.accept ? "同意" : "婉拒"}</button>
          </>}>
          {confirm.accept ? "同意後不能再另外個人申請或加入其他隊伍。" : "婉拒後，這支隊伍會被取消，隊長會收到通知。"}
        </Modal>
      )}
    </>
  );
}

/** 「學號・系所年級」，例如 115000003・資管系大一 */
const withBrief = (id: string, brief?: string | null) => (brief ? `${id}・${brief}` : id);

function Member({ name, id, right }: { name: string; id: string; right: ReactNode }) {
  return (
    <div className="row" style={{ padding: "10px 14px", border: "1px solid var(--line)", borderRadius: 14, flexWrap: "nowrap" }}>
      <span className="avatar">{name[0]}</span>
      <div style={{ flex: 1, minWidth: 0 }}><b style={{ fontSize: 14.5 }}>{name}</b><div className="small muted">{id}</div></div>
      {right}
    </div>
  );
}

export function Tl({ done, cur, title, desc }: { done?: boolean; cur?: boolean; title: string; desc: string }) {
  return (
    <div className={`tl-item ${done ? "done" : ""} ${cur ? "cur" : ""}`}>
      <span className="tl-dot">{done ? <Icon name="check" size={15} stroke={2.6} /> : cur ? <Icon name="clock" size={15} /> : null}</span>
      <div className="tl-body"><h4>{title}</h4><p>{desc}</p></div>
    </div>
  );
}
