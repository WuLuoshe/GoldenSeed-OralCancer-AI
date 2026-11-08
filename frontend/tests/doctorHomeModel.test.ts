import { describe, expect, it } from 'vitest'
import {
  MEDICAL_REVIEW_NOT_CONNECTED,
  doctorDemoTasks,
  medicalReviewLabel,
  managedPatientTotal
} from '../src/data/doctorHomeDemo'
import type { DoctorDemoTask } from '../src/data/doctorHomeDemo'
import {
  applyStatusChange,
  computeStats,
  computeSummary,
  countByKind,
  countUnfinishedByKind,
  filterTasks,
  initialTaskStatuses,
  matchesFilter,
  nextDemoStatus,
  resetTaskStatuses,
  sortTasks,
  statusOf,
  taskActionLabel,
  undoStatusChange,
  visibleTasks
} from '../src/services/doctorHomeModel'
import type { TaskStatusMap, UndoEntry } from '../src/services/doctorHomeModel'

const ALL = { kind: 'all', status: 'all' } as const

function byId(id: string): DoctorDemoTask {
  const task = doctorDemoTasks.find(item => item.id === id)
  if (!task) throw new Error(`缺少演示任务 ${id}`)
  return task
}

describe('医生首页演示数据完整性', () => {
  it('恰好 14 条任务，ID 唯一且连续为 T01–T14', () => {
    expect(doctorDemoTasks).toHaveLength(14)
    const ids = doctorDemoTasks.map(task => task.id)
    expect(new Set(ids).size).toBe(14)
    expect(ids).toEqual(['T01','T02','T03','T04','T05','T06','T07','T08','T09','T10','T11','T12','T13','T14'])
  })

  it('各类型数量与设计文档一致：AI 5、筛查 4、随访 3、报告核对 2', () => {
    expect(countByKind()).toEqual({ all: 14, 'ai-review': 5, screening: 4, followup: 3, 'report-check': 2 })
  })

  it('各优先级数量：紧急 2、高 4、常规 6、低 2', () => {
    const count = (p: DoctorDemoTask['priority']) => doctorDemoTasks.filter(t => t.priority === p).length
    expect(count('urgent')).toBe(2)
    expect(count('high')).toBe(4)
    expect(count('normal')).toBe(6)
    expect(count('low')).toBe(2)
  })

  it('只有 AI 分析类任务带医学审核字段，且恒为「未接入」', () => {
    for (const task of doctorDemoTasks) {
      if (task.kind === 'ai-review') expect(task.medicalReview).toBe(MEDICAL_REVIEW_NOT_CONNECTED)
      else expect(task.medicalReview).toBeUndefined()
    }
    expect(MEDICAL_REVIEW_NOT_CONNECTED).toBe('未接入')
    expect(medicalReviewLabel).toBe('医学审核：未接入')
  })

  it('任务与数据表被冻结，界面代码无法改写原始演示数据', () => {
    expect(Object.isFrozen(doctorDemoTasks)).toBe(true)
    expect(Object.isFrozen(doctorDemoTasks[0])).toBe(true)
  })

  it('初始状态：T02 与 T10 为处理中，其余为待处理', () => {
    const statuses = initialTaskStatuses()
    expect(statusOf('T02', statuses)).toBe('in-progress')
    expect(statusOf('T10', statuses)).toBe('in-progress')
    expect(doctorDemoTasks.filter(t => statusOf(t.id, statuses) === 'pending')).toHaveLength(12)
    expect(doctorDemoTasks.filter(t => statusOf(t.id, statuses) === 'done')).toHaveLength(0)
  })
})

