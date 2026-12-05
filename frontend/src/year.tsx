// 管理員後台的「學年度」切換：左下角選年度，各管理頁依選定年度查詢。
// 過去年度僅供查詢；未來年度可先設定作業期程（儲存期程後即成為正式存在的年度）。
// 學生端與開發者端固定為當學年度。
import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, auth } from "./api";

export type YearInfo = { academic_year: number; is_current: boolean; is_past: boolean; has_schedule: boolean; published: boolean };

type Ctx = {
  year: number; current: number; years: YearInfo[];
  isCurrent: boolean; isPast: boolean; isFuture: boolean;
  setYear: (y: number) => void; addYear: (y: number) => void; reloadYears: () => void;
};

const KEY = "dorm_admin_year";
const YearCtx = createContext<Ctx | null>(null);

export function YearProvider({ children }: { children: ReactNode }) {
  const me = auth.user();
  const current = me?.academic_year ?? 115;
  const isAdmin = me?.role === "宿舍管理員";
  const [year, setYearState] = useState<number>(() => (isAdmin ? Number(localStorage.getItem(KEY)) || current : current));
  const [known, setKnown] = useState<YearInfo[]>([]);
  const [extra, setExtra] = useState<number[]>([]);   // 新建但尚未設定期程的年度（只存在畫面上）

  const reloadYears = useCallback(() => {
    if (isAdmin) api<YearInfo[]>("/admin/years").then(setKnown).catch(() => {});
  }, [isAdmin]);
  useEffect(reloadYears, [reloadYears]);

  const years = useMemo(() => {
    const list = [...known];
    for (const y of [...extra, current]) {
      if (!list.some((k) => k.academic_year === y)) {
        list.push({ academic_year: y, is_current: y === current, is_past: y < current, has_schedule: false, published: false });
      }
    }
    return list.sort((a, b) => b.academic_year - a.academic_year);
  }, [known, extra, current]);

  const setYear = useCallback((y: number) => {
    setYearState(y);
    if (isAdmin) localStorage.setItem(KEY, String(y));
  }, [isAdmin]);
  const addYear = useCallback((y: number) => { setExtra((e) => (e.includes(y) ? e : [...e, y])); setYear(y); }, [setYear]);

  const value: Ctx = {
    year: isAdmin ? year : current, current, years, setYear, addYear, reloadYears,
    isCurrent: !isAdmin || year === current, isPast: isAdmin && year < current, isFuture: isAdmin && year > current,
  };
  return <YearCtx.Provider value={value}>{children}</YearCtx.Provider>;
}

export function useYear(): Ctx {
  const c = useContext(YearCtx);
  if (!c) throw new Error("useYear 必須在 YearProvider 內使用");
  return c;
}

/** 非當學年度時，頁面上方的提示文字 */
export const yearNote = (y: { year: number; isPast: boolean; isFuture: boolean }) =>
  y.isPast ? `${y.year} 學年度為過去年度，資料僅供查詢，不能修改。`
    : y.isFuture ? `${y.year} 學年度為未來年度，可先設定作業期程；申請、審核與媒合要等該學年度開始後才會進行。` : null;
