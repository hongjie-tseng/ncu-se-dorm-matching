// 6.1 宿舍資料維護 / 6.2 房間與床位維護
// 串接：GET/PATCH /admin/dormitories、POST /admin/dormitories/{id}/rooms、PATCH /admin/rooms/{id}?status=、GET /admin/bed-usage
//       GET /admin/dormitories/{id}/rooms
// 規則：男、女生宿舍各需至少 3 棟啟用（後端 MIN_ACTIVE_DORMS_PER_GENDER）→ 只剩 3 棟時不能停用
//       房間有學生入住（已公布、未放棄）時不能改為維修／停用（後端 ROOM_OCCUPIED）
// 房間的床位色塊：深色 = 已入住、白色 = 空床（依選定學年度已公布的分配結果）
import { useMemo, useState } from "react";
import { ApiError, patch, post, qs } from "../../api";
import { HBars } from "../../components/report";
import { Callout, Drawer, ErrorBox, Icon, Loading, Modal, PageHead, useToast } from "../../components/ui";
import { dormHue } from "../../constants";
import { useApi } from "../../hooks";
import type { BedUsage, Dorm, Room } from "../../types";
import { useYear, yearNote } from "../../year";

const MIN_ACTIVE = 3;
const STATUS_STYLE: Record<string, { bg: string; fg: string; bd: string }> = {
  可用: { bg: "#fff", fg: "var(--ink)", bd: "var(--line)" },
  維修: { bg: "var(--amber-50)", fg: "#b45309", bd: "#fcd9a0" },
  停用: { bg: "#eef2f7", fg: "var(--ink-3)", bd: "#dde5ef" },
};

export default function DormsPage() {
  const Y = useYear();
  const dormsQ = useApi<Dorm[]>("/admin/dormitories");
  const usageQ = useApi<BedUsage[]>(`/admin/bed-usage${qs({ year: Y.year })}`);
  const reload = () => { dormsQ.reload(); usageQ.reload(); };
  if (!dormsQ.data || !usageQ.data) return <Loading error={dormsQ.error ?? usageQ.error} onRetry={reload} />;
  return <DormsView dorms={dormsQ.data} usage={usageQ.data} reload={reload} year={Y.year} readOnly={!Y.isCurrent} note={yearNote(Y)} />;
}