describe('统计口径', () => {
  it('初始统计为 128 / 4 / 5 / 3，报告核对不计入三项业务指标', () => {
    expect(computeStats()).toEqual({
      managedPatients: managedPatientTotal,
      screening: 4,
      aiReview: 5,
      followup: 3
    })
    expect(managedPatientTotal).toBe(128)
    expect(countUnfinishedByKind('report-check')).toBe(2)
  })

  it('未完成 = 待处理 + 处理中；已完成不再计入', () => {
    const statuses = initialTaskStatuses()
    // T02（AI）与 T10（筛查）初始即为处理中，仍计入未完成。
    expect(countUnfinishedByKind('ai-review', doctorDemoTasks, statuses)).toBe(5)
    expect(countUnfinishedByKind('screening', doctorDemoTasks, statuses)).toBe(4)

    const done = applyStatusChange(statuses, 'T02', 'done')
    expect(done).not.toBeNull()
    const after = computeStats(doctorDemoTasks, done!.statuses)
    expect(after.aiReview).toBe(4)
    expect(after.screening).toBe(4)
    expect(after.followup).toBe(3)
    expect(after.managedPatients).toBe(128)
  })

  it('管理患者总数固定，不随任务状态联动', () => {
    let statuses: TaskStatusMap = initialTaskStatuses()
    for (const task of doctorDemoTasks) {
      const first = applyStatusChange(statuses, task.id, 'in-progress')
      if (first) statuses = first.statuses
      const second = applyStatusChange(statuses, task.id, 'done')
      if (second) statuses = second.statuses
    }
    expect(computeStats(doctorDemoTasks, statuses).managedPatients).toBe(128)
    expect(computeSummary(doctorDemoTasks, statuses).allDone).toBe(true)
  })

  it('摘要数字由演示数据实时计算', () => {
    expect(computeSummary()).toEqual({ total: 14, urgent: 2, aiReview: 5, allDone: false })
    const done = applyStatusChange(initialTaskStatuses(), 'T01', 'in-progress')!
    expect(computeSummary(doctorDemoTasks, done.statuses).total).toBe(14)
  })
})

describe('任务筛选', () => {
  const statuses = initialTaskStatuses()

  it('全部分类返回 14 条', () => {
    expect(filterTasks(doctorDemoTasks, statuses, ALL)).toHaveLength(14)
  })

  it('按分类筛选只返回对应类型', () => {
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'ai-review', status: 'all' }).map(t => t.id))
      .toEqual(['T01','T02','T04','T07','T08'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'screening', status: 'all' }).map(t => t.id))
      .toEqual(['T05','T09','T10','T13'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'followup', status: 'all' }).map(t => t.id))
      .toEqual(['T06','T11','T12'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'report-check', status: 'all' }).map(t => t.id))
      .toEqual(['T03','T14'])
  })

  it('按状态筛选只返回对应状态', () => {
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'all', status: 'in-progress' }).map(t => t.id))
      .toEqual(['T02','T10'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'all', status: 'pending' })).toHaveLength(12)
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'all', status: 'done' })).toHaveLength(0)
  })

  it('分类与状态可以组合，且互不覆盖', () => {
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'screening', status: 'pending' }).map(t => t.id))
      .toEqual(['T05','T09','T13'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'screening', status: 'in-progress' }).map(t => t.id))
      .toEqual(['T10'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'ai-review', status: 'in-progress' }).map(t => t.id))
      .toEqual(['T02'])
    expect(filterTasks(doctorDemoTasks, statuses, { kind: 'followup', status: 'in-progress' })).toHaveLength(0)
  })

  it('matchesFilter 与 filterTasks 判定一致', () => {
    const task = byId('T10')
    expect(matchesFilter(task, 'in-progress', { kind: 'screening', status: 'in-progress' })).toBe(true)
    expect(matchesFilter(task, 'in-progress', { kind: 'screening', status: 'pending' })).toBe(false)
    expect(matchesFilter(task, 'in-progress', { kind: 'followup', status: 'in-progress' })).toBe(false)
  })
})

