// 前端唯一的 API 入口：帶 JWT、統一處理後端錯誤格式 {code, message, hint, details}
import type { Me } from "./types";

export type ApiError = { code: string; message: string; hint?: string | null; details?: Record<string, unknown> };

const TOKEN_KEY = "dorm_token";
const USER_KEY = "dorm_user";

/** 登入狀態：token 與目前使用者（角色、姓名來自後端 /api/me） */
export const auth = {
  token: () => localStorage.getItem(TOKEN_KEY),
  user: (): Me | null => {
    try { return JSON.parse(localStorage.getItem(USER_KEY) || "null"); } catch { return null; }
  },
  save: (token: string, me: Me) => { localStorage.setItem(TOKEN_KEY, token); localStorage.setItem(USER_KEY, JSON.stringify(me)); },
  clear: () => { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(USER_KEY); },
};

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(auth.token() ? { Authorization: `Bearer ${auth.token()}` } : {}),
        ...init.headers,
      },
    });
  } catch {
    throw { code: "NETWORK", message: "無法連線到伺服器", hint: "請確認後端服務已啟動後重新整理。" } as ApiError;
  }
  if (res.status === 401 && path !== "/auth/login") {
    auth.clear();
    window.location.href = "/login?expired=1";
  }
  const text = await res.text();
  let body: unknown = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = null; }
  if (!res.ok) {
    const b = body as Partial<ApiError> & { detail?: unknown } | null;
    if (b && b.code) throw b as ApiError;
    // FastAPI 的欄位格式錯誤（422）或其他非預期錯誤
    throw { code: `HTTP_${res.status}`, message: res.status === 422 ? "送出的資料格式不正確" : "伺服器發生錯誤，請稍後再試",
      details: b?.detail ? { detail: b.detail } : undefined } as ApiError;
  }
  return body as T;
}

const send = (method: string) => <T>(path: string, data?: unknown) =>
  api<T>(path, { method, body: data === undefined ? undefined : JSON.stringify(data) });
export const post = send("POST");
export const put = send("PUT");
export const patch = send("PATCH");

/** 組查詢字串，忽略空值 */
export const qs = (params: Record<string, string | number | null | undefined>) => {
  const p = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  return p.length ? `?${new URLSearchParams(p.map(([k, v]) => [k, String(v)]))}` : "";
};

/** 帳號密碼交給（模擬的）校內 Portal 驗證，成功後取得 token 與個人資料 */
export async function login(account: string, password: string): Promise<Me> {
  const r = await post<{ access_token: string }>("/auth/login", { account, password });
  localStorage.setItem(TOKEN_KEY, r.access_token);
  const me = await api<Me>("/me");
  auth.save(r.access_token, me);
  return me;
}
