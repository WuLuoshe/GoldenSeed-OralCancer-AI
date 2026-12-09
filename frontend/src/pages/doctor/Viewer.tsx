import AIViewerCanvas from '../../components/ai/AIViewerCanvas'
import '../../styles/highlight-pages.css'
import { patientDisplayName } from '../../layouts/workflowConfig'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Viewer() {
  const { currentPatient } = useWorkflow()
  return (
    <>
      <div className="pt-welcome">
        <div>
          <span className="pt-eyebrow">AI PATHOLOGY VIEWER</span>
          <h1>病理阅片与标注</h1>
          <p>
            当前患者：{patientDisplayName(currentPatient)}。以下为公开数据集测试切片
            Mock，仅用于演示任务隔离，不输出临床诊断。
          </p>
        </div>
        <span className="pt-tag">Mock AI</span>
      </div>
      <AIViewerCanvas />
    </>
  )
}
