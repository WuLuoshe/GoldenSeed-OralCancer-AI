import { Routes, Route, Outlet } from 'react-router-dom'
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

function AuthFlow() { return <div className="auth-round2"><AuthPageEffects/><Outlet/></div> }
export default function App() {
  return <SessionProvider><Routes>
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
      <Route path="patient/login" element={<Login key="patient" audience="patient"/>}/>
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

