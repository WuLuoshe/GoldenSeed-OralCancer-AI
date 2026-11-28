import { Routes, Route, Outlet, Navigate } from 'react-router-dom'
import { SessionProvider } from './services/SessionContext'
import Layout from './components/Layout'
import AuthPageEffects from './components/AuthPageEffects'
import AuthSiteLayout from './components/AuthSiteLayout'
import Home from './pages/Home'
import Login from './pages/Login'
import LoginEntry from './pages/LoginEntry'
import { DetailPage, CareDetail, Credits, NotFound } from './pages/Details'
import { Workspace, ConfirmProfile, AccessDenied, AccessHelp, InvitationDemo } from './pages/DemoPages'
import { PatientCenterRoute, PatientNewRoute, PatientRecordRoute } from './pages/doctor/DoctorPatientRoutes'
import { ScreeningCenterRoute, ScreeningNewRoute, ScreeningRecordRoute } from './pages/doctor/DoctorScreeningRoutes'
import './styles/auth-round2.css'
import { PatientProvider } from './services/PatientContext'
import PatientShell from './components/patient/PatientShell'
import PatientAuth, { PatientPolicy } from './pages/patient/PatientAuth'
import PatientHome from './pages/patient/PatientHome'
import PatientProfile from './pages/patient/PatientProfile'
import { PatientScreening, PatientReports, PatientReportDetail } from './pages/patient/PatientScreening'
import './styles/patient-portal.css'
import PatientAppointments from './pages/patient/PatientAppointments'
import { PatientTreatment, PatientFollowup } from './pages/patient/PatientRecovery'
import PatientMessages from './pages/patient/PatientMessages'
import PatientEducation from './pages/patient/PatientEducation'
import { PatientAccount, PatientNotifications } from './pages/patient/PatientAccount'

function AuthFlow() { return <div className="auth-round2"><AuthPageEffects/><Outlet/></div> }
export default function App() {
  return <SessionProvider><Routes>
    <Route path="patient" element={<PatientProvider/>}>
      <Route index element={<Navigate to="/patient/workspace" replace/>}/>
      <Route path="login" element={<PatientAuth/>}/>
      <Route path="register" element={<PatientAuth key="register"/>}/>
      <Route path="forgot-password" element={<PatientAuth key="recovery"/>}/>
      <Route path="terms" element={<PatientPolicy/>}/>
      <Route path="privacy" element={<PatientPolicy privacy/>}/>
      <Route element={<PatientShell/>}>
        <Route path="workspace" element={<PatientHome/>}/>
        <Route path="onboarding" element={<PatientProfile/>}/>
        <Route path="profile" element={<PatientProfile/>}/>
        <Route path="screening" element={<PatientScreening/>}/>
        <Route path="reports" element={<PatientReports/>}/>
        <Route path="reports/:reportId" element={<PatientReportDetail/>}/>
        <Route path="appointments" element={<PatientAppointments/>}/>
        <Route path="appointments/:appointmentId" element={<PatientAppointments/>}/>
        <Route path="treatment" element={<PatientTreatment/>}/>
        <Route path="followup" element={<PatientFollowup/>}/>
        <Route path="messages" element={<PatientMessages/>}/>
        <Route path="education" element={<PatientEducation/>}/>
        <Route path="education/:articleId" element={<PatientEducation/>}/>
        <Route path="notifications" element={<PatientNotifications/>}/>
        <Route path="account" element={<PatientAccount/>}/>
      </Route>
    </Route>
    <Route element={<Layout/>}>
      <Route index element={<Home/>}/>
      <Route path="platform" element={<DetailPage kind="platform"/>}/>
      <Route path="technology" element={<DetailPage kind="technology"/>}/>
      <Route path="research" element={<DetailPage kind="research"/>}/>
      <Route path="about" element={<DetailPage kind="about"/>}/>
      <Route path="care/:slug" element={<CareDetail/>}/>
      <Route path="credits" element={<Credits/>}/>
      <Route path="*" element={<NotFound/>}/>
    </Route>
    <Route element={<AuthFlow/>}>
      <Route element={<AuthSiteLayout/>}>
        <Route path="login" element={<LoginEntry/>}/>
        <Route path="patient/confirm-profile" element={<ConfirmProfile/>}/>
        <Route path="patient/invitation" element={<InvitationDemo/>}/>
        <Route path="access-denied" element={<AccessDenied/>}/>
        <Route path="help/access" element={<AccessHelp/>}/>
      </Route>
      <Route path="staff/login" element={<Login key="staff" audience="staff"/>}/>
      <Route path=":role/workspace" element={<Workspace/>}/>
      <Route path="doctor/patients" element={<PatientCenterRoute/>}/>
      <Route path="doctor/patients/new" element={<PatientNewRoute/>}/>
      <Route path="doctor/patients/:patientId" element={<PatientRecordRoute/>}/>
      <Route path="doctor/screening" element={<ScreeningCenterRoute/>}/>
      <Route path="doctor/screening/new" element={<ScreeningNewRoute/>}/>
      <Route path="doctor/screening/:recordId" element={<ScreeningRecordRoute/>}/>
    </Route>
  </Routes></SessionProvider>
}