describe('演示排序', () => {
  it('优先级 → 业务阶段 → 时间；高优先级顺序为 T04、T05、T03、T06', () => {
    const statuses = initialTaskStatuses()
    const ordered = sortTasks(doctorDemoTasks, statuses).map(t => t.id)
    expect(ordered.slice(0, 6)).toEqual(['T01','T02','T04','T05','T03','T06'])
    expect(ordered).toHaveLength(14)
  })

  it('已完成的任务沉到列表底部，其余顺序不变', () => {
    const changed = applyStatusChange(initialTaskStatuses(), 'T01', 'in-progress')!
    const done = applyStatusChange(changed.statuses, 'T01', 'done')!
    const ordered = sortTasks(doctorDemoTasks, done.statuses).map(t => t.id)
    expect(ordered[ordered.length - 1]).toBe('T01')
    expect(ordered.slice(0, 5)).toEqual(['T02','T04','T05','T03','T06'])
  })

  it('多条已处理任务按优先级 → 业务阶段 → 时间排序，且多次排序结果一致', () => {
    let statuses = initialTaskStatuses()
    for (const id of ['T01', 'T05', 'T03']) {
      let current = statusOf(id, statuses)
      while (current !== 'done') {
        const next = nextDemoStatus(current)!
        statuses = applyStatusChange(statuses, id, next)!.statuses
        current = next
      }
    }

    const firstOrder = sortTasks(doctorDemoTasks, statuses).map(task => task.id)
    const secondOrder = sortTasks([...doctorDemoTasks], statuses).map(task => task.id)

    // 已处理任务仍然沉底，内部按优先级 → 业务阶段 → 时间；未处理任务排序保持不变。
    expect(firstOrder.slice(0, 11)).toEqual(['T02','T04','T06','T08','T09','T10','T07','T11','T12','T13','T14'])
    expect(firstOrder.slice(-3)).toEqual(['T01','T05','T03'])
    expect(secondOrder).toEqual(firstOrder)
  })
})

describe('演示状态推进', () => {
  it('待处理 → 处理中 → 已处理（演示），已完成没有下一步', () => {
    expect(nextDemoStatus('pending')).toBe('in-progress')
    expect(nextDemoStatus('in-progress')).toBe('done')
    expect(nextDemoStatus('done')).toBeNull()
  })

  it('操作按钮文案：开始处理 / 标记为已处理（演示）/ 无', () => {
    expect(taskActionLabel('pending')).toBe('开始处理')
    expect(taskActionLabel('in-progress')).toBe('标记为已处理（演示）')
    expect(taskActionLabel('done')).toBeNull()
  })

  it('推进返回新状态表与撤销记录，不修改原对象', () => {
    const statuses = initialTaskStatuses()
    const result = applyStatusChange(statuses, 'T01', 'in-progress')
    expect(result).not.toBeNull()
    expect(result!.statuses.T01).toBe('in-progress')
    expect(result!.undo).toEqual({ taskId: 'T01', from: 'pending', to: 'in-progress' })
    expect(statusOf('T01', statuses)).toBe('pending')
  })

  it('拒绝跳级推进与未知任务，返回 null 且不产生部分修改', () => {
    const statuses = initialTaskStatuses()
    expect(applyStatusChange(statuses, 'T01', 'done')).toBeNull()
    expect(applyStatusChange(statuses, 'T99', 'in-progress')).toBeNull()
    expect(applyStatusChange(statuses, 'T02', 'pending')).toBeNull()
    expect(statuses).toEqual(initialTaskStatuses())
  })

  it('撤销恢复上一步状态，且只保留最近一次', () => {
    const first = applyStatusChange(initialTaskStatuses(), 'T01', 'in-progress')!
    const second = applyStatusChange(first.statuses, 'T05', 'in-progress')!
    expect(second.undo).toEqual({ taskId: 'T05', from: 'pending', to: 'in-progress' })

    const reverted = undoStatusChange(second.statuses, second.undo)
    expect(reverted).not.toBeNull()
    expect(statusOf('T05', reverted!)).toBe('pending')
    // 只撤销最近一次，T01 的变更保留。
    expect(statusOf('T01', reverted!)).toBe('in-progress')
  })

  it('没有可撤销记录时返回 null；恢复演示数据回到初始状态', () => {
    expect(undoStatusChange(initialTaskStatuses(), null)).toBeNull()
    const changed = applyStatusChange(initialTaskStatuses(), 'T01', 'in-progress')!
    expect(resetTaskStatuses()).toEqual(initialTaskStatuses())
    expect(changed.statuses).not.toEqual(initialTaskStatuses())
  })

  it('撤销后统计同步恢复：筛查待办 4 → 3 → 4', () => {
    let statuses: TaskStatusMap = initialTaskStatuses()
    expect(computeStats(doctorDemoTasks, statuses).screening).toBe(4)

    const started = applyStatusChange(statuses, 'T05', 'in-progress')!
    statuses = started.statuses
    // 进入处理中仍是未完成，统计不变。
    expect(computeStats(doctorDemoTasks, statuses).screening).toBe(4)

    const finished = applyStatusChange(statuses, 'T05', 'done')!
    statuses = finished.statuses
    expect(computeStats(doctorDemoTasks, statuses).screening).toBe(3)

    const undone = undoStatusChange(statuses, finished.undo as UndoEntry)!
    expect(computeStats(doctorDemoTasks, undone).screening).toBe(4)
  })
})

