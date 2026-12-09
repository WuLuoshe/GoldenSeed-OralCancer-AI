import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  CheckCircle,
  Circle,
  PaperPlaneTilt,
  SealCheck
} from '@phosphor-icons/react'
import { Empty, Panel } from '../../components/patient/PatientUi'
import { usePatientRecord } from '../../hooks/usePatientRecord'
import { useRoleWorkflow } from '../../layouts/WorkflowLayout'
import {
  diseaseStageLabels,
  diseaseStageOf,
  lesionTypeOf
} from '../../services/breastApi'
import {
  addPatientFeedback,
  readCheckinTasks,
  readPatientFeedback,
  toggleCheckinTask
} from '../../services/followupMock'
import type { PatientFeedback } from '../../services/followupMock'

export default function FollowupCheckin() {
  const { session, patients, navPatientId } = useRoleWorkflow()
  const patientId =
    session.patient_id || navPatientId || patients[0]?.id || ''
  const { data, loading, error } = usePatientRecord(patientId)
  const [feedback, setFeedback] = useState<PatientFeedback[]>([])
  const [checkedTasks, setCheckedTasks] = useState<string[]>([])
  const [symptoms, setSymptoms] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    setFeedback(readPatientFeedback(patientId))
    setCheckedTasks(readCheckinTasks(patientId))
    setSymptoms('')
    setNotice('')
  }, [patientId])

  if (!patientId)
    return (
      <Panel>
        <Empty title="未找到患者档案" detail="请重新登录患者账号。" />
      </Panel>
    )

  if (loading && !data)
    return (
      <Panel>
        <p role="status">正在读取随访档案…</p>
      </Panel>
    )

  if (error || !data)
    return (
      <Panel>
        <Empty
          title="无法读取随访档案"
          detail={error || '请稍后重试或联系医生。'}
        />
      </Panel>
    )

  const stage = diseaseStageOf(data.profile)
  const lesionType = lesionTypeOf(data.profile)
  const tasks =
    lesionType === 'MALIGNANT'
      ? ['今日内分泌治疗打卡', '本月症状自查']
      : ['本月乳腺自检', '半年超声复查提醒']

  if (stage !== 'STAGE_3')
    return (
      <>
        <div className="pt-welcome">
          <div>
            <span className="pt-eyebrow">FOLLOW-UP & RECOVERY</span>
            <h1>随访打卡</h1>
            <p>
              当前阶段：{diseaseStageLabels[stage]}。医生尚未将您转入第三阶段随访。
            </p>
          </div>
        </div>
        <Panel title="暂未开放打卡">
          <p>
            完成诊断分流和第二阶段治疗后，医生会将您转入第三阶段随访，届时可在这里打卡并反馈症状。
          </p>
        </Panel>
      </>
    )

  function toggleTask(task: string) {
    setCheckedTasks(toggleCheckinTask(patientId, task))
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!symptoms.trim()) {
      setNotice('请填写近期有无不适')
      return
    }
    const task = String(new FormData(event.currentTarget).get('task') || tasks[0])
    addPatientFeedback(patientId, { task, symptoms: symptoms.trim() })
    setCheckedTasks((current) =>
      current.includes(task) ? current : toggleCheckinTask(patientId, task)
    )
    setFeedback(readPatientFeedback(patientId))
    setSymptoms('')
    setNotice('反馈已提交，您的反馈已直接发送给主治医生')
  }

  return (
    <>
      <div className="pt-welcome">
        <div>
          <span className="pt-eyebrow">STAGE 3 · PATIENT CHECK-IN</span>
          <h1>随访打卡与康复反馈</h1>
          <p>按医生下发的计划完成今日任务，并把近期情况同步给医生。</p>
        </div>
        <span className="pt-tag pt-tag-teal">第三阶段</span>
      </div>

      <Panel title="今日随访任务">
        <div className="patient-checkin-list">
          {tasks.map((task) => {
            const done = checkedTasks.includes(task)
            return (
              <article
                className={`patient-checkin-card${done ? ' is-done' : ''}`}
                key={task}
              >
                <span className="patient-checkin-mark" aria-hidden="true">
                  {done ? (
                    <CheckCircle size={26} weight="fill" />
                  ) : (
                    <Circle size={26} />
                  )}
                </span>
                <div className="patient-checkin-copy">
                  <strong className="patient-checkin-title">{task}</strong>
                  <span className="patient-checkin-meta">
                    {done
                      ? '已完成，感谢您的坚持'
                      : '完成后点击右侧按钮，即可同步给主治医生'}
                  </span>
                </div>
                <button
                  type="button"
                  className="patient-checkin-action"
                  aria-pressed={done}
                  onClick={() => toggleTask(task)}
                >
                  {done ? '已完成' : '完成打卡'}
                </button>
              </article>
            )
          })}
        </div>
      </Panel>

      <Panel title="症状反馈">
        <form className="patient-feedback-form" onSubmit={submit}>
          <label>
            打卡任务
            <select name="task" defaultValue={tasks[0]}>
              {tasks.map((task) => (
                <option value={task} key={task}>
                  {task}
                </option>
              ))}
            </select>
          </label>
          <label>
            近期有无不适
            <textarea
              rows={7}
              value={symptoms}
              onChange={(event) => setSymptoms(event.target.value)}
              placeholder="例如：今日已完成内分泌治疗，无明显不适；或记录肿块、疼痛变化"
            />
          </label>
          <div className="patient-feedback-hint">
            <SealCheck size={18} weight="fill" />
            <span>您的反馈已直接发送给主治医生</span>
          </div>
          <button className="button patient-feedback-submit">
            <PaperPlaneTilt size={19} />
            提交反馈
          </button>
          {notice && (
            <p role="status" className="pt-success pt-feedback">
              {notice}
            </p>
          )}
        </form>
      </Panel>

      <Panel title="我的打卡记录">
        {feedback.length ? (
          <div className="pt-stack">
            {feedback.map((item) => (
              <article className="bw-event" key={item.id}>
                <div className="pt-between">
                  <h3>{item.task}</h3>
                  <span className="pt-tag">
                    {new Date(item.createdAt).toLocaleString('zh-CN')}
                  </span>
                </div>
                <p>{item.symptoms}</p>
                <p>
                  {item.review
                    ? `医生复评：${item.review}`
                    : '已提交，等待医生复评。'}
                </p>
              </article>
            ))}
          </div>
        ) : (
          <p>还没有打卡记录。</p>
        )}
      </Panel>
    </>
  )
}
