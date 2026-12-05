// 依角色切換的外框：桌機側欄常駐、平板抽屜選單、手機（學生端）底部導覽列
// 使用者與角色來自登入時取得的 /api/me；未讀通知數、待審核件數即時向後端查詢
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, auth, qs } from "../api";
import type { Application, Notification, Role, Schedule } from "../types";
import { useYear, YearProvider } from "../year";
import { fmt, Icon, Modal } from "./ui";

type Item = { to: string; label: string; icon: string; short?: string; badgeKey?: "unread" | "pending" };
const NAV: Record<Role, { group: string; items: Item[] }[]> = {
  學生: [{
    group: "我的住宿", items: [
      { to: "/student/status", label: "申請進度", icon: "status", short: "進度" },
      { to: "/student/apply", label: "住宿申請", icon: "form", short: "申請" },
      { to: "/student/team", label: "組隊", icon: "team", short: "組隊" },
      { to: "/student/result", label: "分配結果", icon: "bed", short: "結果" },
      { to: "/student/notifications", label: "通知", icon: "bell", short: "通知", badgeKey: "unread" },
    ],
  }],
  宿舍管理員: [
    { group: "媒合作業", items: [
      { to: "/admin/applications", label: "申請審核", icon: "form", badgeKey: "pending" },
      { to: "/admin/matching", label: "正式媒合", icon: "sparkle" },
      { to: "/admin/allocations", label: "分配狀態", icon: "bed" },
    ] },
    { group: "宿舍與設定", items: [
      { to: "/admin/dorms", label: "宿舍與房床", icon: "building" },
      { to: "/admin/schedule", label: "作業期程", icon: "calendar" },
      { to: "/admin/logs", label: "操作紀錄", icon: "list" },
      { to: "/admin/stats", label: "滿意度統計", icon: "chart" },
    ] },
  ],
  開發者: [{
    group: "演算法", items: [
      { to: "/dev/versions", label: "演算法版本", icon: "code" },
      { to: "/dev/test-runs", label: "測試媒合", icon: "play" },
      { to: "/dev/batches", label: "執行紀錄", icon: "list" },
      { to: "/dev/stats", label: "滿意度統計", icon: "chart" },
    ],
  }],
};
const PORTAL: Record<Role, string> = { 學生: "學生端", 宿舍管理員: "管理員後台", 開發者: "開發者控制台" };
// 路徑前綴 → 允許的角色（避免用錯角色開啟其他後台頁面）
const AREA: [string, Role][] = [["/student", "學生"], ["/admin", "宿舍管理員"], ["/dev", "開發者"]];

/** 依期程判斷目前階段（顯示用） */
export function phaseOf(s: Schedule | null, now = Date.now()) {
  if (!s) return "尚未設定期程";
  const t = (x: string) => +new Date(x);
  if (now < t(s.application_open_at)) return "申請尚未開放";
  if (now <= t(s.application_deadline)) return "住宿申請期間";
  if (now <= t(s.allocation_confirm_deadline)) return "審核／媒合／床位確認";
  return "本學年度作業已結束";
}

export default function Layout() {
  return <YearProvider><Shell /></YearProvider>;
}

