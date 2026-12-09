import { useState } from 'react'
import type { FormEvent } from 'react'
import { Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'
import { breastApi } from '../../services/breastApi'
import {
  recurrenceRiskLabels,
  saveFeedbackReview
} from '../../services/followupMock'
import type { PatientFeedback } from '../../services/followupMock'

export default function Stage3() {
  const {
    currentPatient,
    profile,
    patientId,
    clinician,
    busy,
    act,
    refreshPatient
  } = useWorkflow()
  const [planNotice, setPlanNotice] = useState('')
  const [feedbackNotice, setFeedbackNotice] = useState('')
  const [reviewingId, setReviewingId] = useState('')
  const [reviewText, setReviewText] = useState('')
  const malignant = currentPatient.lesionType === 'MALIGNANT'
  const planOptions = malignant
    ? [
        '术后前 2 年每 3 个月复查一次',
        '内分泌治疗每日打卡',
        '每年乳腺超声 / 钼靶检查',
        '每月症状自查并反馈'
      ]
    : ['每半年复查一次乳腺超声', '每月乳腺自检', '症状变化随时反馈']

  async function submitPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    const selected = values.getAll('plan').map(String)
    if (!selected.length) {
      setPlanNotice('请至少选择一项随访任务')
      return
    }
    const extra = String(values.get('notes') || '').trim()
    const notes = [...selected, extra].filter(Boolean).join('；')
    const date = String(values.get('date') || '')
    const payload: Record<string, unknown> = {
      kind: 'followup_plan',
      title: malignant ? '恶性第三阶段随访计划' : '良性第三阶段随访计划',
      notes
    }
    if (date) payload.date = new Date(date).toISOString()
    const saved = await act(
      () =>
        breastApi(
          '/workflow/patients/' + patientId + '/events',
          'POST',
          payload
        ),
      '随访计划已下发，患者端可查看'
    )
    if (saved) {
      setPlanNotice('随访计划已下发')
      form.reset()
    }
  }

  function startReview(feedback: PatientFeedback) {
    setReviewingId(feedback.id)
    setReviewText(feedback.review || '')
    setFeedbackNotice('')
  }

  async function submitReview(feedback: PatientFeedback) {
    if (!reviewText.trim()) {
      setFeedbackNotice('请填写复评结论')
      return
    }
    saveFeedbackReview(patientId, feedback.id, reviewText.trim())
    setReviewingId('')
    setReviewText('')
    await refreshPatient()
    setFeedbackNotice('医生复评已保存')
  }

  async function refreshFeedbacks() {
    await refreshPatient()
    setFeedbackNotice('患者反馈已刷新')
  }

  return (
    <>
      <div className="pt-welcome">
        <div>
          <span className="pt-eyebrow">STAGE 3 · FOLLOW-UP & RECOVERY</span>
          <h1>第三阶段随访与康复</h1>
          <p>
            当前路径：{malignant ? '恶性随访' : '良性定期观察'} · 医生制定计划，患者打卡反馈。
          </p>
        </div>
        <span className="pt-tag pt-tag-teal">
          {recurrenceRiskLabels[currentPatient.recurrenceRisk]}
        </span>
      </div>

      {malignant ? (
        <div
          style={{
            padding: 18,
            borderRadius: 12,
            border: '1px solid #f1b7b0',
            background: '#fff6f5'
          }}
        >
          <span className="pt-eyebrow">RECURRENCE RISK</span>
          <h2 style={{ margin: '4px 0 8px' }}>复发转移风险提示</h2>
          <p style={{ margin: 0, lineHeight: 1.8 }}>
            基于 248 例复发转移风险评分，当前提示：<strong>高风险</strong>
            ，建议严密随访。
          </p>
          <p style={{ margin: '8px 0 0', color: '#667085', fontSize: 13 }}>
            档案记录风险等级：{recurrenceRiskLabels[currentPatient.recurrenceRisk]} ·
            评分：{profile.recurrence_risk_score ?? '未登记'}（Mock 提示为高风险）
          </p>
        </div>
      ) : (
        <div
          style={{
            padding: 18,
            borderRadius: 12,
            border: '1px solid #a8d8c4',
            background: '#f4fbf7'
          }}
        >
          <span className="pt-eyebrow">PERIODIC OBSERVATION</span>
          <h2 style={{ margin: '4px 0 8px' }}>定期观察提示</h2>
          <p style={{ margin: 0, lineHeight: 1.8 }}>
            建议每半年复查一次乳腺超声；如出现肿块增大、疼痛变化或乳头溢液，请及时反馈。
          </p>
        </div>
      )}

      <Panel
        title={malignant ? '内分泌治疗与随访计划' : '定期观察与随访计划'}
      >
        {clinician ? (
          <form className="pt-form" onSubmit={submitPlan}>
            <fieldset>
              <legend>勾选随访任务</legend>
              <div className="pt-actions">
                {planOptions.map((option) => (
                  <label key={option}>
                    <input type="checkbox" name="plan" value={option} />
                    {option}
                  </label>
                ))}
              </div>
            </fieldset>
            <label>
              首次执行日期
              <input type="datetime-local" name="date" />
            </label>
            <label>
              补充说明
              <textarea
                name="notes"
                maxLength={1000}
                placeholder="可补充复查项目、用药提醒或注意事项"
              />
            </label>
            <button className="button" disabled={busy}>
              {busy ? '正在下发…' : '下发随访计划'}
            </button>
            {planNotice && (
              <p role="status" className="pt-success pt-feedback">
                {planNotice}
              </p>
            )}
          </form>
        ) : (
          <p>随访计划由授权医生制定，患者可在打卡页查看。</p>
        )}
      </Panel>

      <Panel title="已下发随访计划">
        {currentPatient.followupPlans.length ? (
          <div className="pt-stack">
            {currentPatient.followupPlans.map((plan) => (
              <article className="bw-event" key={plan.id}>
                <h3>{plan.title}</h3>
                <p>{plan.notes}</p>
                {plan.scheduledAt && (
                  <time>
                    首次执行 {new Date(plan.scheduledAt).toLocaleString('zh-CN')}
                  </time>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p>暂无已下发计划。</p>
        )}
      </Panel>

      <Panel title="患者反馈记录">
        <div className="pt-actions" style={{ marginBottom: 12 }}>
          <button
            className="button button-secondary"
            onClick={() => void refreshFeedbacks()}
            disabled={busy}
          >
            刷新反馈
          </button>
          {feedbackNotice && (
            <span role="status" className="pt-success pt-feedback">
              {feedbackNotice}
            </span>
          )}
        </div>
        {currentPatient.patientFeedback.length ? (
          <div className="pt-stack">
            {currentPatient.patientFeedback.map((feedback) => (
              <article className="bw-event" key={feedback.id}>
                <div className="pt-between">
                  <h3>{feedback.task}</h3>
                  <span className="pt-tag">
                    {new Date(feedback.createdAt).toLocaleString('zh-CN')}
                  </span>
                </div>
                <p>{feedback.symptoms}</p>
                {feedback.review ? (
                  <p>
                    <strong>医生复评：</strong>
                    {feedback.review}
                    {feedback.reviewedAt
                      ? `（${new Date(feedback.reviewedAt).toLocaleString(
                          'zh-CN'
                        )}）`
                      : ''}
                  </p>
                ) : clinician ? (
                  reviewingId === feedback.id ? (
                    <form
                      className="pt-form"
                      onSubmit={(event) => {
                        event.preventDefault()
                        void submitReview(feedback)
                      }}
                    >
                      <label>
                        复评结论
                        <textarea
                          value={reviewText}
                          onChange={(event) =>
                            setReviewText(event.target.value)
                          }
                          placeholder="记录复评结论与下一步安排"
                        />
                      </label>
                      <div className="pt-actions">
                        <button className="button" disabled={busy}>
                          保存复评
                        </button>
                        <button
                          type="button"
                          className="button button-secondary"
                          onClick={() => setReviewingId('')}
                        >
                          取消
                        </button>
                      </div>
                    </form>
                  ) : (
                    <button
                      className="button button-secondary"
                      onClick={() => startReview(feedback)}
                    >
                      医生复评
                    </button>
                  )
                ) : (
                  <p>等待医生复评。</p>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p>暂无患者反馈。患者端提交打卡后会显示在这里。</p>
        )}
      </Panel>
    </>
  )
}
