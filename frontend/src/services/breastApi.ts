export type BreastProfile = {
  patient_id: string
  lesion_nature: 'pending' | 'benign' | 'malignant' | 'excluded'
  management_stage: string
  er_status: string | null
  er_percent: number | null
  pr_status: string | null
  pr_percent: number | null
  her2_status: string | null
  ki67_percent: number | null
  molecular_subtype: string | null
  pcr_response: string
  recurrence_risk_score: number | null
  recurrence_risk_level: string | null
  clinical_summary: string
}
export type BreastCase = {
  id: string
  age: number
  sex: string
  profile: BreastProfile
}
export type WorkflowEvent = {
  id: string
  patient_id: string
  role: string
  kind: string
  title: string
  created_at: string
  detail: {
    notes: string
    date?: string
    pain?: number
    related_id?: string
    filename?: string
    mime?: string
    content?: string
  }
}
export type Workflow = {
  patient: {
    id: string
    age: number
    sex: string
    risk_factors: Record<string, boolean>
  }
  profile: BreastProfile
  events: WorkflowEvent[]
  timeline: {
    encounters: {
      id: string
      captured_at: string
      location_code: string
      status: string
      images: { id: string }[]
    }[]
    followups: {
      id: string
      scheduled_at: string
      status: string
      kind: string
    }[]
  }
}
export const natureLabels: Record<string, string> = {
  pending: '诊断待定',
  benign: '确诊良性肿瘤',
  malignant: '确诊恶性肿瘤',
  excluded: '排除肿瘤'
}
export const stageLabels: Record<string, string> = {
  stage1_assessment: '检查与诊断评估',
  stage2_benign: '良性观察管理',
  stage2_malignant: '恶性诊疗管理',
  stage3_followup: '随访与康复',
  closed: '本轮排查结束'
}
export const eventLabels: Record<string, string> = {
  symptom: '症状建档',
  document: '检查资料',
  treatment: '治疗记录',
  followup_plan: '随访安排',
  feedback: '患者反馈',
  review: '医生复评',
  message: '沟通记录',
  appointment: '就诊安排',
  appointment_cancel: '取消就诊',
  task_complete: '随访闭环确认'
}
export const BREAST_SESSION = 'breastcare.workflow.session'
export type BreastSession = {
  access_token: string
  role: string
  patient_id?: string
  demo?: boolean
}
export function readBreastSession(): BreastSession | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(BREAST_SESSION) || 'null')
    return value && typeof value.access_token === 'string' ? value : null
  } catch {
    return null
  }
}
export async function breastApi<T>(
  path: string,
  method = 'GET',
  body?: unknown
): Promise<T> {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 20000)
  try {
    const token = readBreastSession()?.access_token
    const response = await fetch('/v1' + path, {
      method,
      signal: controller.signal,
      headers: {
        ...(token ? { Authorization: 'Bearer ' + token } : {}),
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {})
      },
      body: body === undefined ? undefined : JSON.stringify(body)
    })
    const result = await response.json()
    if (!response.ok) {
      if (response.status === 401) sessionStorage.removeItem(BREAST_SESSION)
      const labels: Record<number, string> = {
        401: '登录已过期，请重新登录',
        403: '当前身份无权执行此操作',
        404: '记录不存在或无权访问',
        409: '当前记录状态不支持此操作',
        413: '文件或请求过大',
        422: '请检查表单字段和文件格式',
        429: '操作过于频繁，请稍后重试'
      }
      throw new Error(
        labels[response.status] || result.detail?.message || '服务暂时不可用'
      )
    }
    return result as T
  } catch (error) {
    if (
      error instanceof TypeError ||
      (error instanceof DOMException && error.name === 'AbortError')
    )
      throw new Error('连接后端失败，请检查本地 8000 端口服务')
    throw error
  } finally {
    clearTimeout(timeout)
  }
}
