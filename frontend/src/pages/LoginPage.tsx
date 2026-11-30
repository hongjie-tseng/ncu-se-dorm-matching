// 1.1 登入：帳號密碼由校內 Portal 驗證（Demo 環境為模擬 Portal），學生另向校務系統確認學籍
// 串接：POST /api/auth/login {account, password} → GET /api/me
import { FormEvent, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ApiError, login } from "../api";
import { ErrorBox, Icon } from "../components/ui";
import { ROLE_HOME } from "../constants";

// Demo 測試帳號（模擬 Portal 的帳密，見 backend/.env 的 MOCK_*_PASSWORD）
// 公開部署時可在根目錄 .env 設 SHOW_DEMO_ACCOUNTS=false，打包時就不會顯示
const SHOW_DEMO = import.meta.env.VITE_SHOW_DEMO_ACCOUNTS !== "false";
const DEMO = [
  { label: "學生", account: "115000001", password: "student123", icon: "user" },
  { label: "宿舍管理員", account: "admin", password: "admin123", icon: "building" },
  { label: "開發者", account: "dev", password: "dev123", icon: "code" },
];

export default function LoginPage() {
  const [account, setAccount] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const nav = useNavigate();
  const [params] = useSearchParams();

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true); setError(null);
    try {
      const me = await login(account.trim(), password);
      nav(ROLE_HOME[me.role] ?? "/", { replace: true });
    } catch (err) {
      setError(err as ApiError);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login">
      <section className="login-art">
        <div className="row" style={{ gap: 12 }}>
          <div className="brand-mark"><Icon name="home" size={20} stroke={2.2} /></div>
          <b>校園宿舍適性配對與室友媒合系統</b>
        </div>
        <div>
          <h1>找到作息合拍的室友，<br />住得更自在。</h1>
          <p>填寫生活習慣與興趣問卷，系統會依照你的偏好與宿舍志願，配出最合適的房間與室友。</p>
          <div className="float-cards">
            <div className="fcard" style={{ left: 0, top: 10 }}>
              <span className="stat-icon" style={{ background: "rgba(255,255,255,.2)" }}><Icon name="moon" /></span>
              <span><b>作息相近</b>睡眠、起床時間一起比對</span>
            </div>
            <div className="fcard" style={{ left: 120, top: 92 }}>
              <span className="stat-icon" style={{ background: "rgba(255,255,255,.2)" }}><Icon name="heart" /></span>
              <span><b>興趣相投</b>11 類興趣找到共同話題</span>
            </div>
            <div className="fcard" style={{ left: 30, top: 172 }}>
              <span className="stat-icon" style={{ background: "rgba(255,255,255,.2)" }}><Icon name="team" /></span>
              <span><b>好友組隊</b>最多 4 人一起申請同房</span>
            </div>
          </div>
        </div>
        <p className="small" style={{ opacity: .6 }}>© 住宿服務組</p>
      </section>

      <section className="login-form">
        <form className="login-box" onSubmit={submit}>
          <h2 style={{ fontSize: 26 }}>歡迎回來 👋</h2>
          <p className="muted" style={{ marginTop: 8 }}>請使用校園 Portal 帳號登入。學生帳號為學號。</p>

          {params.get("expired") && !error && (
            <div style={{ marginTop: 16 }}><ErrorBox kind="warn" e={{ code: "EXPIRED", message: "登入已逾時，請重新登入" }} /></div>
          )}

          <div className="stack" style={{ gap: 14, margin: "22px 0" }}>
            <div className="field">
              <label htmlFor="account">帳號</label>
              <input id="account" className="input" autoComplete="username" placeholder="學號，例如 115000001"
                value={account} onChange={(e) => setAccount(e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="password">密碼</label>
              <input id="password" className="input" type="password" autoComplete="current-password"
                value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
          </div>

          {error && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}

          <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={loading || !account || !password}>
            {loading ? <span className="spin" style={{ display: "grid" }}><Icon name="refresh" /></span> : <Icon name="key" />}
            {loading ? "登入中…" : "登入"}
          </button>
          <p className="small muted" style={{ marginTop: 16, lineHeight: 1.7 }}>
            僅限在學學生登入。已畢業或休學的學號將無法使用本系統。
          </p>

          {SHOW_DEMO && (
            <div className="role-pick" style={{ marginTop: 18 }}>
              <div className="small muted">Demo 測試帳號（點一下自動填入）</div>
              {DEMO.map((d) => (
                <button type="button" key={d.account} className={`role-opt ${account === d.account ? "on" : ""}`}
                  onClick={() => { setAccount(d.account); setPassword(d.password); setError(null); }}>
                  <span className="ri" style={{ background: "var(--primary-50)", color: "var(--primary)" }}><Icon name={d.icon} /></span>
                  <span><b>{d.label}</b><small>{d.account} ／ {d.password}</small></span>
                </button>
              ))}
            </div>
          )}
        </form>
      </section>
    </div>
  );
}