function DormsView({ dorms, usage, reload, year, readOnly, note }: {
  dorms: Dorm[]; usage: BedUsage[]; reload: () => void; year: number; readOnly: boolean; note: string | null;
}) {
  const [gender, setGender] = useState<"女" | "男">("男");
  const [dormId, setDormId] = useState<number | undefined>(dorms.find((d) => d.gender_policy === "男")?.dormitory_id ?? dorms[0]?.dormitory_id);
  const roomsQ = useApi<Room[]>(dormId ? `/admin/dormitories/${dormId}/rooms${qs({ year })}` : null);
  const rooms = roomsQ.data ?? [];
  const [floor, setFloor] = useState<number | null>(1);
  const [cap, setCap] = useState(0);
  const [editDorm, setEditDorm] = useState<Dorm | null>(null);
  const [room, setRoom] = useState<Room | null>(null);
  const [adding, setAdding] = useState(false);
  const [newRoom, setNewRoom] = useState({ room_number: "", capacity: 4 as 1 | 2 | 4 });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const toast = useToast();

  const list = dorms.filter((d) => d.gender_policy === gender);
  const dorm = dorms.find((d) => d.dormitory_id === dormId);
  const activeCount = list.filter((d) => d.dormitory_status === "啟用").length;
  const dormRooms = rooms;
  const floors = useMemo(() => [...new Set(rooms.map((r) => r.floor))].sort((a, b) => (a ?? 99) - (b ?? 99)), [rooms]);
  const shown = dormRooms.filter((r) => r.floor === floor && (!cap || r.capacity === cap));
  const sum = useMemo(() => {
    const ok = dormRooms.filter((r) => r.room_status === "可用");
    return { rooms: dormRooms.length, beds: ok.reduce((s, r) => s + r.capacity, 0), off: dormRooms.length - ok.length };
  }, [dormRooms]);

  const pickGender = (g: "女" | "男") => { setGender(g); setDormId(dorms.find((d) => d.gender_policy === g)?.dormitory_id); setFloor(1); };
  const act = async (fn: () => Promise<unknown>, msg: string, after?: () => void) => {
    setBusy(true); setError(null);
    try { await fn(); toast(msg); after?.(); roomsQ.reload(); reload(); }
    catch (e) { setError(e as ApiError); }
    finally { setBusy(false); }
  };
  const setRoomStatus = (s: string) =>
    act(() => patch(`/admin/rooms/${room!.room_id}${qs({ status: s })}`), `${room!.room_number} 已設為「${s}」`, () => setRoom(null));
  if (!dorm) return <div className="card empty">尚未建立宿舍資料</div>;

  return (
    <>
      <PageHead title="宿舍與房床" desc="維護宿舍、房間與床位資料；媒合只會使用「啟用」宿舍中「可用」的房間"
        right={<div className="tabs">
          {(["男", "女"] as const).map((g) => <button key={g} className={`tab ${gender === g ? "on" : ""}`} onClick={() => pickGender(g)}>{g}生宿舍</button>)}
        </div>} />
      {error && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}
      {note && <div className="year-banner"><Callout kind="warn">{note}床位色塊顯示該學年度的分配結果。</Callout></div>}

      <div className="grid c3">
        {list.map((d) => {
          const u = usage.find((b) => b.dormitory_id === d.dormitory_id) ?? { allocated_beds: 0, total_beds: 0 };
          const hue = dormHue(d.dormitory_id);
          return (
            <button key={d.dormitory_id} className={`dorm-card ${dormId === d.dormitory_id ? "on" : ""}`} onClick={() => { setDormId(d.dormitory_id); setFloor(1); }}>
              <div className="dorm-cover" style={{ background: `linear-gradient(135deg, ${hue[0]}, ${hue[1]})`, height: 76 }}>
                <span className="rank-badge" style={{ color: d.dormitory_status === "啟用" ? "var(--green)" : "var(--ink-3)" }}>● {d.dormitory_status}</span>
              </div>
              <div className="dorm-info">
                <div className="row between"><b>{d.dormitory_name}</b><span className="small muted">{d.total_floors} 層樓</span></div>
                <div className="small muted" style={{ margin: "2px 0 10px" }}>{d.description || "—"}</div>
                <HBars rows={[{ label: "床位使用", value: u.allocated_beds, max: u.total_beds, tip: `已分配 ${u.allocated_beds} / 可用 ${u.total_beds} 床（以已公布結果計）` }]} />
              </div>
            </button>
          );
        })}
      </div>

      <div className="card" style={{ marginTop: 18 }}>
        <div className="row between" style={{ marginBottom: 16 }}>
          <div>
            <div className="card-title" style={{ margin: 0 }}>{dorm.dormitory_name}・房間 <span className="sub">共 {sum.rooms} 間、可用床位 {sum.beds} 床、維修／停用 {sum.off} 間</span></div>
          </div>
          <div className="row">
            <button className="btn btn-ghost btn-sm" disabled={readOnly} onClick={() => setEditDorm(dorm)}><Icon name="cog" size={16} />宿舍資料</button>
            <button className="btn btn-primary btn-sm" disabled={readOnly} onClick={() => { setNewRoom({ room_number: "", capacity: 4 }); setAdding(true); }}><Icon name="plus" size={16} />新增房間</button>
          </div>
        </div>
        <div className="row between" style={{ marginBottom: 16 }}>
          <div className="chips">
            {floors.map((f) => (
              <button key={f ?? "x"} className={`chip ${floor === f ? "on" : ""}`} style={{ height: 34, minWidth: 48, justifyContent: "center" }} onClick={() => setFloor(f)}>{f === null ? "其他" : `${f}F`}</button>
            ))}
          </div>
          <select className="select" style={{ width: "auto" }} value={cap} onChange={(e) => setCap(+e.target.value)} aria-label="房型">
            <option value={0}>房型：全部</option><option value={4}>4 人房</option><option value={2}>2 人房</option><option value={1}>1 人房</option>
          </select>
        </div>
        {roomsQ.loading && rooms.length === 0 && <div className="small muted">載入房間中…</div>}
        {!roomsQ.loading && shown.length === 0 && <div className="small muted">此樓層沒有符合條件的房間</div>}
        <div className="room-grid">
          {shown.map((r) => {
            const s = STATUS_STYLE[r.room_status] ?? STATUS_STYLE["停用"];
            return (
              <button key={r.room_id} className="room-tile" style={{ background: s.bg, color: s.fg, borderColor: s.bd }} onClick={() => setRoom(r)}>
                <b>{r.room_number}</b>
                <span className="beds" title={`入住 ${r.occupied} / ${r.capacity} 床`}>{Array.from({ length: r.capacity }).map((_, i) => <i key={i} className={i < r.occupied ? "on" : ""} />)}</span>
                <span className="small">{r.capacity} 人房{r.room_status !== "可用" && `・${r.room_status}`}</span>
              </button>
            );
          })}
        </div>
        <div className="row small muted" style={{ marginTop: 14, gap: 16 }}>
          {Object.entries(STATUS_STYLE).map(([k, s]) => <span key={k} className="row" style={{ gap: 6 }}><span style={{ width: 14, height: 14, borderRadius: 4, background: s.bg, border: `1.5px solid ${s.bd}` }} />{k}</span>)}
          <span className="row" style={{ gap: 6, marginLeft: 8 }}><span style={{ width: 16, height: 8, borderRadius: 3, background: "var(--primary)" }} />已入住</span>
          <span className="row" style={{ gap: 6 }}><span style={{ width: 16, height: 8, borderRadius: 3, background: "#fff", border: "1px solid var(--primary-100)" }} />空床</span>
        </div>
      </div>

      {room && (
        <Modal title={`${dorm.dormitory_name} ${room.room_number}`} onClose={() => setRoom(null)}
          actions={<button className="btn btn-ghost" onClick={() => setRoom(null)}>關閉</button>}>
          {room.capacity} 人房・{room.floor ?? "—"} 樓・床號 1～{room.capacity}・入住 <b>{room.occupied}</b> 人。目前狀態：<b>{room.room_status}</b>
          {!readOnly && (
            <div className="chips" style={{ marginTop: 14 }}>
              {["可用", "維修", "停用"].map((s) => {
                const blocked = s !== "可用" && room.occupied > 0;
                return (
                  <button key={s} className={`chip ${room.room_status === s ? "on" : ""}`} disabled={busy || room.room_status === s || blocked}
                    style={blocked ? { opacity: .45, cursor: "not-allowed" } : undefined} title={blocked ? "房內有學生入住，不能改為維修或停用" : undefined}
                    onClick={() => setRoomStatus(s)}>{s}</button>
                );
              })}
            </div>
          )}
          {room.occupied > 0 && !readOnly
            ? <div style={{ marginTop: 12 }}><Callout kind="warn">房內目前有 {room.occupied} 位學生，不能改為維修或停用。</Callout></div>
            : <p className="small" style={{ marginTop: 12 }}>只有「可用」的房間會列入正式媒合；變更狀態不影響已公布的分配結果。</p>}
        </Modal>
      )}

      {adding && (
        <Modal title={`新增房間到 ${dorm.dormitory_name}`} onClose={() => setAdding(false)}
          actions={<>
            <button className="btn btn-ghost" onClick={() => setAdding(false)}>取消</button>
            <button className="btn btn-primary" disabled={!newRoom.room_number.trim() || busy} onClick={() =>
              act(() => post(`/admin/dormitories/${dorm.dormitory_id}/rooms`, { room_number: newRoom.room_number.trim(), capacity: newRoom.capacity, room_status: "可用" }),
                `已新增 ${newRoom.room_number}，並自動建立 ${newRoom.capacity} 張床`, () => setAdding(false))}>新增</button>
          </>}>
          <div className="stack" style={{ marginTop: 8 }}>
            <div className="field"><label>房號（5 字內）</label>
              <input className="input" maxLength={5} value={newRoom.room_number} placeholder={`例如 ${floor ?? 1}09`} onChange={(e) => setNewRoom({ ...newRoom, room_number: e.target.value })} /></div>
            <div className="field"><label>房型</label>
              <div className="chips">{([4, 2, 1] as const).map((c) => <button key={c} className={`chip ${newRoom.capacity === c ? "on" : ""}`} onClick={() => setNewRoom({ ...newRoom, capacity: c })}>{c} 人房</button>)}</div></div>
            <span className="small">房號請用「樓層＋兩碼」，例如 309 代表 3 樓，系統會依房號判斷樓層。</span>
          </div>
        </Modal>
      )}

      {editDorm && (
        <DormEditor d={editDorm} canDisable={activeCount > MIN_ACTIVE} onClose={() => setEditDorm(null)}
          onSave={(d) => act(() => patch(`/admin/dormitories/${d.dormitory_id}`, {
            dormitory_name: d.dormitory_name, total_floors: d.total_floors, description: d.description || null, dormitory_status: d.dormitory_status,
          }), "宿舍資料已更新", () => setEditDorm(null))} />
      )}
    </>
  );
}

