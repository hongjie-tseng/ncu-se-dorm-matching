// 3.3 申請與組隊狀態（學生端首頁）
// 串接：GET /applications/mine、GET /teams/mine、GET /results/mine、GET /notifications、GET /meta/schedule、GET /meta/options
import { Fragment, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, auth } from "../../api";
import { fmt, Icon, Loading, StatusTag } from "../../components/ui";
import { LIFESTYLE_LABELS } from "../../constants";
import type { Application, MyResult, Notification, Options, Schedule, Team } from "../../types";
import { Tl } from "./TeamPage";

type Data = { apps: Application[]; teams: Team[]; notes: Notification[]; schedule: Schedule | null; result: MyResult | null; opts: Options | null };

export default function StatusPage() {
  const nav = useNavigate();
  const me = auth.user()!;
  const [d, setD] = useState<Data | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);

  const load = () => {
    setErr(null);
    Promise.all([
      api<Application[]>("/applications/mine"), api<Team[]>("/teams/mine"), api<Notification[]>("/notifications"),
      api<Schedule | null>("/meta/schedule"), api<MyResult>("/results/mine").catch(() => null), api<Options>("/meta/options").catch(() => null),
    ]).then(([apps, teams, notes, schedule, result, opts]) => setD({ apps, teams, notes, schedule, result, opts })).catch((e) => setErr(e as ApiError));
  };
  useEffect(load, []);

  if (!d) return <Loading error={err} onRetry={load} />;

  const app = d.apps.find((a) => a.review_status !== "駁回") ?? d.apps[0] ?? null;
  const team = d.teams.find((t) => t.team_status !== "已取消") ?? null;
  const isLeader = team?.leader === me.user_id;
  const s = d.schedule;
  const inApply = s ? Date.now() >= +new Date(s.application_open_at) && Date.now() <= +new Date(s.application_deadline) : false;
  const hero = heroOf({ app, team, isLeader, result: d.result, inApply, schedule: s });

  return (
    <>
      <div className="hero" style={{ marginBottom: 20 }}>
        <div className="row between" style={{ position: "relative", zIndex: 1, alignItems: "flex-end" }}>
          <div>
            <p className="muted small">嗨，{me.name}</p>
            <h2 style={{ fontSize: 26, margin: "6px 0 8px" }}>{hero.title}</h2>
            <p className="muted">{hero.desc}</p>
          </div>
          <div className="row">
            <button className="btn btn-ghost" onClick={() => nav("/student/notifications")}><Icon name="bell" size={18} />通知</button>
            {hero.action && <button className="btn btn-accent" onClick={() => nav(hero.action!.to)}>{hero.action.label}<Icon name="arrowR" size={18} /></button>}
          </div>
        </div>
      </div>

      <div className="grid side">
        <div>
          <div className="card">
            {app ? (
              <>
                <div className="row between" style={{ marginBottom: 16 }}>
                  <div className="card-title" style={{ margin: 0 }}>住宿申請 <span className="sub">#{app.application_id}</span></div>
                  <StatusTag s={app.review_status} />
                </div>
                <div className="grid c3" style={{ gap: 12 }}>
                  <Mini label="申請方式" value={`${app.kind}申請${app.kind === "組隊" ? `（${app.team_size} 人）` : ""}`} />
                  <Mini label="送出時間" value={fmt(app.submitted_at)} />
                  <Mini label="媒合偏好" value={app.matching_priority ?? "—"} />
                </div>
                {app.kind === "組隊" && app.application_student_id !== me.user_id && (
                  <p className="small muted" style={{ marginTop: 10 }}>此申請由隊長 {app.applicant_name} 代表全隊填寫。</p>
                )}
                {app.review_status === "駁回" && (
                  <p className="small" style={{ marginTop: 10, color: "var(--red)" }}>駁回原因：{app.rejection_reason}</p>
                )}
                <div className="divider" />
                <div className="small muted" style={{ marginBottom: 8 }}>宿舍志願</div>
                <div className="row">
                  {app.preferences.map((p) => <span key={p.preference_rank} className={`tag ${p.preference_rank === 1 ? "purple" : "gray"}`}>{p.preference_rank}. {p.dormitory_name}</span>)}
                </div>
                {app.lifestyle && (
                  <>
                    <div className="small muted" style={{ margin: "16px 0 8px" }}>生活習慣{app.kind === "組隊" && "（全隊共用）"}</div>
                    <dl className="kv" style={{ fontSize: 13.5, gridTemplateColumns: "auto 1fr", margin: 0 }}>
                      {Object.entries(LIFESTYLE_LABELS).map(([k, label]) => (
                        <Fragment key={k}><dt>{label.replace(/（.*）/, "")}</dt><dd>{app.lifestyle?.[k] ?? "—"}</dd></Fragment>
                      ))}
                    </dl>
                  </>
                )}
                <div className="small muted" style={{ margin: "16px 0 8px" }}>興趣</div>
                <div className="mini-tags" style={{ marginTop: 0 }}>
                  {app.interests.map((i) => (
                    <span key={i.interest_id} className="tag gray">{d.opts?.interests.find((x) => x.interest_id === i.interest_id)?.interest_name ?? `#${i.interest_id}`}</span>
                  ))}
                </div>
              </>
            ) : (
              <div className="empty" style={{ padding: 20 }}>
                <div className="em-icon"><Icon name="form" size={28} /></div>
                你本學年度還沒有住宿申請
                {inApply && <div style={{ marginTop: 14 }}><button className="btn btn-primary" onClick={() => nav("/student/apply")}>前往申請</button></div>}
              </div>
            )}
          </div>

          {team && (
            <div className="card">
              <div className="row between" style={{ marginBottom: 16 }}>
                <div className="card-title" style={{ margin: 0 }}>我的隊伍 <span className="sub">#{team.team_application_id}</span></div>
                <StatusTag s={team.team_status} />
              </div>
              <div className="row" style={{ gap: 16 }}>
                {[{ id: team.leader, name: team.leader_name, leader: true, decision: "同意" },
                  ...team.members.map((m) => ({ id: m.student_id, name: m.name, leader: false, decision: m.decision }))].map((p) => (
                  <div key={p.id} className="row" style={{ gap: 8 }}>
                    <span className="avatar">{(p.name ?? p.id)[0]}</span>
                    <span className="small"><b>{p.name ?? p.id}</b>{p.leader && <span className="muted">（隊長）</span>}
                      {!p.leader && p.decision !== "同意" && <span className="muted">・{p.decision}</span>}</span>
                  </div>
                ))}
              </div>
              {team.leader_not_submitted && (
                <p className="small" style={{ marginTop: 12, color: "#b45309" }}>隊長尚未送出住宿申請。</p>
              )}
            </div>
          )}

          <div className="card">
            <div className="row between" style={{ marginBottom: 6 }}>
              <div className="card-title" style={{ margin: 0 }}>最新通知</div>
              <button className="btn btn-ghost btn-sm" onClick={() => nav("/student/notifications")}>全部</button>
            </div>
            {d.notes.length === 0 && <div className="small muted" style={{ padding: "12px 0" }}>目前沒有通知</div>}
            {d.notes.slice(0, 3).map((n) => (
              <div key={n.notification_id} className="row" style={{ padding: "12px 0", borderBottom: "1px solid var(--line)", flexWrap: "nowrap" }}>
                <span style={{ width: 8, height: 8, borderRadius: 4, background: n.is_read ? "var(--line)" : "var(--accent)", flexShrink: 0 }} />
                <span style={{ flex: 1, fontSize: 14, fontWeight: n.is_read ? 400 : 600 }}>{n.title}</span>
                <span className="small muted hide-m">{fmt(n.created_at)}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card-title">住宿流程進度</div>
          <div className="timeline">
            {timeline({ app, team, result: d.result, schedule: s }).map((t) => <Tl key={t.title} {...t} />)}
          </div>
        </div>
      </div>
    </>
  );
}

function heroOf({ app, team, isLeader, result, inApply, schedule }: {
  app: Application | null; team: Team | null; isLeader: boolean; result: MyResult | null; inApply: boolean; schedule: Schedule | null;
}): { title: string; desc: string; action?: { label: string; to: string } } {
  if (result) {
    const left = Math.max(0, Math.ceil((+new Date(result.confirm_deadline) - Date.now()) / 864e5));
    const today = new Date(result.confirm_deadline).toDateString() === new Date().toDateString();
    if (result.allocation_status === "待確認") {
      return { title: "你的分配結果已公布 🎉", desc: `請在 ${fmt(result.confirm_deadline)} 前確認床位，${today ? "注意今日須完成確認！" : `還有 ${left} 天。`}`, action: { label: "查看結果", to: "/student/result" } };
    }
    if (result.expired) {
      return { title: "床位已視為放棄", desc: `你未於 ${fmt(result.confirm_deadline)} 前確認床位，系統已視為放棄。`, action: { label: "查看結果", to: "/student/result" } };
    }
    return { title: `床位${result.allocation_status}`, desc: `${result.dormitory_name} ${result.room_number} 室 ${result.bed_number} 號床`, action: { label: "查看結果", to: "/student/result" } };
  }
  if (app?.review_status === "核准") return { title: "申請已核准 ✅", desc: "請等待宿舍管理員執行正式媒合，結果公布時會通知你。" };
  if (app?.review_status === "待審核") return { title: "申請審核中", desc: `已於 ${fmt(app.submitted_at)} 送出，審核結果會以通知告訴你。` };
  if (app?.review_status === "駁回") {
    return inApply
      ? { title: "申請遭駁回", desc: `原因：${app.rejection_reason}。申請期限前可重新提出。`, action: { label: "重新申請", to: "/student/apply" } }
      : { title: "申請遭駁回", desc: `原因：${app.rejection_reason}。住宿申請期限已截止。` };
  }
  if (team?.team_status === "待成員確認") return { title: "等待隊員回覆", desc: `全員於 ${fmt(team.reply_deadline)} 前同意後隊伍即成立。`, action: { label: "查看隊伍", to: "/student/team" } };
  if (team?.team_status === "已成立") {
    return isLeader
      ? { title: "隊伍已成立，請送出住宿申請", desc: `請於 ${fmt(schedule?.application_deadline)} 前代表全隊填寫志願與問卷。`, action: { label: "填寫申請", to: "/student/apply" } }
      : { title: "隊伍已成立", desc: "隊長尚未送出住宿申請，送出後你會收到通知。" };
  }
  if (inApply) return { title: "開始申請宿舍", desc: `住宿申請開放至 ${fmt(schedule?.application_deadline)}，可個人申請或先與同學組隊。`, action: { label: "前往申請", to: "/student/apply" } };
  return { title: "目前不在申請期間", desc: schedule ? `住宿申請期間：${fmt(schedule.application_open_at)} ～ ${fmt(schedule.application_deadline)}` : "本學年度尚未公告作業期程。" };
}

function timeline({ app, team, result, schedule }: { app: Application | null; team: Team | null; result: MyResult | null; schedule: Schedule | null }) {
  const items: { title: string; desc: string; done?: boolean; cur?: boolean }[] = [];
  if (team) items.push({ title: "組隊", desc: `隊伍${team.team_status}（${team.members.length + 1} 人）`, done: team.team_status === "已成立", cur: team.team_status === "待成員確認" });
  items.push({ title: "送出住宿申請", desc: app ? fmt(app.submitted_at) : `${fmt(schedule?.application_deadline)} 截止`, done: !!app, cur: !app });
  items.push({ title: "申請審核", desc: app?.reviewed_at ? `${app.review_status}・${fmt(app.reviewed_at)}` : "等待宿舍管理員審核",
    done: app?.review_status === "核准", cur: app?.review_status === "待審核" });
  items.push({ title: "宿舍媒合", desc: result ? "結果已公布" : "申請截止並審核完成後執行", done: !!result, cur: app?.review_status === "核准" && !result });
  items.push({ title: "確認床位", desc: `${fmt(schedule?.allocation_confirm_deadline)} 截止`, done: !!result && result.allocation_status !== "待確認", cur: result?.allocation_status === "待確認" });
  items.push({ title: "填寫滿意度", desc: result?.satisfaction ? `已填寫：${result.satisfaction}` : "確認或放棄床位後即可填寫", done: !!result?.satisfaction, cur: !!result?.can_rate && !result.satisfaction });
  return items;
}

const Mini = ({ label, value }: { label: string; value: string }) => (
  <div style={{ background: "#f6f9fd", borderRadius: 12, padding: "12px 14px" }}>
    <div className="small muted">{label}</div><b style={{ fontSize: 14.5 }}>{value}</b>
  </div>
);
