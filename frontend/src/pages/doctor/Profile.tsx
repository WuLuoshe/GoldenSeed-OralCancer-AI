import { Link } from 'react-router-dom'
import { Panel } from '../../components/patient/PatientUi'
import { ClinicalForm } from '../../components/workflow/Clinical'
import TriageDecisionCard from '../../components/workflow/TriageDecisionCard'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Profile() {
  const {
    profile,
    clinician,
    busy,
    saveProfile,
    currentPatient,
    patientBase
  } = useWorkflow()
  const riskLabels: Record<string, string> = {
    family_history_breast_cancer: '乳腺癌家族史',
    prior_benign_biopsy: '既往良性活检',
    hormone_therapy: '激素治疗史',
    palpable_mobile_lump: '自述可触及活动肿块'
  }
  return (
    <>
      <Panel title="风险因素">
        <p>
          {Object.entries(currentPatient.risk_factors)
            .filter(([, value]) => value)
            .map(([key]) => riskLabels[key] || '已登记风险因素')
            .join('、') || '未登记阳性风险因素'}
        </p>
      </Panel>
      <ClinicalForm
        profile={profile}
        editable={clinician}
        busy={busy}
        onSubmit={saveProfile}
      />
      {currentPatient.diseaseStage === 'STAGE_1' ? (
        <TriageDecisionCard />
      ) : (
        <Panel title="诊断分流已完成">
          <p>当前患者已进入第二阶段，可继续查看良恶性建档视图。</p>
          <Link className="button button-secondary" to={patientBase + 'stage2'}>
            进入第二阶段建档
          </Link>
        </Panel>
      )}
      <Panel title="AI 阅片与报告提取">
        <p>
          使用公开数据集测试切片进行 Mock 阅片，或上传病理报告演示结构化字段提取。
        </p>
        <div className="pt-actions">
          <Link
            className="button button-secondary"
            to={patientBase + 'viewer'}
          >
            打开病理阅片
          </Link>
          <Link className="button button-secondary" to={patientBase + 'ocr'}>
            上传报告智能提取
          </Link>
        </div>
      </Panel>
    </>
  )
}
