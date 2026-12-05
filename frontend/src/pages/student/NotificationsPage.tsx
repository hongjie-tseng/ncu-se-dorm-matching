// 5.1 系統通知
// 串接：GET /notifications、POST /notifications/{id}/read
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { post } from "../../api";
import { fmt, Icon, Loading, PageHead, useToast } from "../../components/ui";
import { useApi } from "../../hooks";
import type { Notification } from "../../types";

// 通知類型對應後端 NotificationService 的事件
const TEAM = { icon: "team", bg: "var(--primary-50)", fg: "var(--primary)" };
const TYPE_STYLE: Record<string, { icon: string; bg: string; fg: string }> = {
  結果公布: { icon: "bed", bg: "var(--accent-50)", fg: "var(--accent)" },
  審核結果: { icon: "shield", bg: "var(--green-50)", fg: "var(--green)" },
  組隊邀請: TEAM, 成員回覆: TEAM, 隊伍成立: TEAM, 隊伍作廢: TEAM,
  住宿申請送出: { icon: "form", bg: "var(--primary-50)", fg: "var(--primary)" },
  提醒提出申請: { icon: "form", bg: "var(--amber-50)", fg: "#b45309" },
  期限提醒: { icon: "clock", bg: "var(--amber-50)", fg: "#b45309" },
  系統公告: { icon: "info", bg: "var(--teal-50)", fg: "var(--teal)" },
};

/** 申請遭駁回且仍可重新申請時，按鈕直接寫「前往重新申請」 */
const linkLabel = (n: Notification) =>
  n.notification_type === "審核結果" && n.title.includes("駁回") && n.link_url === "/student/apply" ? "前往重新申請" : "前往查看";

export default function NotificationsPage() {
  const { data, error, reload } = useApi<Notification[]>("/notifications");
  if (!data) return <Loading error={error} onRetry={reload} />;
  return <NotificationList initial={data} />;
}

function NotificationList({ initial }: { initial: Notification[] }) {
  const [list, setList] = useState(initial);
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const nav = useNavigate();
  const toast = useToast();
  const unread = list.filter((n) => !n.is_read).length;
  const shown = filter === "all" ? list : list.filter((n) => !n.is_read);

  const read = (id: number) => {
    if (list.find((n) => n.notification_id === id)?.is_read) return;
    setList((l) => l.map((n) => (n.notification_id === id ? { ...n, is_read: true } : n)));
    post(`/notifications/${id}/read`).catch(() => {});
  };
  const readAll = async () => {
    const ids = list.filter((n) => !n.is_read).map((n) => n.notification_id);
    setList(list.map((n) => ({ ...n, is_read: true })));
    await Promise.all(ids.map((id) => post(`/notifications/${id}/read`).catch(() => {})));
    toast("已全部標為已讀");
  };

  return (
    <>
      <PageHead title="通知" desc={unread ? `你有 ${unread} 則未讀通知` : "全部通知都已讀取"}
        right={<>
          <div className="tabs">
            <button className={`tab ${filter === "all" ? "on" : ""}`} onClick={() => setFilter("all")}>全部</button>
            <button className={`tab ${filter === "unread" ? "on" : ""}`} onClick={() => setFilter("unread")}>未讀{unread > 0 && <span className="count">{unread}</span>}</button>
          </div>
          <button className="btn btn-ghost btn-sm" disabled={!unread} onClick={readAll}>
            <Icon name="check" size={16} />全部已讀
          </button>
        </>} />

      <div className="card" style={{ paddingTop: 6, paddingBottom: 6 }}>
        {shown.length === 0 && <div className="empty"><div className="em-icon"><Icon name="bell" size={28} /></div>{filter === "all" ? "目前沒有通知" : "沒有未讀通知"}</div>}
        {shown.map((n) => {
          const s = TYPE_STYLE[n.notification_type] ?? TYPE_STYLE["系統公告"];
          return (
            <div key={n.notification_id} className={`noti ${n.is_read ? "" : "unread"}`} onClick={() => read(n.notification_id)}>
              <span className="ni" style={{ background: s.bg, color: s.fg }}><Icon name={s.icon} /></span>
              <div className="nb">
                <div className="row between" style={{ flexWrap: "nowrap" }}>
                  <span className="nt" style={{ fontSize: 15 }}>{n.title}</span>
                  <span className="small muted" style={{ flexShrink: 0 }}>{fmt(n.created_at)}</span>
                </div>
                <div className="nc">{n.content}</div>
                <div className="row" style={{ marginTop: 8 }}>
                  <span className="tag gray">{n.notification_type}</span>
                  {n.link_url && (
                    <button className="btn btn-ghost btn-sm" onClick={(e) => { e.stopPropagation(); read(n.notification_id); nav(n.link_url!); }}>
                      {linkLabel(n)}<Icon name="arrowR" size={15} />
                    </button>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </>
  );
}
