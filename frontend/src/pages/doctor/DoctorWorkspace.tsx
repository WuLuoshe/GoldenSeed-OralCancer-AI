import { useLocation } from 'react-router-dom'
import DoctorHome from '../../components/doctor/DoctorHome'
import ModulePlaceholder from '../../components/doctor/ModulePlaceholder'
import WorkspaceShell from '../../components/doctor/WorkspaceShell'
import { doctorModuleFromSearch } from '../../data/doctorNavMeta'
import { roleNames } from '../../services/demoAdapter'
import '../../styles/doctor-workspace.css'

// 仅在 DemoPages.tsx 的 Workspace 通过全部校验（角色合法、已登录、角色匹配）后渲染。
// 本组件不做任何认证或权限判断，也不读写演示会话。
export default function DoctorWorkspace({ onExit }: { onExit: () => void }) {
  const { search } = useLocation()
  // 未知或缺失的 ?module= 值回退到工作台首页。
  const moduleId = doctorModuleFromSearch(search)

  return (
    <WorkspaceShell activeKey={moduleId ?? 'home'} roleLabel={roleNames.doctor} onExit={onExit}>
      {moduleId ? <ModulePlaceholder moduleId={moduleId} /> : <DoctorHome />}
    </WorkspaceShell>
  )
}
