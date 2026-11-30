// 2.1 住宿申請 + 2.2 偏好問卷：步驟式引導（資格 → 志願 → 生活習慣 → 興趣與偏好 → 確認送出）
// 串接：GET /applications/eligibility（資格、可選宿舍、隱私告知）、GET /meta/options（問卷選項與興趣）、
//       GET /teams/mine（組隊人數）、POST /applications（送出，欄位同後端 ApplicationCreate）
import { ReactNode, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, auth, post } from "../../api";
import { Callout, ErrorBox, fmt, Icon, Loading, PageHead, useToast } from "../../components/ui";
import { dormHue, LIFESTYLE_LABELS } from "../../constants";
import type { Eligibility, Options, Team } from "../../types";

const STEPS = ["資格確認", "宿舍志願", "生活習慣", "興趣與偏好", "確認送出"];

export default function ApplyPage() {
  const [data, setData] = useState<{ elig: Eligibility; opts: Options; teamSize: number } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const nav = useNavigate();

  const load = () => {
    setError(null);
    Promise.all([api<Eligibility>("/applications/eligibility"), api<Options>("/meta/options"), api<Team[]>("/teams/mine")])
      .then(([elig, opts, teams]) => {
        const t = teams.find((x) => x.team_application_id === elig.team_id);
        setData({ elig, opts, teamSize: t ? t.members.length + 1 : 1 });
      })
      .catch((e) => setError(e as ApiError));
  };
  useEffect(load, []);

  if (error) {
    // 不能申請的原因（已申請、隊伍待確認、非隊長、不在申請期間…）由後端判斷，這裡直接顯示
    return (
      <>
        <PageHead title="住宿申請" />
        <div className="card">
          <ErrorBox e={error} kind="warn" />
          <div className="row" style={{ marginTop: 16 }}>
            <button className="btn btn-primary" onClick={() => nav("/student/status")}>查看申請進度</button>
            {error.code === "TEAM_PENDING" && <button className="btn btn-ghost" onClick={() => nav("/student/team")}>查看隊伍</button>}
          </div>
        </div>
      </>
    );
  }
  if (!data) return <Loading />;
  return <ApplyWizard {...data} />;
}

