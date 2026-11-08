// 医生工作台首页的纯逻辑：筛选、排序、统计、演示状态推进与撤销。
//
// 本文件不依赖 React、不读写 DOM、不发起任何请求，因此可以被 Vitest 直接测试，
// 组件只负责渲染与交互状态（任务书 12：数据、逻辑与 JSX 分离）。
//
// 医学边界（任务书 5.9）：这里只处理「演示任务处理状态」。
// 医学审核状态是数据文件里的不可变常量，本文件不读取、不返回、也不修改它。

import {
  demoStatusLabels,
  doctorDemoTasks,
  managedPatientTotal
} from '../data/doctorHomeDemo'
import type {
  DemoTaskStatus,
  DoctorDemoTask,
  TaskKindId
} from '../data/doctorHomeDemo'

/** 任务 ID → 演示处理状态。只存在于页面状态中，刷新即恢复。 */
export type TaskStatusMap = Readonly<Record<string, DemoTaskStatus>>

export type TaskKindFilter = 'all' | TaskKindId
export type TaskStatusFilter = 'all' | DemoTaskStatus

export type TaskFilter = {
  readonly kind: TaskKindFilter
  readonly status: TaskStatusFilter
}

/** 最近一次可撤销的演示状态变更，只保留一条（任务书 5.7）。 */
export type UndoEntry = {
  readonly taskId: string
  readonly from: DemoTaskStatus
  readonly to: DemoTaskStatus
}

const PRIORITY_ORDER: Record<DoctorDemoTask['priority'], number> = {
  urgent: 0,
  high: 1,
  normal: 2,
  low: 3
}

const STAGE_ORDER: Record<DoctorDemoTask['stage'], number> = {
  pre: 0,
  on: 1,
  post: 2
}

/** 演示状态推进顺序：待处理 → 处理中 → 已处理（演示）。 */
const STATUS_ORDER: Record<DemoTaskStatus, number> = {
  pending: 0,
  'in-progress': 1,
  done: 2
}

export function initialTaskStatuses(tasks: readonly DoctorDemoTask[] = doctorDemoTasks): TaskStatusMap {
  const map: Record<string, DemoTaskStatus> = {}
  for (const task of tasks) map[task.id] = task.initialStatus
  return map
}

export function statusOf(taskId: string, statuses: TaskStatusMap): DemoTaskStatus {
  return statuses[taskId] ?? 'pending'
}

export function isUnfinished(taskId: string, statuses: TaskStatusMap): boolean {
  return statusOf(taskId, statuses) !== 'done'
}

/** 下一步演示状态；已处理（演示）是终态，返回 null，界面据此禁用重复操作。 */
export function nextDemoStatus(current: DemoTaskStatus): DemoTaskStatus | null {
  if (current === 'pending') return 'in-progress'
  if (current === 'in-progress') return 'done'
  return null
}

/**
 * 应用一次演示状态变更，返回新的状态表与可撤销记录。
 * 目标状态非法（例如从 pending 直接跳到 done）或任务不存在时返回 null，不产生部分修改。
 */
export function applyStatusChange(
  statuses: TaskStatusMap,
  taskId: string,
  to: DemoTaskStatus
): { statuses: TaskStatusMap; undo: UndoEntry } | null {
  const current = statuses[taskId]
  if (current === undefined) return null
  if (nextDemoStatus(current) !== to) return null
  return {
    statuses: { ...statuses, [taskId]: to },
    undo: { taskId, from: current, to }
  }
}

/** 撤销最近一次变更，恢复该任务操作前的状态；没有可撤销记录时返回 null。 */
export function undoStatusChange(statuses: TaskStatusMap, undo: UndoEntry | null): TaskStatusMap | null {
  if (!undo) return null
  if (statuses[undo.taskId] === undefined) return null
  return { ...statuses, [undo.taskId]: undo.from }
}

/** 恢复全部演示数据到初始状态（用于「全部已处理」后的重置）。 */
export function resetTaskStatuses(tasks: readonly DoctorDemoTask[] = doctorDemoTasks): TaskStatusMap {
  return initialTaskStatuses(tasks)
}

export function matchesFilter(task: DoctorDemoTask, status: DemoTaskStatus, filter: TaskFilter): boolean {
  if (filter.kind !== 'all' && task.kind !== filter.kind) return false
  if (filter.status !== 'all' && status !== filter.status) return false
  return true
}

export function filterTasks(
  tasks: readonly DoctorDemoTask[],
  statuses: TaskStatusMap,
  filter: TaskFilter
): DoctorDemoTask[] {
  return tasks.filter(task => matchesFilter(task, statusOf(task.id, statuses), filter))
}

/**
 * 演示排序：已完成沉底 → 优先级 → 业务阶段（癌前、癌中、癌后）→ 时间 → ID。
 * 阶段先于时间，因此高优先级顺序为 T04、T05、T03、T06（设计文档 6.1）。
 */
