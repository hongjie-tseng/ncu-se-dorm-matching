# 前端（React + Vite + TypeScript）

單一網頁應用，依登入角色開放三組頁面：學生端、宿舍管理員後台、開發者控制台。所有資料都來自後端 API。

## 執行

```bash
npm install
npm run dev      # http://localhost:5173，/api 轉發到 http://localhost:8000（後端需先用 docker compose 啟動）
npm run build    # 型別檢查＋打包到 dist/（部署時由 frontend/Dockerfile 自動執行）
```

看手機版：瀏覽器按 F12 → Ctrl+Shift+M 切換裝置尺寸。學生端在手機寬度會出現底部導覽列。

## 頁面

| 角色 | 路徑 | 功能編號 | 檔案 |
|---|---|---|---|
| 共用 | `/login` | 1.1 登入（帳號密碼） | `pages/LoginPage.tsx` |
| 學生 | `/student/status` | 3.3 申請與組隊狀態（首頁） | `pages/student/StatusPage.tsx` |
| 學生 | `/student/apply` | 2.1 住宿申請＋2.2 偏好問卷 | `pages/student/ApplyPage.tsx` |
| 學生 | `/student/team` | 3.1 發起組隊／3.2 回覆邀請 | `pages/student/TeamPage.tsx` |
| 學生 | `/student/result` | 4.1 結果與室友／4.2 確認或放棄／4.3 滿意度 | `pages/student/ResultPage.tsx` |
| 學生 | `/student/notifications` | 5.1 通知 | `pages/student/NotificationsPage.tsx` |
| 管理員 | `/admin/applications` | 7.1 申請查詢與審核 | `pages/admin/ApplicationsPage.tsx` |
| 管理員 | `/admin/matching` | 7.2 正式媒合 | `pages/admin/MatchingPage.tsx` |
| 管理員 | `/admin/allocations` | 7.3 分配狀態 | `pages/admin/AllocationsPage.tsx` |
| 管理員 | `/admin/dorms` | 6.1 宿舍／6.2 房間與床位 | `pages/admin/DormsPage.tsx` |
| 管理員 | `/admin/schedule` | 7.5 作業期程 | `pages/admin/SchedulePage.tsx` |
| 管理員 | `/admin/logs` | 7.4 操作紀錄 | `pages/admin/LogsPage.tsx` |
| 管理員、開發者 | `/admin/stats`、`/dev/stats` | 8.4 滿意度統計 | `pages/shared/StatsPage.tsx` |
| 開發者 | `/dev/versions` | 8.1 演算法版本 | `pages/dev/VersionsPage.tsx` |
| 開發者 | `/dev/test-runs` | 8.2 測試媒合＋8.5 學生資料模擬 | `pages/dev/TestRunsPage.tsx` |
| 開發者 | `/dev/batches` | 8.3 執行紀錄 | `pages/dev/BatchesPage.tsx` |

每個頁面檔案開頭的註解都列出它呼叫的 API。

## 程式結構

```
src/
├─ main.tsx / App.tsx   進入點、路由表
├─ api.ts               唯一的後端呼叫入口：帶 JWT、401 自動導回登入、統一錯誤格式 {code, message, hint, details}
├─ types.ts             API 回應型別（對應後端 schemas.py）
├─ hooks.ts             useApi（載入資料）、usePolling（輪詢媒合批次）
├─ constants.ts         只屬於畫面的常數：問卷題目標籤、宿舍配色、演算法參數說明
├─ styles.css           全站樣式（色彩變數、元件、RWD 斷點）
├─ components/
│   ├─ Layout.tsx       依角色切換的外框：側欄、頂列、手機底部導覽；未讀通知與待審核數即時查詢
│   ├─ ui.tsx           Icon、StatusTag、Modal、Drawer、Toast、Callout、ErrorBox、Loading
│   └─ report.tsx       品質報告、圓環、橫條圖、作廢確認
└─ pages/               student／admin／dev／shared
```

## 寫頁面的慣例

- 呼叫後端一律用 `api()`／`post()`／`put()`／`patch()`，不要直接 `fetch`。
- 載入資料用 `useApi<T>(path)`；載入中或失敗時顯示 `<Loading error={...} onRetry={...} />`。
- 後端錯誤用 `<ErrorBox e={error} />` 顯示（會列出 `details` 裡的問題清單或欄位錯誤）。
- 業務規則（能不能申請、隊伍狀態、期限）一律以後端回應為準，前端只做基本提示。
- 狀態標籤用 `<StatusTag s="待審核" />`，顏色集中在 `ui.tsx`。
- 需要確認的操作用 `Modal`，檢視或編輯細節用 `Drawer`，結果用 `useToast()` 提示。
