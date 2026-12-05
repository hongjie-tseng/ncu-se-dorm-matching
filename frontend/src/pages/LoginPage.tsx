// 1.1 登入：帳號密碼由校內 Portal 驗證（Demo 環境為模擬 Portal），學生另向校務系統確認學籍
// 串接：POST /api/auth/login {account, password} → GET /api/me
// 左側封面圖：系統封面（國立中央大學 校園宿舍適性配對與室友媒合系統）
// 整頁以同一張封面模糊延伸當背景，封面邊緣羽化融入；右側表單為毛玻璃卡片，底部波浪呼應封面的藍金配色
import { FormEvent, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ApiError, login } from "../api";
import cover from "../assets/cover.jpg";
import { ErrorBox, Icon } from "../components/ui";
import { ROLE_HOME } from "../constants";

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
    <div className="login fused">
      <div className="login-bg" style={{ backgroundImage: `url(${cover})` }} aria-hidden />
      <svg className="login-wave" viewBox="0 0 1440 160" preserveAspectRatio="none" aria-hidden>
        <defs>
          <linearGradient id="lw-blue" x1="0" x2="1"><stop offset="0" stopColor="#0f2c63" /><stop offset=".55" stopColor="#1d5fb8" /><stop offset="1" stopColor="#4a9be0" /></linearGradient>
          <linearGradient id="lw-gold" x1="0" x2="1"><stop offset="0" stopColor="#f2a516" stopOpacity="0" /><stop offset=".35" stopColor="#f2a516" /><stop offset="1" stopColor="#ffd36b" /></linearGradient>
        </defs>
        <path d="M0 96C260 40 520 40 760 78s470 70 680 18V160H0z" fill="url(#lw-blue)" opacity=".16" />
        <path d="M0 122C300 70 560 74 820 104s420 40 620-6v10c-200 44-380 50-620 22S300 84 0 134z" fill="url(#lw-gold)" opacity=".85" />
        <path d="M0 134C300 86 560 90 820 118s420 36 620-8V160H0z" fill="url(#lw-blue)" opacity=".9" />
      </svg>

      <section className="login-art cover">
        <img src={cover} alt="國立中央大學 校園宿舍適性配對與室友媒合系統：找到最適合的室友，開啟更好的宿舍生活" />
      </section>

      <section className="login-form">
        <form className="login-box glass" onSubmit={submit}>
          <div className="login-brand">
            <span className="lb-icon"><Icon name="home" size={22} stroke={2} /></span>
            <div><b>NCU Dorm Matching</b><small>校園宿舍適性配對與室友媒合系統</small></div>
          </div>
          <h2 style={{ fontSize: 26 }}>歡迎回來</h2>
          <p className="muted" style={{ marginTop: 6 }}>請使用校園 Portal 帳號登入。學生帳號為學號。</p>

          {params.get("expired") && !error && (
            <div style={{ marginTop: 16 }}><ErrorBox kind="warn" e={{ code: "EXPIRED", message: "登入已逾時，請重新登入" }} /></div>
          )}

          <div className="stack" style={{ gap: 14, margin: "22px 0" }}>
            <div className="field">
              <label htmlFor="account">帳號</label>
              <div className="input-wrap">
                <Icon name="user" size={18} />
                <input id="account" className="input" autoComplete="username" placeholder="學號，例如 115000001"
                  value={account} onChange={(e) => setAccount(e.target.value)} required />
              </div>
            </div>
            <div className="field">
              <label htmlFor="password">密碼</label>
              <div className="input-wrap">
                <Icon name="key" size={18} />
                <input id="password" className="input" type="password" autoComplete="current-password" placeholder="請輸入密碼"
                  value={password} onChange={(e) => setPassword(e.target.value)} required />
              </div>
            </div>
          </div>

          {error && <div style={{ marginBottom: 16 }}><ErrorBox e={error} /></div>}

          <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={loading || !account || !password}>
            {loading ? <span className="spin" style={{ display: "grid" }}><Icon name="refresh" /></span> : <Icon name="key" />}
            {loading ? "登入中…" : "登入"}
          </button>
          <p className="login-note small">
            <Icon name="shield" size={16} />僅限在學學生登入。已畢業或休學的學號將無法使用本系統。
          </p>

        </form>
      </section>
    </div>
  );
}
