// 前端單元測試：重邏輯、輕 UI（API 錯誤處理、查詢字串、格式化、期程階段判斷、畫面常數）
// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, auth, login, qs } from "../api";
import { phaseOf } from "../components/Layout";
import { fmt, pct } from "../components/ui";
import { dormHue, LIFESTYLE_LABELS, operatorLabel, ROLE_HOME } from "../constants";

const reply = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: status < 400, status, text: async () => JSON.stringify(body) }));

describe("qs", () => {
  it("忽略空值", () => expect(qs({ year: 115, status: "", kind: null, x: undefined })).toBe("?year=115"));
  it("全部為空時回傳空字串", () => expect(qs({ a: "" })).toBe(""));
});

describe("api", () => {
  beforeEach(() => { localStorage.clear(); vi.unstubAllGlobals(); });
  it("帶上 Bearer token", async () => {
    auth.save("T", { user_id: "u", role: "學生", name: "n" } as never);
    reply(200, { ok: true });
    await api("/health");
    expect((fetch as never as ReturnType<typeof vi.fn>).mock.calls[0][1].headers.Authorization).toBe("Bearer T");
  });
  it("沿用後端錯誤格式", async () => {
    reply(409, { code: "ALREADY_APPLIED", message: "已申請" });
    await expect(api("/applications")).rejects.toMatchObject({ code: "ALREADY_APPLIED", message: "已申請" });
  });
  it("422 轉為格式錯誤訊息", async () => {
    reply(422, { detail: [] });
    await expect(api("/teams")).rejects.toMatchObject({ code: "HTTP_422", message: "送出的資料格式不正確" });
  });
  it("連線失敗", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("down")));
    await expect(api("/health")).rejects.toMatchObject({ code: "NETWORK" } as ApiError);
  });
  it("login 成功後保存 token 與使用者", async () => {
    vi.stubGlobal("fetch", vi.fn().mockImplementation(async (url: string) => ({
      ok: true, status: 200,
      text: async () => JSON.stringify(url.endsWith("/me") ? { user_id: "admin", role: "宿舍管理員" } : { access_token: "abc" }),
    })));
    await login("admin", "pw");
    expect(auth.token()).toBe("abc");
    expect(auth.user()?.role).toBe("宿舍管理員");
  });
  it("損壞的使用者資料回傳 null", () => {
    localStorage.setItem("dorm_user", "{oops");
    expect(auth.user()).toBeNull();
  });
});

describe("格式化與階段判斷", () => {
  const s = { application_open_at: "2026-09-01T00:00:00Z", application_deadline: "2026-09-10T00:00:00Z",
    allocation_confirm_deadline: "2026-09-30T00:00:00Z" } as never;
  it.each([["2026-08-31", "申請尚未開放"], ["2026-09-05", "住宿申請期間"],
    ["2026-09-20", "審核／媒合／床位確認"], ["2026-10-01", "本學年度作業已結束"]])("%s → %s", (d, label) =>
    expect(phaseOf(s, +new Date(d))).toBe(label));
  it("未設定期程", () => expect(phaseOf(null)).toBe("尚未設定期程"));
  it("pct / fmt 的空值", () => { expect(pct(null)).toBe("—"); expect(pct(0.8766)).toBe("87.7%"); expect(fmt(null)).toBe("—"); });
  it("常數", () => {
    expect(Object.keys(LIFESTYLE_LABELS)).toHaveLength(7);
    expect(dormHue(1)).toEqual(dormHue(7));
    expect(operatorLabel("SYSTEM")).toBe("系統排程");
    expect(operatorLabel("115000001", "王小明")).toBe("王小明（115000001）");
    expect(ROLE_HOME["學生"]).toBe("/student/status");
  });
});
