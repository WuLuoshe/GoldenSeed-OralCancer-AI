export const doctors = [
  {
    id: 'oral',
    name: '林医生（虚构）',
    hospital: '口腔医学中心（演示）',
    department: '口腔黏膜科',
    title: '主治医师 · 演示资料',
    specialty: '口腔黏膜异常、口腔筛查',
    intro: '用于预约和交流流程联调的虚构医生，未连接医院排班。'
  },
  {
    id: 'surgery',
    name: '陈医生（虚构）',
    hospital: '综合医疗中心（演示）',
    department: '口腔颌面外科',
    title: '副主任医师 · 演示资料',
    specialty: '口腔颌面疾病、诊疗协同',
    intro: '用于演示诊疗协同流程，所有号源均为本地模拟。'
  },
  {
    id: 'recovery',
    name: '周医生（虚构）',
    hospital: '综合医疗中心（演示）',
    department: '康复医学科',
    title: '康复医师 · 演示资料',
    specialty: '治疗后康复、随访管理',
    intro: '用于康复任务与留言交互演示，无真实医生在线。'
  }
]

export function slots() {
  return Array.from({ length: 5 }, (_, index) => {
    const date = new Date(Date.now() + (index + 1) * 86400000)
    const day = new Intl.DateTimeFormat('sv-SE', {
      timeZone: 'Asia/Shanghai'
    }).format(date)
    return [`${day}T09:00:00+08:00`, `${day}T14:00:00+08:00`]
  }).flat()
}

const nhs = 'https://www.nhs.uk/conditions/mouth-cancer/symptoms/'
const nci =
  'https://www.cancer.gov/about-cancer/treatment/side-effects/mouth-throat/oral-complications-pdq'
const prevention =
  'https://www.gov.uk/government/publications/delivering-better-oral-health-an-evidence-based-toolkit-for-prevention/chapter-6-oral-cancer'
export const articles = [
  {
    id: 'basics',
    category: '基础知识',
    title: '认识口腔癌与专业检查',
    summary: '了解筛查、检查与诊断之间的关系。',
    paragraphs: [
      '口腔癌相关异常需要专业检查。照片和辅助筛查用于提供线索，明确诊断需要由医疗机构完成。',
      '发现持续的异常，请向牙科或医疗机构咨询，并提供症状持续时间和变化记录。'
    ],
    source: nhs,
    sourceName: 'NHS · Mouth cancer symptoms'
  },
  {
    id: 'symptoms',
    category: '早期症状',
    title: '哪些口腔变化值得及时就医？',
    summary: '持续不愈的溃疡和异常斑块需要关注。',
    paragraphs: [
      '持续超过三周的口腔溃疡，以及口内红白斑、肿块等异常，应安排专业检查。',
      '这些表现也可能有其他原因，需要医生判断。记录变化时间，有助于就诊沟通。'
    ],
    source: nhs,
    sourceName: 'NHS · Mouth cancer symptoms'
  },
  {
    id: 'risks',
    category: '危险因素',
    title: '记录吸烟、饮酒和槟榔暴露',
    summary: '如实记录暴露史，方便医生综合评估。',
    paragraphs: [
      '烟草、酒精及槟榔等暴露与口腔癌风险有关。健康档案中的记录有助于医生了解情况。',
      '风险因素不能替代检查。向专业人员寻求戒烟、减少饮酒和停止槟榔使用的支持。'
    ],
    source: prevention,
    sourceName: 'GOV.UK · Oral cancer prevention'
  },
  {
    id: 'prevention',
    category: '预防知识',
    title: '把口腔检查纳入日常健康管理',
    summary: '减少风险暴露，关注持续异常。',
    paragraphs: [
      '减少烟草、酒精和槟榔相关暴露，并关注口腔变化。',
      '持续异常及时就诊，与牙科团队讨论适合自己的检查安排。'
    ],
    source: prevention,
    sourceName: 'GOV.UK · Oral cancer prevention'
  },
  {
    id: 'daily',
    category: '日常护理',
    title: '温和清洁，关注口腔舒适度',
    summary: '保持清洁并避免损伤黏膜。',
    paragraphs: [
      '日常口腔护理应保持清洁，并温和对待口腔黏膜。',
      '如有疼痛或无法正常清洁，请咨询牙科团队调整护理方式。'
    ],
    source: nci,
    sourceName: 'NCI · Oral complications of cancer therapies'
  },
  {
    id: 'treatment',
    category: '治疗护理',
    title: '治疗期间，及时反馈口腔不适',
    summary: '把疼痛、口干和进食变化告诉治疗团队。',
    paragraphs: [
      '肿瘤治疗可能影响口腔黏膜和唾液功能。口腔不适、进食或吞咽变化需要及时反馈治疗团队。',
      '护理、用药和营养安排应由治疗团队结合个人情况确定。'
    ],
    source: nci,
    sourceName: 'NCI · Oral complications of cancer therapies'
  },
  {
    id: 'recovery',
    category: '康复知识',
    title: '用日志帮助复诊沟通',
    summary: '记录疼痛、饮食和吞咽情况。',
    paragraphs: [
      '记录每天的口腔感受、饮食和吞咽变化，复诊时与团队交流。',
      '治疗后仍可能存在口干等口腔问题，持续护理和随访安排请遵循主管团队建议。'
    ],
    source: nci,
    sourceName: 'NCI · Oral complications of cancer therapies'
  }
]
