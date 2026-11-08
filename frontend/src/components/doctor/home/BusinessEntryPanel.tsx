import { Link } from 'react-router-dom'
import { ArrowRight } from '@phosphor-icons/react'
import { doctorBusinessEntries } from '../../../data/doctorHomeDemo'
import { doctorModulePath } from '../../../data/doctorNavMeta'
import { stageIcons } from './doctorHomeIcons'

// 三大业务入口。三项在第一批里都已有合法的 ?module= 规划中说明面板，
// 因此这里使用真实导航，不新建业务路由，也不把未实现的功能伪装成已开放（任务书 9.2）。
// 三个入口共用同一结构与描边按钮外观，只用图标区分，不做三张装饰过度的营销卡片。
export default function BusinessEntryPanel() {
  return (
    <section className="dw-panel dw-home__entries" aria-labelledby="dw-home-entries-title">
      <div className="dw-home__panel-head">
        <h2 className="dw-panel-title" id="dw-home-entries-title">业务入口</h2>
        <span className="dw-home__panel-tag">规划中</span>
      </div>

      <ul className="dw-home__entry-list">
        {doctorBusinessEntries.map(entry => {
          const EntryIcon = stageIcons[entry.stage]
          return (
            <li key={entry.moduleId}>
              <Link className="dw-home__entry" to={doctorModulePath(entry.moduleId)}>
                <span className="dw-home__entry-icon" aria-hidden="true"><EntryIcon size={19} /></span>
                <span className="dw-home__entry-text">
                  <span className="dw-home__entry-title">
                    {entry.title}
                    <span className="dw-planned-tag">规划中</span>
                  </span>
                  <span className="dw-home__entry-summary">{entry.summary}</span>
                </span>
                <ArrowRight size={17} aria-hidden="true" className="dw-home__entry-arrow" />
              </Link>
            </li>
          )
        })}
      </ul>

      <p className="dw-caption">
        以上为产品规划方向，不代表对应功能已经实现。点击进入规划中说明，不进入真实业务页面。
      </p>
    </section>
  )
}