function Shell() {
  const user = auth.user();
  const role = user?.role ?? null;
  const nav = useNavigate();
  const loc = useLocation();
  const [open, setOpen] = useState(false);
  const [badges, setBadges] = useState<{ unread?: number; pending?: number }>({});
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const [newYear, setNewYear] = useState<number | null>(null);
  const Y = useYear();

  useEffect(() => { if (!role || !auth.token()) nav("/login", { replace: true }); }, [role, nav]);
  useEffect(() => setOpen(false), [loc.pathname]);
  useEffect(() => {   // 管理員看選定年度的期程；其他角色看當學年度
    if (!role) return;
    const path = role === "宿舍管理員" ? `/admin/schedule${qs({ year: Y.year })}` : "/meta/schedule";
    api<Schedule | null>(path).then(setSchedule).catch(() => setSchedule(null));
  }, [role, Y.year, loc.pathname]);
  useEffect(() => {   // 換頁時更新徽章數字
    if (role === "學生") {
      api<Notification[]>("/notifications").then((l) => setBadges({ unread: l.filter((n) => !n.is_read).length })).catch(() => {});
    } else if (role === "宿舍管理員") {
      api<Application[]>("/admin/applications?status=待審核").then((l) => setBadges({ pending: l.length })).catch(() => {});
    }
  }, [role, loc.pathname]);

  if (!role || !user) return null;
  const area = AREA.find(([p]) => loc.pathname.startsWith(p));
  if (area && area[1] !== role) {
    return (
      <div className="card empty" style={{ margin: 40 }}>
        <div className="em-icon"><Icon name="shield" size={28} /></div>
        此頁面需要「{area[1]}」身分。<div style={{ marginTop: 14 }}>
          <button className="btn btn-primary" onClick={() => { auth.clear(); nav("/login"); }}>切換帳號</button>
        </div>
      </div>
    );
  }

  const groups = NAV[role];
  const all = groups.flatMap((g) => g.items);
  const current = all.find((i) => loc.pathname.startsWith(i.to));
  const sub = role === "學生" ? `${user.user_id}・${user.department ?? ""}${user.year_level ?? ""}` : `${role}・${user.user_id}`;
  const badge = (i: Item) => (i.badgeKey ? badges[i.badgeKey] : undefined);
  const logout = () => { auth.clear(); nav("/login"); };

  return (
    <div className={`shell ${role === "學生" ? "student" : ""} ${open ? "nav-open" : ""}`}>
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Icon name="home" size={20} stroke={2.2} /></div>
          <div className="brand-name">校園宿舍適性配對與室友媒合系統<small>{PORTAL[role]}</small></div>
        </div>
        {groups.map((g) => (
          <div key={g.group}>
            <div className="nav-group">{g.group}</div>
            {g.items.map((i) => (
              <NavLink key={i.to} to={i.to} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
                <Icon name={i.icon} />{i.label}
                {badge(i) ? <span className="dot">{badge(i)}</span> : null}
              </NavLink>
            ))}
          </div>
        ))}
        {role === "宿舍管理員" ? (
          <div className="sidebar-foot">
            <div className="row" style={{ gap: 8, marginBottom: 6, flexWrap: "nowrap" }}>
              <Icon name="calendar" size={16} />
              <select className="year-select" value={Y.year} onChange={(e) => Y.setYear(+e.target.value)} aria-label="切換學年度">
                {Y.years.map((y) => (
                  <option key={y.academic_year} value={y.academic_year}>
                    {y.academic_year} 學年度{y.is_current ? "（本年度）" : y.is_past ? "（過去）" : "（未來）"}
                  </option>
                ))}
              </select>
            </div>
            {Y.isPast ? "過去年度・僅供查詢" : Y.isFuture ? "未來年度・可先設定期程" : `目前階段：${phaseOf(schedule)}`}
            <button className="year-add" onClick={() => setNewYear(Math.max(...Y.years.map((y) => y.academic_year)) + 1)}>
              <Icon name="plus" size={14} />新建未來年度
            </button>
          </div>
        ) : (
          <div className="sidebar-foot">
            <div className="row" style={{ gap: 8, marginBottom: 6 }}><Icon name="calendar" size={16} /><b>{user.academic_year} 學年度</b></div>
            {role === "學生" ? `申請截止：${fmt(schedule?.application_deadline)}` : `目前階段：${phaseOf(schedule)}`}
          </div>
        )}
      </aside>
      <div className="scrim" onClick={() => setOpen(false)} />

      <div className="main">
        <header className="topbar">
          <button className="menu-btn" onClick={() => setOpen(true)} aria-label="開啟選單"><Icon name="menu" /></button>
          <h1>{current?.label ?? PORTAL[role]}</h1>
          <div className="spacer" />
          {role === "學生" && (
            <button className="icon-btn hide-m" onClick={() => nav("/student/notifications")} aria-label="通知">
              <Icon name="bell" />{badges.unread ? <span className="badge-dot" /> : null}
            </button>
          )}
          <button className="user-chip" onClick={logout} title="登出">
            <span className="avatar">{user.name[0]}</span>
            <span className="meta"><b>{user.name}</b><br /><small>{sub}</small></span>
            <span className="muted hide-m" style={{ display: "grid" }}><Icon name="logout" size={18} /></span>
          </button>
        </header>
        <main className="content"><Outlet /></main>
      </div>

      {newYear !== null && (
        <Modal title="新建未來年度" onClose={() => setNewYear(null)}
          actions={<>
            <button className="btn btn-ghost" onClick={() => setNewYear(null)}>取消</button>
            <button className="btn btn-primary" disabled={newYear <= Y.current || Y.years.some((y) => y.academic_year === newYear)}
              onClick={() => { Y.addYear(newYear); setNewYear(null); nav("/admin/schedule"); }}>建立並設定期程</button>
          </>}>
          建立後會切換到該年度的「作業期程」，儲存期程後年度即正式建立。
          <div className="field" style={{ marginTop: 14 }}>
            <label>學年度（須晚於 {Y.current}）</label>
            <input className="input" type="number" value={newYear} onChange={(e) => setNewYear(+e.target.value)} />
          </div>
          {Y.years.some((y) => y.academic_year === newYear) && <p className="small" style={{ marginTop: 8, color: "var(--red)" }}>此學年度已存在，請直接從左下角切換。</p>}
        </Modal>
      )}

      {role === "學生" && (
        <nav className="bottom-nav">
          {all.map((i) => (
            <NavLink key={i.to} to={i.to} className={({ isActive }) => (isActive ? "active" : "")}>
              <Icon name={i.icon} size={22} />{i.short}
              {badge(i) ? <span className="dot" /> : null}
            </NavLink>
          ))}
        </nav>
      )}
    </div>
  );
}