function ApplyWizard({ elig, opts, teamSize }: { elig: Eligibility; opts: Options; teamSize: number }) {
  const MY_DORMS = elig.dorm_options;   // 後端只回傳與申請人同性別且啟用中的宿舍
  const LIFESTYLE_OPTIONS = opts.lifestyle;
  const INTERESTS = opts.interests;
  const gender = auth.user()?.gender ?? "";
  const [step, setStep] = useState(0);
  const [ack, setAck] = useState(false);
  const [prefs, setPrefs] = useState<number[]>([]);
  const [life, setLife] = useState<Record<string, string>>({});
  const [interests, setInterests] = useState<number[]>([]);
  const [priority, setPriority] = useState<"興趣為主" | "生活習慣為主" | "">("");
  const [sending, setSending] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const toast = useToast();
  const nav = useNavigate();

  const toggleDorm = (id: number) =>
    setPrefs(prefs.includes(id) ? prefs.filter((x) => x !== id) : prefs.length < 3 ? [...prefs, id] : prefs);
  const lifeDone = Object.keys(LIFESTYLE_OPTIONS).filter((k) => life[k]).length;
  const canNext = [ack, prefs.length === 3, lifeDone === 7, interests.length > 0 && !!priority, true][step];

  const submit = async () => {
    setSending(true); setError(null);
    try {
      await post("/applications", { dorm_preferences: prefs, lifestyle: life, interest_ids: interests, matching_priority: priority, privacy_acknowledged: ack });
      setDone(true); toast("申請已送出");
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setSending(false);
    }
  };

  if (done) {
    return (
      <div className="card empty" style={{ padding: "56px 24px" }}>
        <div className="em-icon" style={{ background: "var(--green-50)", color: "var(--green)" }}><Icon name="check" size={32} stroke={2.4} /></div>
        <h2 style={{ color: "var(--ink)" }}>申請已送出！</h2>
        <p style={{ margin: "10px 0 22px" }}>目前狀態為「待審核」，審核結果會以通知告訴你。申請內容送出後不可修改。</p>
        <button className="btn btn-primary" onClick={() => nav("/student/status")}>查看申請進度 <Icon name="arrowR" size={18} /></button>
      </div>
    );
  }

  return (
    <>
      <PageHead title={`${auth.user()?.academic_year ?? ""} 學年度住宿申請`} desc={`申請截止：${fmt(elig.deadline)}・約需 3 分鐘`} />
      <div className="stepper">
        {STEPS.map((s, i) => (
          <div key={s} className={`step ${i < step ? "done" : i === step ? "cur" : ""}`}>
            <div className="bar" /><span className="lbl">{i + 1}. {s}</span>
          </div>
        ))}
      </div>

      <div className="card">
        {step === 0 && (
          <div className="stack" style={{ gap: 18 }}>
            <div className="card-title">資格確認 <span className="sub">系統已向校務系統確認你的學籍</span></div>
            <div className="grid c3">
              <Info icon="shield" label="學籍狀態" value="在學" color="green" />
              <Info icon="team" label="申請方式" value={elig.kind === "組隊" ? `組隊申請（${teamSize} 人）` : "個人申請"} color="purple" />
              <Info icon="building" label="可申請宿舍" value={`${gender}生宿舍 ${MY_DORMS.length} 棟`} color="coral" />
            </div>
            {elig.kind === "組隊"
              ? <Callout>你是隊伍的隊長，將<b>代表全隊</b>填寫志願與問卷，隊員會共用這份問卷內容。</Callout>
              : <Callout>如果想和同學同住，請先到「組隊」發起邀請，隊伍成立後再由隊長申請。</Callout>}
            <label className="row" style={{ alignItems: "flex-start", gap: 12, padding: 16, border: "1.5px solid var(--line)", borderRadius: 14, cursor: "pointer", background: ack ? "var(--primary-50)" : "#fff" }}>
              <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} style={{ width: 20, height: 20, accentColor: "var(--primary)", marginTop: 2 }} />
              <span style={{ fontSize: 14, lineHeight: 1.7, flex: 1 }}>{elig.privacy_notice}申請內容送出後不可修改。</span>
            </label>
          </div>
        )}

        {step === 1 && (
          <>
            <div className="card-title">排列三個宿舍志願 <span className="sub">依點選順序排為第 1～3 志願，再點一次可取消</span></div>
            <div className="dorm-cards">
              {MY_DORMS.map((d) => {
                const rank = prefs.indexOf(d.dormitory_id);
                const hue = dormHue(d.dormitory_id);
                return (
                  <button key={d.dormitory_id} className={`dorm-card ${rank >= 0 ? "on" : ""}`} onClick={() => toggleDorm(d.dormitory_id)}>
                    <div className="dorm-cover" style={{ background: `linear-gradient(135deg, ${hue[0]}, ${hue[1]})` }}>
                      {rank >= 0 && <span className="rank-badge">第 {rank + 1} 志願</span>}
                      <Building />
                    </div>
                    <div className="dorm-info"><b>{d.dormitory_name}</b><div className="small muted">{gender}生宿舍</div></div>
                  </button>
                );
              })}
            </div>
            <div className="row" style={{ marginTop: 16 }}>
              {[0, 1, 2].map((i) => (
                <span key={i} className={`tag ${prefs[i] ? "purple" : "gray"}`}>
                  {i + 1}. {prefs[i] ? MY_DORMS.find((d) => d.dormitory_id === prefs[i])!.dormitory_name : "未選擇"}
                </span>
              ))}
            </div>
          </>
        )}

        {step === 2 && (
          <>
            <div className="row between" style={{ marginBottom: 4 }}>
              <div className="card-title" style={{ margin: 0 }}>生活習慣問卷 <span className="sub">7 題皆為必填</span></div>
              <span className="tag purple">{lifeDone} / 7</span>
            </div>
            {Object.entries(LIFESTYLE_OPTIONS).map(([field, choices], i) => (
              <div className="q-block" key={field}>
                <div className="q-title"><span className="q-num">{i + 1}</span>{LIFESTYLE_LABELS[field]}</div>
                <div className="chips">
                  {choices.map((c) => (
                    <button key={c} className={`chip ${life[field] === c ? "on" : ""}`} onClick={() => setLife({ ...life, [field]: c })}>{c}</button>
                  ))}
                </div>
              </div>
            ))}
          </>
        )}

        {step === 3 && (
          <div className="stack" style={{ gap: 24 }}>
            <div>
              <div className="card-title">興趣 <span className="sub">至少選一項，可複選</span></div>
              <div className="chips">
                {INTERESTS.map((it) => {
                  const on = interests.includes(it.interest_id);
                  return (
                    <button key={it.interest_id} className={`chip ${on ? "on" : ""}`}
                      onClick={() => setInterests(on ? interests.filter((x) => x !== it.interest_id) : [...interests, it.interest_id])}>
                      {on && <Icon name="check" size={15} stroke={2.4} />}{it.interest_name}
                    </button>
                  );
                })}
              </div>
            </div>
            <div>
              <div className="card-title">主要媒合偏好 <span className="sub">配對時優先比對的項目</span></div>
              <div className="big-choice">
                <BigOpt on={priority === "生活習慣為主"} onClick={() => setPriority("生活習慣為主")} icon="moon" color="var(--primary)" bg="var(--primary-50)"
                  title="生活習慣為主" desc="作息、冷氣、整潔習慣相近最重要" />
                <BigOpt on={priority === "興趣為主"} onClick={() => setPriority("興趣為主")} icon="heart" color="var(--accent)" bg="var(--accent-50)"
                  title="興趣為主" desc="希望和室友有共同話題與興趣" />
              </div>
            </div>
          </div>
        )}

        {step === 4 && (
          <>
            <div className="card-title">確認申請內容</div>
            <Callout kind="warn">送出後<b>無法修改</b>，請再次確認以下內容。</Callout>
            <div className="grid c2" style={{ marginTop: 18 }}>
              <Summary title="宿舍志願" onEdit={() => setStep(1)}>
                {prefs.map((id, i) => <div key={id}>第 {i + 1} 志願：<b>{MY_DORMS.find((d) => d.dormitory_id === id)!.dormitory_name}</b></div>)}
              </Summary>
              <Summary title="興趣與偏好" onEdit={() => setStep(3)}>
                <div>主要偏好：<b>{priority}</b></div>
                <div className="mini-tags">{interests.map((id) => <span key={id} className="tag purple">{INTERESTS.find((x) => x.interest_id === id)?.interest_name}</span>)}</div>
              </Summary>
              <div style={{ gridColumn: "1 / -1" }}>
                <Summary title="生活習慣" onEdit={() => setStep(2)}>
                  <div className="kv">
                    {Object.keys(LIFESTYLE_OPTIONS).map((k) => <Fragment2 key={k} k={LIFESTYLE_LABELS[k]} v={life[k]} />)}
                  </div>
                </Summary>
              </div>
            </div>
          </>
        )}

        {error && <div style={{ marginTop: 16 }}><ErrorBox e={error} /></div>}
        <div className="wizard-foot">
          <button className="btn btn-ghost" onClick={() => setStep(step - 1)} disabled={step === 0}><Icon name="arrowL" size={18} />上一步</button>
          {step < 4
            ? <button className="btn btn-primary" disabled={!canNext} onClick={() => setStep(step + 1)}>下一步<Icon name="arrowR" size={18} /></button>
            : <button className="btn btn-accent" disabled={sending} onClick={submit}><Icon name="send" size={18} />{sending ? "送出中…" : "確認送出"}</button>}
        </div>
      </div>
    </>
  );
}