function DormEditor({ d, canDisable, onClose, onSave }: { d: Dorm; canDisable: boolean; onClose: () => void; onSave: (d: Dorm) => void }) {
  const [f, setF] = useState(d);
  return (
    <Drawer title={`編輯 ${d.dormitory_name}`} onClose={onClose}
      footer={<><button className="btn btn-ghost" onClick={onClose}>取消</button><button className="btn btn-primary" onClick={() => onSave(f)}>儲存</button></>}>
      <div className="stack" style={{ gap: 16 }}>
        <div className="field"><label>宿舍名稱（10 字內）</label><input className="input" maxLength={10} value={f.dormitory_name} onChange={(e) => setF({ ...f, dormitory_name: e.target.value })} /></div>
        <div className="field"><label>性別</label><input className="input" value={`${f.gender_policy}生宿舍`} disabled /><span className="small muted">建立後不可修改</span></div>
        <div className="field"><label>樓層數</label><input className="input" type="number" min={1} value={f.total_floors} onChange={(e) => setF({ ...f, total_floors: Math.max(1, +e.target.value) })} /></div>
        <div className="field"><label>說明（50 字內）</label><input className="input" maxLength={50} value={f.description ?? ""} onChange={(e) => setF({ ...f, description: e.target.value })} /></div>
        <div className="field"><label>狀態</label>
          <div className="chips">
            {["啟用", "停用"].map((s) => (
              <button key={s} className={`chip ${f.dormitory_status === s ? "on" : ""}`} disabled={s === "停用" && !canDisable && d.dormitory_status === "啟用"}
                style={s === "停用" && !canDisable ? { opacity: .45, cursor: "not-allowed" } : undefined}
                onClick={() => setF({ ...f, dormitory_status: s })}>{s}</button>
            ))}
          </div>
        </div>
        {!canDisable && <Callout kind="info">{d.gender_policy}生宿舍至少須有 {MIN_ACTIVE} 棟啟用，學生才能排滿三個志願，因此目前無法停用。</Callout>}
      </div>
    </Drawer>
  );
}
