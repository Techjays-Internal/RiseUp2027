import { Navigate, Route, Routes } from 'react-router'
import AppLayout from './components/layout/AppLayout.jsx'
import ChatPage from './pages/ChatPage.jsx'
import ProcurementPage from './pages/ProcurementPage.jsx'
import ProcurementRunPage from './pages/ProcurementRunPage.jsx'
import SellerPage from './pages/SellerPage.jsx'
import ThreadPage from './pages/ThreadPage.jsx'
import { ROUTES } from './constants'
import DashboardPage from './pages/DashboardPage.jsx'
import LandingPage from './pages/LandingPage.jsx'
import LoginPage from './pages/LoginPage.jsx'
import OnboardingPage from './pages/OnboardingPage.jsx'
import ProfilePage from './pages/ProfilePage.jsx'
import RunsPage from './pages/RunsPage.jsx'
import { GuestOnly, RequireAuth, RequireOnboarded } from './router/guards.jsx'

export default function App() {
  return (
    <Routes>
      <Route path={ROUTES.home} element={<LandingPage />} />

      <Route element={<GuestOnly />}>
        <Route path={ROUTES.login} element={<LoginPage />} />
      </Route>

      <Route element={<RequireAuth />}>
        <Route path={ROUTES.onboarding} element={<OnboardingPage />} />
        <Route element={<RequireOnboarded />}>
          <Route path={ROUTES.app} element={<AppLayout />}>
            <Route index element={<DashboardPage />} />
            <Route path="chat" element={<ChatPage />} />
            <Route path="chat/:sessionId" element={<ChatPage />} />
            <Route path="procurement" element={<ProcurementPage />} />
            <Route path="procurement/:runId" element={<ProcurementRunPage />} />
            <Route path="seller" element={<SellerPage />} />
            <Route path="threads/:threadId" element={<ThreadPage />} />
            <Route path="runs" element={<RunsPage />} />
            <Route path="profile" element={<ProfilePage />} />
          </Route>
        </Route>
      </Route>

      <Route path="*" element={<Navigate to={ROUTES.home} replace />} />
    </Routes>
  )
}
