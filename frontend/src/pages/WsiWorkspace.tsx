import { useEffect, useRef, useState } from 'react'
import type { PointerEvent } from 'react'
import { createPortal } from 'react-dom'
import { useSearchParams } from 'react-router-dom'
import { Hand, Minus, Plus, RectangleDashed, SignOut } from '@phosphor-icons/react'
import OpenSeadragon from 'openseadragon'
import './wsi-workspace.css'

type Dataset = 'CAMELYON' | 'ACROBAT' | 'BCNB'
type Slide = { id: string, dataset: Dataset, name: string }
type SlideInfo = { width: number, height: number, tile_size: number, overlap: number, max_level: number }
type Box = { x: number, y: number, width: number, height: number }
type Mark = Box & { id: string }

const sources: Record<Dataset, { tissue: string, link: string }> = {
  CAMELYON: { tissue: '乳腺癌相关淋巴结 H&E 切片', link: 'https://camelyon17.grand-challenge.org/Data/' },
  ACROBAT: { tissue: '乳腺手术标本 H&E / IHC 切片', link: 'https://researchdata.se/en/catalogue/dataset/2022-190-1' },
  BCNB: { tissue: '乳腺穿刺组织切片', link: 'https://bupt-ai-cz.github.io/BCNB/' },
}

const libraryUrl = '/v1/wsi/slides'

async function getJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  if (!response.ok) throw new Error(String(response.status))
  return response.json()
}

function getMarks(key: string, { width, height }: Pick<SlideInfo, 'width' | 'height'>): Mark[] {
  const value: unknown = JSON.parse(localStorage.getItem(key) ?? '[]')
  if (!Array.isArray(value)) return []
  return value.filter(mark => mark && typeof mark.id === 'string'
    && [mark.x, mark.y, mark.width, mark.height].every(Number.isSafeInteger)
    && mark.x >= 0 && mark.y >= 0 && mark.width > 0 && mark.height > 0
    && mark.x + mark.width <= width && mark.y + mark.height <= height)
}

export default function WsiWorkspace({ onExit }: { onExit: () => void }) {
  const [slides, setSlides] = useState<Slide[]>([])
  const [params, setParams] = useSearchParams()
  const [status, setStatus] = useState('正在获取切片目录…')
  const [attempt, setAttempt] = useState(0)
  const slide = slides.find(item => item.id === params.get('slide')) ?? slides[0]

  useEffect(() => {
    const controller = new AbortController()
    getJson<Slide[]>(libraryUrl, controller.signal).then(items => {
      setSlides(items)
      setStatus(items.length ? '' : '切片库为空。配置公开切片目录后，刷新切片库。')
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('切片库连接失败。确认 Python 后端已启动，再刷新切片库。')
    })
    return () => controller.abort()
  }, [attempt])

  return <main className="wsi-page" id="main-content">
    <header className="wsi-header">
      <div><p>乳腺肿瘤全程管理平台</p><h1>病理切片工作台</h1></div>
      <button type="button" onClick={onExit}><SignOut size={17}/>退出演示</button>
    </header>
    <section className="wsi-library" aria-label="公开切片库">
      <label>公开切片
        <select value={slide?.id ?? ''} onChange={event => setParams({ slide: event.target.value }, { replace: true })} disabled={!slides.length}>
          {!slides.length && <option value="">暂无切片</option>}
          {slides.map(item => <option key={item.id} value={item.id}>{item.dataset} / {item.name}</option>)}
        </select>
      </label>
      <button type="button" onClick={() => { setStatus('正在获取切片目录…'); setAttempt(value => value + 1) }}>刷新切片库</button>
      {slide && <a href={sources[slide.dataset].link} target="_blank" rel="noreferrer">数据来源</a>}
    </section>
    {status && <p className="wsi-message" role="status">{status}</p>}
    {slide && <SlideViewer key={slide.id + '/' + attempt} slide={slide}/>}
  </main>
}

