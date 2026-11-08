import { useCallback, useMemo, useRef, useState } from 'react'
import OverviewHeader from './home/OverviewHeader'
import DoctorStats from './home/DoctorStats'
import DoctorTaskPanel from './home/DoctorTaskPanel'
import PatientActivity from './home/PatientActivity'
import RecentPatients from './home/RecentPatients'
import PatientDistribution from './home/PatientDistribution'
import BusinessEntryPanel from './home/BusinessEntryPanel'
import { doctorDemoTasks } from '../../data/doctorHomeDemo'
import type { DoctorDemoTask, TaskKindId } from '../../data/doctorHomeDemo'
import {
  announceDone,
  announceFilter,
  announceReset,
  announceStart,
  announceUndo,
  applyStatusChange,
  computeStats,
  computeSummary,
  countByKind,
  initialTaskStatuses,
  nextDemoStatus,
  resetTaskStatuses,
  statusOf,
  undoStatusChange,
  visibleTasks
} from '../../services/doctorHomeModel'
import type { TaskFilter, TaskKindFilter, TaskStatusFilter, TaskStatusMap, UndoEntry } from '../../services/doctorHomeModel'
import '../../styles/doctor-home.css'

// 医生工作台首页（第二批）。替换第一批的临时占位组件，保持默认导出、无 props。
//
// 本组件只负责组合与持有页面状态；数据在 data/doctorHomeDemo.ts，
// 筛选/排序/统计/状态推进/撤销等纯逻辑在 services/doctorHomeModel.ts。
// 不接入后端、不调用 API，任务状态只存在于本页 React 状态中，刷新即恢复初始演示值。
export default function DoctorHome() {
  const [statuses, setStatuses] = useState<TaskStatusMap>(() => initialTaskStatuses())
  const [undoEntry, setUndoEntry] = useState<UndoEntry | null>(null)
  const [filter, setFilter] = useState<TaskFilter>({ kind: 'all', status: 'all' })
  const [announcement, setAnnouncement] = useState('')
  const taskPanelRef = useRef<HTMLElement>(null)

  const kindCounts = useMemo(() => countByKind(), [])
  const stats = useMemo(() => computeStats(doctorDemoTasks, statuses), [statuses])
  const summary = useMemo(() => computeSummary(doctorDemoTasks, statuses), [statuses])
  const tasks = useMemo(() => visibleTasks(doctorDemoTasks, statuses, filter), [statuses, filter])

  // 单步推进演示状态：待处理 → 处理中 → 已处理（演示）。
  // 只改这一层，医学审核状态是数据文件里的冻结常量，这里不触碰（任务书 5.9）。
  const advance = useCallback((task: DoctorDemoTask) => {
    const next = nextDemoStatus(statusOf(task.id, statuses))
    if (!next) return
    const result = applyStatusChange(statuses, task.id, next)
    if (!result) return
    setStatuses(result.statuses)
    setUndoEntry(result.undo)
    setAnnouncement(next === 'in-progress' ? announceStart(task) : announceDone(task))
  }, [statuses])

  // 只保留最近一次可撤销操作；撤销后统计随状态表一起恢复（任务书 5.7、5.8）。
  const undo = useCallback(() => {
    if (!undoEntry) return
    const restored = undoStatusChange(statuses, undoEntry)
    if (!restored) return
    const task = doctorDemoTasks.find(item => item.id === undoEntry.taskId)
    setStatuses(restored)
    setUndoEntry(null)
    if (task) setAnnouncement(announceUndo(task, undoEntry.from))
  }, [statuses, undoEntry])

  const reset = useCallback(() => {
    setStatuses(resetTaskStatuses())
    setUndoEntry(null)
    setAnnouncement(announceReset(doctorDemoTasks.length))
  }, [])

  const applyFilter = useCallback((next: TaskFilter) => {
    setFilter(next)
    const result = visibleTasks(doctorDemoTasks, statuses, next)
    setAnnouncement(announceFilter(result.length, doctorDemoTasks.length))
  }, [statuses])

  const onKindFilter = useCallback((kind: TaskKindFilter) => {
    applyFilter({ kind, status: filter.status })
  }, [applyFilter, filter.status])

  const onStatusFilter = useCallback((status: TaskStatusFilter) => {
    applyFilter({ kind: filter.kind, status })
  }, [applyFilter, filter.kind])

  const onClearFilters = useCallback(() => {
    applyFilter({ kind: 'all', status: 'all' })
  }, [applyFilter])

  // 点击统计格：把待办筛选切到对应类型并把焦点移到任务面板（真实操作，不是装饰）。
  const onSelectKind = useCallback((kind: TaskKindId) => {
    applyFilter({ kind, status: 'all' })
    requestAnimationFrame(() => taskPanelRef.current?.focus({ preventScroll: false }))
  }, [applyFilter])

  return (
    <div className="dw-home">
      <OverviewHeader summary={summary} />
      <DoctorStats stats={stats} onSelectKind={onSelectKind} />

      <div className="dw-home__body">
        <div className="dw-home__main">
          <DoctorTaskPanel
            tasks={tasks}
            statuses={statuses}
            filter={filter}
            kindCounts={kindCounts}
            totalCount={doctorDemoTasks.length}
            undoneCount={summary.total}
            announcement={announcement}
            undoAvailable={undoEntry !== null}
            onKindFilter={onKindFilter}
            onStatusFilter={onStatusFilter}
            onAdvance={advance}
            onUndo={undo}
            onReset={reset}
            onClearFilters={onClearFilters}
            panelRef={taskPanelRef}
          />
        </div>

        <div className="dw-home__aside">
          <PatientActivity />
          <RecentPatients />
          <PatientDistribution />
          <BusinessEntryPanel />
        </div>
      </div>
    </div>
  )
}
