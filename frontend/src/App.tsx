// 單一 SPA，依角色分三組路由（學生端／管理員後台／開發者控制台），共用 Layout 外框。
// 每個頁面對應文件 B 的功能編號；頁面只負責呈現，業務規則一律以後端回應為準。
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { auth } from "./api";
import Layout from "./components/Layout";
import { ROLE_HOME } from "./constants";
import { ToastProvider } from "./components/ui";
import LoginPage from "./pages/LoginPage";
import AllocationsPage from "./pages/admin/AllocationsPage";
import ApplicationsPage from "./pages/admin/ApplicationsPage";
import DormsPage from "./pages/admin/DormsPage";
import LogsPage from "./pages/admin/LogsPage";
import MatchingPage from "./pages/admin/MatchingPage";
import SchedulePage from "./pages/admin/SchedulePage";
import BatchesPage from "./pages/dev/BatchesPage";
import TestRunsPage from "./pages/dev/TestRunsPage";
import VersionsPage from "./pages/dev/VersionsPage";
import StatsPage from "./pages/shared/StatsPage";
import ApplyPage from "./pages/student/ApplyPage";
import NotificationsPage from "./pages/student/NotificationsPage";
import ResultPage from "./pages/student/ResultPage";
import StatusPage from "./pages/student/StatusPage";
import TeamPage from "./pages/student/TeamPage";

const Home = () => { const r = auth.token() ? auth.user()?.role : null; return <Navigate to={r ? ROLE_HOME[r] : "/login"} replace />; };

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />                                  {/* 1.1 */}
          <Route element={<Layout />}>
            {/* 學生端 */}
            <Route path="/student/status" element={<StatusPage />} />                      {/* 3.3 */}
            <Route path="/student/apply" element={<ApplyPage />} />                        {/* 2.1 + 2.2 */}
            <Route path="/student/team" element={<TeamPage />} />                          {/* 3.1 + 3.2 */}
            <Route path="/student/result" element={<ResultPage />} />                      {/* 4.1～4.3 */}
            <Route path="/student/notifications" element={<NotificationsPage />} />        {/* 5.1 */}

            {/* 宿舍管理員後台 */}
            <Route path="/admin/applications" element={<ApplicationsPage />} />            {/* 7.1 */}
            <Route path="/admin/matching" element={<MatchingPage />} />                    {/* 7.2 */}
            <Route path="/admin/dorms" element={<DormsPage />} />  {/* 6.1 + 6.2 */}
            <Route path="/admin/allocations" element={<AllocationsPage />} />  {/* 7.3 */}
            <Route path="/admin/logs" element={<LogsPage />} />  {/* 7.4 */}
            <Route path="/admin/schedule" element={<SchedulePage />} />  {/* 7.5 */}
            <Route path="/admin/stats" element={<StatsPage />} />  {/* 8.4 */}

            {/* 開發者控制台 */}
            <Route path="/dev/versions" element={<VersionsPage />} />  {/* 8.1 */}
            <Route path="/dev/test-runs" element={<TestRunsPage />} />  {/* 8.2 + 8.5 */}
            <Route path="/dev/batches" element={<BatchesPage />} />  {/* 8.3 */}
            <Route path="/dev/stats" element={<StatsPage />} />  {/* 8.4 */}
          </Route>
          <Route path="*" element={<Home />} />
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  );
}