function SlideViewer({ slide }: { slide: Slide }) {
  const url = libraryUrl + '/' + slide.dataset + '/' + slide.id
  const storageKey = 'breast-wsi:marks:v1:' + slide.id
  const host = useRef<HTMLDivElement>(null)
  const viewer = useRef<OpenSeadragon.Viewer | null>(null)
  const drag = useRef<{ pointerId: number, start: OpenSeadragon.Point, clientX: number, clientY: number } | null>(null)
  const [info, setInfo] = useState<SlideInfo>()
  const [overlay, setOverlay] = useState<HTMLDivElement>()
  const [marks, setMarks] = useState<Mark[]>([])
  const [draft, setDraft] = useState<Box>()
  const [drawing, setDrawing] = useState(false)
  const [active, setActive] = useState('')
  const [saving, setSaving] = useState(false)
  const [zoom, setZoom] = useState(1)
  const [status, setStatus] = useState('正在打开切片…')
  const [tileFailed, setTileFailed] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const element = host.current
    if (!element) return
    getJson<SlideInfo>(url, controller.signal).then(metadata => {
      if (controller.signal.aborted) return
      setInfo(metadata)
      try {
        setMarks(getMarks(storageKey, metadata))
      } catch {
        setStatus('无法读取本机标注。')
      }

      const instance = OpenSeadragon({
        element, showNavigationControl: false, showNavigator: true,
        navigatorPosition: 'BOTTOM_RIGHT', navigatorSizeRatio: 0.18, navigatorMaintainSizeRatio: true,
        animationTime: 0.25, imageLoaderLimit: 6, maxZoomPixelRatio: 1,
        visibilityRatio: 0.65, constrainDuringPan: true,
      })
      viewer.current = instance
      const overlayElement = document.createElement('div')
      overlayElement.className = 'wsi-overlay'
      instance.addHandler('open', () => {
        const bounds = instance.world.getItemAt(0).getBounds()
        instance.addOverlay({ element: overlayElement, location: bounds, checkResize: false })
        setOverlay(overlayElement)
        setStatus(message => message === '正在打开切片…' ? '' : message)
      })
      instance.addHandler('viewport-change', () => {
        const viewport = instance.viewport
        setZoom(viewport.getZoom(true) / viewport.getHomeZoom())
      })
      instance.addHandler('open-failed', () => setStatus('无法打开切片。请刷新切片库重试。'))
      instance.addHandler('tile-load-failed', () => setTileFailed(true))
      const tileSource = new OpenSeadragon.TileSource({
        width: metadata.width, height: metadata.height, tileSize: metadata.tile_size,
        tileOverlap: metadata.overlap, maxLevel: metadata.max_level,
      })
      tileSource.getTileUrl = (level, column, row) => url + '/tiles/' + level + '/' + column + '_' + row + '.jpg'
      instance.open({ tileSource })
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('切片读取失败。检查文件格式及 OpenSlide 安装后，刷新切片库。')
    })
    const sync = (event: StorageEvent) => {
      if (event.key !== storageKey && event.key !== null) return
      const image = viewer.current?.world.getItemAt(0)?.getContentSize()
      if (!image) return
      try {
        setMarks(getMarks(storageKey, { width: image.x, height: image.y }))
      } catch {
        setStatus('无法读取其他页面保存的标注。')
      }
    }
    window.addEventListener('storage', sync)
    return () => {
      controller.abort()
      window.removeEventListener('storage', sync)
      viewer.current?.destroy()
      viewer.current = null
    }
  }, [storageKey, url])

  function imagePoint(event: PointerEvent<HTMLDivElement>) {
    const instance = viewer.current!
    const area = event.currentTarget.getBoundingClientRect()
    const pixel = new OpenSeadragon.Point(event.clientX - area.left, event.clientY - area.top)
    const point = instance.world.getItemAt(0).viewportToImageCoordinates(instance.viewport.pointFromPixel(pixel, true), true)
    return new OpenSeadragon.Point(
      Math.max(0, Math.min(info!.width, Math.round(point.x))),
      Math.max(0, Math.min(info!.height, Math.round(point.y))),
    )
  }

  function moveBox(event: PointerEvent<HTMLDivElement>) {
    if (drag.current?.pointerId !== event.pointerId) return
    const { start } = drag.current
    const end = imagePoint(event)
    const box = { x: Math.min(start.x, end.x), y: Math.min(start.y, end.y),
      width: Math.abs(start.x - end.x), height: Math.abs(start.y - end.y) }
    setDraft(box)
    return box
  }

  function stopDrawing() {
    drag.current = null
    setDrawing(false)
    setDraft(undefined)
  }

  async function save(newMark?: Mark, deletedId?: string) {
    setSaving(true)
    try {
      await navigator.locks.request(storageKey, () => {
        const next = getMarks(storageKey, info!).filter(mark => mark.id !== deletedId)
        if (newMark && !next.some(mark => mark.id === newMark.id)) next.push(newMark)
        localStorage.setItem(storageKey, JSON.stringify(next))
        setMarks(next)
      })
      setStatus(newMark ? '标注已保存。' : '标注已删除。')
      if (newMark) {
        setActive(newMark.id)
        setDraft(undefined)
      } else {
        setActive(current => current === deletedId ? '' : current)
      }
    } catch {
      setStatus('标注保存失败。请检查浏览器存储设置后重试。')
    } finally {
      setSaving(false)
    }
  }

  function zoomBy(factor: number) {
    const viewport = viewer.current!.viewport
    viewport.zoomBy(factor)
    viewport.applyConstraints()
  }

  function locate(mark: Mark) {
    setActive(mark.id)
    const instance = viewer.current!
    const box = instance.world.getItemAt(0).imageToViewportRectangle(mark.x, mark.y, mark.width, mark.height)
    instance.viewport.fitBoundsWithConstraints(new OpenSeadragon.Rect(box.x - box.width / 4, box.y - box.height / 4, box.width * 1.5, box.height * 1.5))
  }

  return <div className="wsi-grid">
    <section className="wsi-reader" aria-label="切片阅览">
      <div className="wsi-reader-info">
        <strong>{slide.name}</strong><span>{sources[slide.dataset].tissue}</span>
      </div>
      <div className="wsi-toolbar" aria-label="切片工具">
        <div className="wsi-tool-group">
          <button type="button" disabled={!overlay} aria-pressed={!drawing} onClick={() => { if (drawing) stopDrawing() }}><Hand size={17}/>浏览</button>
          <button type="button" disabled={!overlay || Boolean(draft && !drawing)} aria-pressed={drawing} onClick={() => setDrawing(true)}><RectangleDashed size={18}/>框选</button>
        </div>
        <div className="wsi-tool-group">
          <button type="button" disabled={!overlay || drawing} aria-label="缩小" onClick={() => zoomBy(0.5)}><Minus size={17}/></button>
          <output aria-label="相对全览缩放" aria-live="off">{zoom.toFixed(1)}×</output>
          <button type="button" disabled={!overlay || drawing} aria-label="放大" onClick={() => zoomBy(2)}><Plus size={17}/></button>
          <button type="button" disabled={!overlay || drawing} onClick={() => viewer.current!.viewport.goHome()}>全览</button>
        </div>
      </div>
      <div className="wsi-stage">
        <div className="wsi-canvas" ref={host}/>
        {!overlay && <p className="wsi-stage-message" role="status">{status}</p>}
        {drawing && <div className="wsi-draw-area"
          onPointerDown={event => {
            if (!event.isPrimary || event.button !== 0 || drag.current) return
            event.currentTarget.setPointerCapture(event.pointerId)
            drag.current = { pointerId: event.pointerId, start: imagePoint(event), clientX: event.clientX, clientY: event.clientY }
          }}
          onPointerMove={moveBox}
          onPointerUp={event => {
            const current = drag.current
            if (!current || current.pointerId !== event.pointerId) return
            const box = moveBox(event)
            drag.current = null
            if (!box?.width || !box.height || Math.min(Math.abs(event.clientX - current.clientX), Math.abs(event.clientY - current.clientY)) < 4) {
              setDraft(undefined)
              return
            }
            setDrawing(false)
          }}
          onLostPointerCapture={event => {
            if (drag.current?.pointerId !== event.pointerId) return
            drag.current = null
            setDraft(undefined)
          }}
        />}
      </div>
      <div className="wsi-reader-footer">
        {drawing ? '在组织区域拖动鼠标或手指框选。' : '滚轮缩放，拖动平移，点右下角缩略图定位。'}
        {info && <span>{info.width.toLocaleString()} × {info.height.toLocaleString()} px</span>}
      </div>
      {tileFailed && <p role="status" className="wsi-message">部分图像加载失败。可刷新切片库重试。</p>}
    </section>
    <aside className="wsi-marks" aria-label="人工标注">
      <h2>人工标注 <span>{marks.length}</span></h2>
      <p>标注随切片保存在当前浏览器。</p>
      {!marks.length && <p className="wsi-empty">选择「框选」后，在切片上拖出矩形。</p>}
      {marks.length > 0 && <ul>{marks.map(mark => <li key={mark.id}>
        <button type="button" disabled={!overlay || drawing} aria-pressed={active === mark.id} onClick={() => locate(mark)}>定位框选<span>{mark.x}, {mark.y} px</span></button>
        <button type="button" disabled={saving} aria-label={'删除框选 ' + mark.x + ', ' + mark.y} onClick={() => save(undefined, mark.id)}>删除</button>
      </li>)}</ul>}
      {(drawing || draft) && <div className="wsi-draft">
        <button type="button" onClick={stopDrawing}>取消框选</button>
        <button className="wsi-save" type="button" disabled={drawing || !draft || saving} onClick={() => save({ ...draft!, id: crypto.randomUUID() })}>保存框选</button>
      </div>}
      {overlay && <p className="wsi-mark-status" role="status">{status}</p>}
    </aside>
    {overlay && info && createPortal(
      <svg width="100%" height="100%" viewBox={'0 0 ' + info.width + ' ' + info.height} preserveAspectRatio="none" aria-hidden="true">
        {marks.map(mark => <rect key={mark.id} x={mark.x} y={mark.y} width={mark.width} height={mark.height}
          className={active === mark.id ? 'wsi-selected-mark' : ''} vectorEffect="non-scaling-stroke"/>)}
        {draft && <rect x={draft.x} y={draft.y} width={draft.width} height={draft.height} className="wsi-draft-mark" vectorEffect="non-scaling-stroke"/>}
      </svg>, overlay)}
  </div>
}