describe('医学边界：任务状态与医学审核状态严格分离', () => {
  function everyAiTaskMedicalReview(statuses: TaskStatusMap): string[] {
    return doctorDemoTasks
      .filter(task => task.kind === 'ai-review')
      .map(task => `${task.id}:${task.medicalReview}:${statusOf(task.id, statuses)}`)
  }

  // 沿合法路径把一条任务推进到「已处理（演示）」：
  // T02 与 T10 初始即为处理中，不能再走 pending → in-progress 这一步。
  function driveToDone(statuses: TaskStatusMap, taskId: string): TaskStatusMap {
    let current = statuses
    let guard = 0
    while (statusOf(taskId, current) !== 'done') {
      const next = nextDemoStatus(statusOf(taskId, current))
      expect(next).not.toBeNull()
      const result = applyStatusChange(current, taskId, next!)
      expect(result).not.toBeNull()
      current = result!.statuses
      if (++guard > 5) throw new Error(`任务 ${taskId} 无法推进到已完成`)
    }
    return current
  }

  it('推进、完成、撤销与重置都不会改变医学审核状态', () => {
    const baseline = everyAiTaskMedicalReview(initialTaskStatuses())

    let statuses: TaskStatusMap = initialTaskStatuses()
    for (const task of doctorDemoTasks) {
      statuses = driveToDone(statuses, task.id)
      expect(everyAiTaskMedicalReview(statuses).map(line => line.split(':')[1]))
        .toEqual(baseline.map(line => line.split(':')[1]))
    }

    expect(resetTaskStatuses()).toEqual(initialTaskStatuses())
    expect(everyAiTaskMedicalReview(resetTaskStatuses())).toEqual(baseline)
  })

  it('全部任务完成后，AI 任务的医学审核仍是「未接入」', () => {
    let statuses: TaskStatusMap = initialTaskStatuses()
    for (const task of doctorDemoTasks) {
      statuses = driveToDone(statuses, task.id)
    }
    expect(computeSummary(doctorDemoTasks, statuses).allDone).toBe(true)
    for (const task of doctorDemoTasks.filter(t => t.kind === 'ai-review')) {
      expect(task.medicalReview).toBe('未接入')
      expect(statusOf(task.id, statuses)).toBe('done')
    }
  })
})

describe('组件使用的组合选择器', () => {
  it('visibleTasks = 筛选 + 排序，与分开调用结果一致', () => {
    const statuses = initialTaskStatuses()
    const filter = { kind: 'screening' as const, status: 'pending' as const }
    expect(visibleTasks(doctorDemoTasks, statuses, filter))
      .toEqual(sortTasks(filterTasks(doctorDemoTasks, statuses, filter), statuses))
    expect(visibleTasks(doctorDemoTasks, statuses, filter).map(t => t.id)).toEqual(['T05','T09','T13'])
  })
})
