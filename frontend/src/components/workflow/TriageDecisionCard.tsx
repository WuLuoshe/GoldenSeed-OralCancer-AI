import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Panel } from '../patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'
import {
  breastApi,
  diseaseStageOf,
  lesionNatureOf,
  lesionTypeLabels,
  managementStageOf
} from '../../services/breastApi'
import type { LesionType } from '../../services/breastApi'

const decisions: LesionType[] = [
  'PENDING',
  'BENIGN',
  'MALIGNANT',
  'EXCLUDED'
]

export default function TriageDecisionCard() {
  const {
    currentPatient,
    profile,
    patientId,
    patientBase,
    clinician,
    busy,
    act
  } = useWorkflow()
  const navigate = useNavigate()
  const [decision, setDecision] = useState<LesionType>(
    currentPatient.lesionType
  )

  useEffect(() => {
    setDecision(currentPatient.lesionType)
  }, [patientId, currentPatient.lesionType])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    const birads = String(values.birads || '')
    const summary = [String(values.clinical_summary || '').trim()]
      .concat(birads ? [`BI-RADS：${birads}`] : [])
      .filter(Boolean)
      .join('；')
    localStorage.setItem('breastcare.birads.' + patientId, birads)
    const payload = {
      lesion_nature: lesionNatureOf(decision),
      management_stage: managementStageOf(decision),
      er_status: values.er_status || null,
      er_percent:
        values.er_percent === '' || values.er_percent == null
          ? null
          : Number(values.er_percent),
      pr_status: values.pr_status || null,
      pr_percent:
        values.pr_percent === '' || values.pr_percent == null
          ? null
          : Number(values.pr_percent),
      her2_status: values.her2_status || null,
      ki67_percent:
        values.ki67_percent === '' || values.ki67_percent == null
          ? null
          : Number(values.ki67_percent),
      molecular_subtype: profile.molecular_subtype,
      pcr_response: profile.pcr_response,
      recurrence_risk_score: profile.recurrence_risk_score,
      recurrence_risk_level: profile.recurrence_risk_level,
      clinical_summary: summary
    }
    const saved = await act(
      () =>
        breastApi('/patients/' + patientId + '/breast-profile', 'PUT', payload),
      '分流已确认，患者档案与阶段已更新'
    )
    if (saved && (decision === 'BENIGN' || decision === 'MALIGNANT'))
      navigate(patientBase + 'stage2')
  }

  if (!clinician)
    return (
      <Panel title="诊断分流">
        <p>分流结论仅由授权医生确认。当前身份只读。</p>
        <p>
          当前病变性质：{lesionTypeLabels[currentPatient.lesionType]} ·{' '}
          {diseaseStageOf(profile) === 'STAGE_1'
            ? '第一阶段：检查与诊断'
            : '已完成分流'}
        </p>
      </Panel>
    )

  return (
    <Panel title="诊断分流操作台 · 医生复核">
      <p>
        录入核心免疫组化指标并确认病变性质。选择良性或恶性后，系统会进入第二阶段建档。
      </p>
      <form className="pt-form" key={patientId} onSubmit={submit}>
        <div className="pt-form-grid">
          <label>
            ER 状态
            <select name="er_status" defaultValue={profile.er_status || ''}>
              <option value="">未登记</option>
              <option value="positive">阳性</option>
              <option value="negative">阴性</option>
              <option value="unknown">未知</option>
            </select>
          </label>
          <label>
            ER 阳性比例（%）
            <input
              name="er_percent"
              type="number"
              min={0}
              max={100}
              defaultValue={profile.er_percent ?? ''}
            />
          </label>
          <label>
            PR 状态
            <select name="pr_status" defaultValue={profile.pr_status || ''}>
              <option value="">未登记</option>
              <option value="positive">阳性</option>
              <option value="negative">阴性</option>
              <option value="unknown">未知</option>
            </select>
          </label>
          <label>
            PR 阳性比例（%）
            <input
              name="pr_percent"
              type="number"
              min={0}
              max={100}
              defaultValue={profile.pr_percent ?? ''}
            />
          </label>
          <label>
            HER2
            <select
              name="her2_status"
              defaultValue={profile.her2_status || ''}
            >
              <option value="">未登记</option>
              {['0', '1+', '2+', '3+', 'positive', 'negative', 'unknown'].map(
                (value) => (
                  <option value={value} key={value}>
                    {value}
                  </option>
                )
              )}
            </select>
          </label>
          <label>
            Ki-67（%）
            <input
              name="ki67_percent"
              type="number"
              min={0}
              max={100}
              defaultValue={profile.ki67_percent ?? ''}
            />
          </label>
          <label>
            BI-RADS 评级
            <select
              name="birads"
              defaultValue={
                localStorage.getItem('breastcare.birads.' + patientId) || ''
              }
            >
              <option value="">未评估</option>
              {['0', '1', '2', '3', '4A', '4B', '4C', '5', '6'].map(
                (value) => (
                  <option value={value} key={value}>
                    {value}
                  </option>
                )
              )}
            </select>
          </label>
        </div>
        <fieldset>
          <legend>病变性质</legend>
          <div className="pt-actions">
            {decisions.map((value) => (
              <label key={value}>
                <input
                  type="radio"
                  name="decision"
                  value={value}
                  checked={decision === value}
                  onChange={() => setDecision(value)}
                />
                {lesionTypeLabels[value]}
              </label>
            ))}
          </div>
        </fieldset>
        <label>
          分流说明
          <textarea
            name="clinical_summary"
            maxLength={1000}
            defaultValue={profile.clinical_summary}
            placeholder="记录本次复核依据，例如影像与病理结果"
          />
        </label>
        <button className="button" disabled={busy}>
          {busy ? '正在确认…' : '确认分流'}
        </button>
        <p className="pt-caption">
          BI-RADS 当前作为演示字段写入档案摘要和浏览器本地记录，后端暂未单独建模。
        </p>
      </form>
    </Panel>
  )
}