export function sortTasks(tasks: readonly DoctorDemoTask[], statuses: TaskStatusMap): DoctorDemoTask[] {
  return [...tasks].sort((a, b) => {
    const aDone = STATUS_ORDER[statusOf(a.id, statuses)] === 2
    const bDone = STATUS_ORDER[statusOf(b.id, statuses)] === 2
    if (aDone !== bDone) return aDone ? 1 : -1
    const priorityDelta = PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority]
    if (priorityDelta !== 0) return priorityDelta
    const stageDelta = STAGE_ORDER[a.stage] - STAGE_ORDER[b.stage]
    if (stageDelta !== 0) return stageDelta
    const timeDelta = a.sortMinutes - b.sortMinutes
    if (timeDelta !== 0) return timeDelta
    return a.id.localeCompare(b.id)
  })
}

/** 筛选 + 排序，组件直接使用。 */
export function visibleTasks(
  tasks: readonly DoctorDemoTask[],
  statuses: TaskStatusMap,
  filter: TaskFilter
): DoctorDemoTask[] {
  return sortTasks(filterTasks(tasks, statuses, filter), statuses)
}

/** 各类型的任务总数（与状态无关），用于分类筛选按钮上的计数。 */
export function countByKind(tasks: readonly DoctorDemoTask[] = doctorDemoTasks): Record<TaskKindFilter, number> {
  const counts: Record<TaskKindFilter, number> = {
    all: tasks.length,
    'ai-review': 0,
    screening: 0,
    followup: 0,
    'report-check': 0
  }
  for (const task of tasks) counts[task.kind] += 1
  return counts
}

/** 某类型下未完成（待处理 + 处理中）的任务数。 */
export function countUnfinishedByKind(
  kind: TaskKindId,
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks,
  statuses: TaskStatusMap = initialTaskStatuses(tasks)
): number {
  return tasks.filter(task => task.kind === kind && statusOf(task.id, statuses) !== 'done').length
}

export type DoctorHomeStats = {
  /** 固定虚构演示值，不与任务数量联动。 */
  readonly managedPatients: number
  /** 癌前筛查未完成数。 */
  readonly screening: number
  /** AI 分析跟进未完成数。 */
  readonly aiReview: number
  /** 康复随访未完成数。 */
  readonly followup: number
}

/**
 * 三项动态统计只统计「待处理 + 处理中」，已完成不再计入（任务书 4.2、5.8）。
 * 两条报告核对任务仍在列表中显示，但不计入这三项业务指标。
 */
export function computeStats(
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks,
  statuses: TaskStatusMap = initialTaskStatuses(tasks)
): DoctorHomeStats {
  return {
    managedPatients: managedPatientTotal,
    screening: countUnfinishedByKind('screening', tasks, statuses),
    aiReview: countUnfinishedByKind('ai-review', tasks, statuses),
    followup: countUnfinishedByKind('followup', tasks, statuses)
  }
}

export type DoctorHomeSummary = {
  /** 未完成待办总数（含报告核对）。 */
  readonly total: number
  readonly urgent: number
  readonly aiReview: number
  readonly allDone: boolean
}

export function computeSummary(
  tasks: readonly DoctorDemoTask[] = doctorDemoTasks,
  statuses: TaskStatusMap = initialTaskStatuses(tasks)
): DoctorHomeSummary {
  const unfinished = tasks.filter(task => statusOf(task.id, statuses) !== 'done')
  return {
    total: unfinished.length,
    urgent: unfinished.filter(task => task.priority === 'urgent').length,
    aiReview: unfinished.filter(task => task.kind === 'ai-review').length,
    allDone: unfinished.length === 0
  }
}

/** 概览区的一句话今日摘要，由演示数据实时计算，不含虚构趋势或环比。 */
export function summarySentence(summary: DoctorHomeSummary): string {
  if (summary.allDone) return '欢迎回来。今日演示待办已全部处理，没有剩余条目。'
  return `欢迎回来。今日共 ${summary.total} 项待办，其中 ${summary.urgent} 项紧急，${summary.aiReview} 项为 AI 分析跟进。`
}

/** 任务行的主操作按钮文字（任务书 5.6）。已完成没有下一步操作。 */
export function taskActionLabel(status: DemoTaskStatus): string | null {
  if (status === 'pending') return '开始处理'
  if (status === 'in-progress') return '标记为已处理（演示）'
  return null
}

// ---------- aria-live 播报文案 ----------
// 文案刻意区分层级：只描述演示待办状态，不使用「审核」「复核完成」等词（设计文档 M1）。

export function announceStart(task: DoctorDemoTask): string {
  return `已开始处理「${task.title}」（演示待办状态，当前为${demoStatusLabels['in-progress']}）。`
}

export function announceDone(task: DoctorDemoTask): string {
  return `已将「${task.title}」标记为已处理（演示）。这不代表医学审核完成。`
}

export function announceUndo(task: DoctorDemoTask, restored: DemoTaskStatus): string {
  return `已撤销上一步演示操作，「${task.title}」恢复为${demoStatusLabels[restored]}。`
}

export function announceReset(count: number): string {
  return `已恢复演示数据，${count} 项待办回到初始演示状态。`
}

export function announceFilter(resultCount: number, total: number): string {
  return resultCount === total
    ? `当前显示全部 ${total} 项演示待办。`
    : `当前筛选下有 ${resultCount} 项待办，共 ${total} 项。`
}
