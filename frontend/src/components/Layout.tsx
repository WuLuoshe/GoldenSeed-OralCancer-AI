import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { ArrowRight, ArrowUp, List, X } from '@phosphor-icons/react'
import Brand from './Brand'
import { navigation } from '../data/content'
import '../styles/portal-round2.css'
export function Header() {
  const { pathname, hash } = useLocation()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState('overview')
  useEffect(() => { setOpen(false) }, [pathname, hash])
  useEffect(() => {
    if (pathname !== '/') return
    const observer = new IntersectionObserver(entries => {
      const entry = entries.filter(item => item.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0]
      if (entry) setActive(entry.target.id)
    }, { rootMargin: '-80px 0px -40% 0px', threshold: [0, .2, .5] })
    navigation.forEach(item => { const el = document.getElementById(item.id); if (el) observer.observe(el) })
    return () => observer.disconnect()
  }, [pathname])
  return <header className="site-header"><div className="container header-inner"><Brand />
    <button className="icon-button menu-toggle" aria-label={open ? '关闭导航' : '打开导航'} aria-expanded={open} aria-controls="main-navigation" onClick={() => setOpen(!open)}>{open ? <X /> : <List />}</button>
    <nav id="main-navigation" className={open ? 'main-navigation is-open' : 'main-navigation'} aria-label="主导航">
      {navigation.map(item => <Link key={item.id} className={(pathname === '/' ? active === item.id : pathname === item.path) ? 'nav-link active' : 'nav-link'} aria-current={(pathname === '/' ? active === item.id : pathname === item.path) ? 'page' : undefined} to={pathname === '/' ? '/#' + item.id : item.path}>{item.label}</Link>)}
      <Link className="button button-small" to="/login">登录入口 <ArrowRight size={16} /></Link>
    </nav>
  </div></header>
}
export function Footer() {
  return <footer className="site-footer"><div className="container"><div className="footer-main"><div className="footer-brand"><Brand /><p>以医学为基础，以 AI 为驱动。<br />连接口腔癌全周期健康管理。</p><span className="caption">大学生竞赛科研原型</span></div><div><h2>探索平台</h2><Link to="/platform">平台概览</Link><Link to="/technology">AI 技术</Link><Link to="/research">科研创新</Link></div><div><h2>与我们连接</h2><Link to="/about">团队与项目</Link><p>联系方式 · 待补充</p><Link to="/credits">素材来源与授权</Link></div><div className="footer-action"><h2>开启演示体验</h2><Link to="/login" className="button button-secondary">进入系统 <ArrowRight size={17}/></Link><button className="text-button" onClick={() => window.scrollTo({ top: 0, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })}>返回顶部 <ArrowUp size={16}/></button></div></div><div className="footer-bottom"><span>© {new Date().getFullYear()} 口腔智护 · OralCare Intelligence</span><span>科研演示用途，不用于临床决策</span></div></div></footer>
}
export function PageEffects() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    const title: Record<string, string> = {
      '/': '平台首页', '/platform': '平台概览', '/technology': 'AI 技术', '/research': '科研创新', '/about': '关于我们', '/credits': '素材来源与授权',
      '/care/screening': '癌前智能筛查', '/care/diagnosis': '癌中辅助诊疗', '/care/rehabilitation': '癌后康复管理'
    }
    document.title = (title[pathname.replace(/\/+$/, '') || '/'] || '页面未找到') + ' · 口腔智护'
    if (hash) {
      requestAnimationFrame(() => document.getElementById(hash.slice(1))?.scrollIntoView())
    } else {
      window.scrollTo(0, 0)
      requestAnimationFrame(() => document.querySelector<HTMLElement>('main')?.focus({ preventScroll: true }))
    }
  }, [pathname, hash])
  return null
}
export default function Layout() {
  return <div className="public-site"><a className="skip-link" href="#main-content">跳到主要内容</a><PageEffects/><Header/><Outlet/><Footer/></div>
}