function Info({ icon, label, value, color }: { icon: string; label: string; value: string; color: string }) {
  return (
    <div className="stat" style={{ padding: 14, borderRadius: 14, border: "1px solid var(--line)" }}>
      <span className="stat-icon" style={{ background: `var(--${color === "coral" ? "accent" : color === "purple" ? "primary" : color}-50)`, color: `var(--${color === "coral" ? "accent" : color === "purple" ? "primary" : color})` }}><Icon name={icon} /></span>
      <div><div className="stat-label" style={{ marginTop: 0 }}>{label}</div><b>{value}</b></div>
    </div>
  );
}

function BigOpt({ on, onClick, icon, color, bg, title, desc }: { on: boolean; onClick: () => void; icon: string; color: string; bg: string; title: string; desc: string }) {
  return (
    <button className={`big-opt ${on ? "on" : ""}`} onClick={onClick}>
      <div className="bi" style={{ background: bg, color }}><Icon name={icon} size={22} /></div>
      <b style={{ fontSize: 16 }}>{title}</b>
      <div className="small muted" style={{ marginTop: 4 }}>{desc}</div>
    </button>
  );
}

function Summary({ title, children, onEdit }: { title: string; children: ReactNode; onEdit: () => void }) {
  return (
    <div style={{ border: "1px solid var(--line)", borderRadius: 14, padding: 16, fontSize: 14, lineHeight: 1.9 }}>
      <div className="row between" style={{ marginBottom: 6 }}><b>{title}</b><button className="btn btn-ghost btn-sm" onClick={onEdit}>修改</button></div>
      {children}
    </div>
  );
}

const Fragment2 = ({ k, v }: { k: string; v: string }) => (<><dt>{k}</dt><dd>{v}</dd></>);

const Building = () => (
  <svg width="70" height="64" viewBox="0 0 70 64" fill="none">
    <rect x="8" y="14" width="34" height="50" rx="3" fill="rgba(255,255,255,.85)" />
    <rect x="44" y="28" width="20" height="36" rx="3" fill="rgba(255,255,255,.6)" />
    {[0, 1, 2, 3].map((r) => [0, 1, 2].map((c) => <rect key={`${r}${c}`} x={13 + c * 10} y={20 + r * 10} width="5" height="5" rx="1" fill="rgba(0,0,0,.15)" />))}
  </svg>
);
