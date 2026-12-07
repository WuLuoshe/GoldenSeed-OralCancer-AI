import { Route, Routes, Navigate } from 'react-router-dom'
import { SessionProvider } from './services/SessionContext'
import Layout from './components/Layout'
import Home from './pages/Home'
import { CareDetail, Credits, DetailPage, NotFound } from './pages/Details'
import BreastWorkflow, { BreastLogin } from './pages/BreastWorkflow'
import './styles/auth-round2.css'
import './styles/patient-portal.css'
export default function App() {
  return (
    <SessionProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="platform" element={<DetailPage kind="platform" />} />
          <Route path="technology" element={<DetailPage kind="technology" />} />
          <Route path="research" element={<DetailPage kind="research" />} />
          <Route path="about" element={<DetailPage kind="about" />} />
          <Route path="care/:slug" element={<CareDetail />} />
          <Route path="credits" element={<Credits />} />
          <Route path="*" element={<NotFound />} />
        </Route>
        <Route path="login" element={<BreastLogin staff />} />
        <Route path="staff/login" element={<BreastLogin staff />} />
        <Route path="patient/login" element={<BreastLogin />} />
        <Route path="patient/register" element={<BreastLogin />} />
        <Route path="patient/*" element={<BreastWorkflow />} />
        <Route path="doctor/*" element={<BreastWorkflow />} />
        <Route path="imaging/*" element={<BreastWorkflow />} />
        <Route path="staff" element={<Navigate to="/staff/login" replace />} />
      </Routes>
    </SessionProvider>
  )
}
