import { useState } from 'react'
import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import WorkspaceShell from '../../components/doctor/WorkspaceShell'
import { loginPath } from '../../services/authRoutes'
import { canAccess, roleNames } from '../../services/demoAdapter'
import { useSession } from '../../services/SessionContext'
import { AccessDenied } from '../DemoPages'
import PatientCenterPage from './PatientCenterPage'
import PatientNewPage from './PatientNewPage'
import PatientRecordPage from './PatientRecordPage'

// 患者中心三条路由的保护层：复用第一批的演示会话校验（SessionContext + demoAdapter），
// 与工作台首页共用同一个 WorkspaceShell，不另建第二套外壳（任务书 6）。
// 未登录回员工登录页；非医生角色进入无权限页；退出演示后回登录入口。
function DoctorPatientsFrame({ children }: { children: ReactNode }) {
  const { session, setSession } = useSession()
  const [leaving, setLeaving] = useState(false)
  if (leaving) return <Navigate to="/login" replace />
  if (!session) return <Navigate to={loginPath('staff')} replace />
  if (!canAccess(session.role, 'doctor')) return <AccessDenied />
  return (
    <WorkspaceShell
      activeKey="patients"
      roleLabel={roleNames.doctor}
      onExit={() => {
        setLeaving(true)
        setSession(null)
      }}
    >
      {children}
    </WorkspaceShell>
  )
}

export function PatientCenterRoute() {
  return <DoctorPatientsFrame><PatientCenterPage /></DoctorPatientsFrame>
}

export function PatientNewRoute() {
  return <DoctorPatientsFrame><PatientNewPage /></DoctorPatientsFrame>
}

export function PatientRecordRoute() {
  return <DoctorPatientsFrame><PatientRecordPage /></DoctorPatientsFrame>
}
