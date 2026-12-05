// 共用小元件：圖示、狀態標籤、彈窗、抽屜、Toast
import { createContext, ReactNode, useCallback, useContext, useState } from "react";
import type { ApiError } from "../api";

// ---------------- 圖示（線條風格，stroke 繼承文字顏色）
const P: Record<string, ReactNode> = {
  home: <path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" />,
  form: <><rect x="5" y="3" width="14" height="18" rx="2" /><path d="M9 8h6M9 12h6M9 16h4" /></>,
  team: <><circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5" /><circle cx="17" cy="9" r="2.5" /><path d="M16 14.6c2.8.2 5 2.2 5 5.4" /></>,
  status: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  bed: <><path d="M3 18V7M3 14h18v4M21 14v-2a3 3 0 0 0-3-3h-7v5" /><circle cx="7" cy="11" r="2" /></>,
  bell: <><path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15z" /><path d="M10 20.5a2 2 0 0 0 4 0" /></>,
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  x: <path d="M6 6l12 12M18 6 6 18" />,
  plus: <path d="M12 5v14M5 12h14" />,
  arrowR: <path d="M5 12h14m-5-5 5 5-5 5" />,
  arrowL: <path d="M19 12H5m5-5-5 5 5 5" />,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  search: <><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4.2-4.2" /></>,
  shield: <><path d="M12 3 4.5 6v6c0 4.5 3.2 7.8 7.5 9 4.3-1.2 7.5-4.5 7.5-9V6z" /><path d="m9 12 2 2 4-4" /></>,
  building: <><path d="M4 21V5a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v16M15 9h4a1 1 0 0 1 1 1v11" /><path d="M8 8h3M8 12h3M8 16h3M3 21h18" /></>,
  heart: <path d="M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.4 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10z" />,
  moon: <path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z" />,
  sparkle: <path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6" />,
  info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></>,
  warn: <><path d="M12 3.5 2.5 20h19z" /><path d="M12 10v4M12 17h.01" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5h4" /></>,
  logout: <><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3" /><path d="M10 8l-4 4 4 4M6 12h10" /></>,
  play: <path d="M7 5v14l12-7z" />,
  send: <path d="M21 3 10 14M21 3l-7 18-4-7-7-4z" />,
  trash: <><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" /></>,
  list: <path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01" />,
  chart: <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />,
  cog: <><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" /></>,
  code: <path d="m8 7-5 5 5 5M16 7l5 5-5 5M14 4l-4 16" />,
  refresh: <path d="M20 11a8 8 0 0 0-14.9-3.5M4 4v4h4M4 13a8 8 0 0 0 14.9 3.5M20 20v-4h-4" />,
  mail: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m3 7 9 6 9-6" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7" /></>,
  key: <><circle cx="8" cy="15" r="4" /><path d="m11 12 9-9M17 6l3 3" /></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></>,
};

export function Icon({ name, size = 20, stroke = 1.8 }: { name: keyof typeof P | string; size?: number; stroke?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={stroke}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {P[name]}
    </svg>
  );
}

// ---------------- 狀態標籤：所有狀態值的顏色集中對照（值沿用後端 enums.py）
const STATUS_COLOR: Record<string, string> = {
  待審核: "amber", 核准: "green", 駁回: "red",
  待成員確認: "amber", 已成立: "green", 已取消: "gray",
  待確認: "amber", 同意: "green", 不同意: "red",
  已確認: "green", 已放棄: "gray",
  待執行: "gray", 執行中: "purple", 待公布: "coral", 已公布: "green", 已作廢: "gray", 失敗: "red", 目前: "purple",
  個人: "teal", 組隊: "purple",
};
export function StatusTag({ s }: { s: string }) {
  return <span className={`tag ${STATUS_COLOR[s] ?? "gray"}`}>{s}</span>;
}

// ---------------- 彈窗
export function Modal({ title, children, onClose, actions }: {
  title: string; children: ReactNode; onClose: () => void; actions: ReactNode;
}) {
  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal onClick={(e) => e.stopPropagation()}>
        <h3>{title}</h3>
        <div className="muted" style={{ fontSize: 14, lineHeight: 1.7 }}>{children}</div>
        <div className="actions">{actions}</div>
      </div>
    </div>
  );
}

export function Drawer({ title, children, onClose, footer }: {
  title: ReactNode; children: ReactNode; onClose: () => void; footer?: ReactNode;
}) {
  return (
    <>
      <div className="drawer-bg" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal>
        <div className="drawer-head">
          <h3 style={{ fontSize: 17 }}>{title}</h3>
          <button className="icon-btn" onClick={onClose} aria-label="關閉"><Icon name="x" /></button>
        </div>
        <div className="drawer-body">{children}</div>
        {footer && <div className="drawer-foot">{footer}</div>}
      </aside>
    </>
  );
}

// ---------------- Toast
type T = { id: number; msg: string; kind: "ok" | "warn" };
const ToastCtx = createContext<(msg: string, kind?: "ok" | "warn") => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [list, setList] = useState<T[]>([]);
  const push = useCallback((msg: string, kind: "ok" | "warn" = "ok") => {
    const id = Date.now() + Math.random();
    setList((l) => [...l, { id, msg, kind }]);
    setTimeout(() => setList((l) => l.filter((t) => t.id !== id)), 2600);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts">
        {list.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}><Icon name={t.kind === "ok" ? "check" : "warn"} size={18} />{t.msg}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export function PageHead({ title, desc, right }: { title: string; desc?: string; right?: ReactNode }) {
  return (
    <div className="page-head">
      <div><h2>{title}</h2>{desc && <p>{desc}</p>}</div>
      {right && <div className="row">{right}</div>}
    </div>
  );
}

export function Callout({ kind = "info", children }: { kind?: "info" | "warn" | "ok" | "err"; children: ReactNode }) {
  const icon = { info: "info", warn: "warn", ok: "check", err: "warn" }[kind];
  return <div className={`callout ${kind}`}><Icon name={icon} size={18} /><div>{children}</div></div>;
}

export const fmt = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("zh-TW", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }) : "—";

/** 後端錯誤：顯示 message、hint，以及 details 裡的問題清單或欄位錯誤 */
export function ErrorBox({ e, kind = "err" }: { e: ApiError | null; kind?: "err" | "warn" }) {
  if (!e) return null;
  const d = e.details ?? {};
  const problems = Array.isArray(d.problems) ? (d.problems as string[]) : null;
  const fields = !problems ? Object.entries(d).filter(([k, v]) => k !== "detail" && typeof v === "string") : [];
  return (
    <Callout kind={kind}>
      <b>{e.message}</b>
      {e.hint && <div>{e.hint}</div>}
      {problems && <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
      {fields.length > 0 && (
        <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
          {fields.map(([k, v]) => <li key={k}>{/^\d{9}$/.test(k) ? `${k}：` : ""}{v as string}</li>)}
        </ul>
      )}
    </Callout>
  );
}

/** 載入中／載入失敗的統一畫面 */
export function Loading({ error, onRetry }: { error?: ApiError | null; onRetry?: () => void }) {
  if (error) {
    return (
      <div className="card">
        <ErrorBox e={error} />
        {onRetry && <button className="btn btn-ghost btn-sm" style={{ marginTop: 12 }} onClick={onRetry}><Icon name="refresh" size={16} />重試</button>}
      </div>
    );
  }
  return <div className="card empty"><span className="spin" style={{ display: "inline-grid" }}><Icon name="refresh" size={28} /></span><div style={{ marginTop: 10 }}>載入中…</div></div>;
}

export const pct = (v: number | null | undefined, digits = 1) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(digits)}%`);
