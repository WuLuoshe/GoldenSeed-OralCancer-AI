import { useEffect, useRef, useState } from 'react'
import { ArrowCounterClockwise, ArrowClockwise, Cube, Scan, Heartbeat, SpinnerGap, ArrowRight } from '@phosphor-icons/react'
import { Link } from 'react-router-dom'
export default function MedicalVisual({ compact = false }: { compact?: boolean }) {
  const host = useRef<HTMLDivElement>(null)
  const rotate = useRef<(angle: number) => void>(() => {})
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  useEffect(() => {
    let disposed = false
    let cleanup = () => {}
    async function init() {
      try {
        const [THREE, { GLTFLoader }] = await Promise.all([import('three'), import('three/addons/loaders/GLTFLoader.js')])
        if (disposed || !host.current) return
        const element = host.current
        const scene = new THREE.Scene()
        const camera = new THREE.PerspectiveCamera(34, 1, .1, 50)
        camera.position.set(.6, 2.6, 5.7)
        camera.lookAt(0, 0, 0)
        const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' })
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.7))
        renderer.setClearColor(0, 0)
        renderer.outputColorSpace = THREE.SRGBColorSpace
        renderer.domElement.setAttribute('aria-hidden', 'true')
        element.appendChild(renderer.domElement)
        const root = new THREE.Group()
        scene.add(root)
        scene.add(new THREE.AmbientLight(0xffffff, 2.4))
        const light = new THREE.DirectionalLight(0xffffff, 3.5)
        light.position.set(4, 8, 6); scene.add(light)
        const fill = new THREE.DirectionalLight(0xb3d7ff, 2)
        fill.position.set(-4, 2, -3); scene.add(fill)
        const draw = () => { if (!disposed) renderer.render(scene, camera) }
        const resize = () => {
          camera.aspect = element.clientWidth / Math.max(element.clientHeight, 1)
          camera.position.z = 5.7 / Math.max(.65, Math.min(1, camera.aspect))
          camera.updateProjectionMatrix()
          renderer.setSize(element.clientWidth, element.clientHeight)
          draw()
        }
        const observer = new ResizeObserver(resize); observer.observe(element)
        rotate.current = angle => { root.rotation.y += angle; draw() }
        const release = () => {
          observer.disconnect()
          root.traverse(object => { if (object instanceof THREE.Mesh) { object.geometry.dispose(); (Array.isArray(object.material) ? object.material : [object.material]).forEach(m => m.dispose()) } })
          renderer.dispose(); renderer.domElement.remove()
        }
        cleanup = release
        resize()
        const gltf = await new GLTFLoader().loadAsync('/assets/mouth-educational.glb')
        if (disposed) { gltf.scene.traverse(o => { if (o instanceof THREE.Mesh) { o.geometry.dispose(); (Array.isArray(o.material) ? o.material : [o.material]).forEach(m => m.dispose()) } }); return }
        const model = gltf.scene
        const omitted: import('three').Object3D[] = []
        model.traverse(object => {
          if (/gland|buccal|frenulum|papillae/i.test(object.name)) omitted.push(object)
        })
        omitted.forEach(object => {
          object.removeFromParent()
          if (object instanceof THREE.Mesh) {
            object.geometry.dispose()
            ;(Array.isArray(object.material) ? object.material : [object.material]).forEach(m => m.dispose())
          }
        })
        const box = new THREE.Box3().setFromObject(model)
        const center = box.getCenter(new THREE.Vector3())
        const size = box.getSize(new THREE.Vector3())
        const scale = 3.25 / Math.max(size.x, size.y, size.z)
        model.position.sub(center); model.scale.setScalar(scale); model.position.multiplyScalar(scale)
        model.traverse(object => {
          if (object instanceof THREE.Mesh) {
            object.geometry.computeVertexNormals()
            const name = object.name.toLowerCase()
            const teeth = name.includes('teeth')
            const tongue = name.includes('tongue') || name.includes('papillae')
            const outer = name.includes('buccal')
            const old = Array.isArray(object.material) ? object.material : [object.material]
            old.forEach(m => m.dispose())
            object.material = new THREE.MeshStandardMaterial({
              color: teeth ? '#f5f3ee' : tongue ? '#dca8a5' : '#afc6e2',
              roughness: .48, metalness: .03, transparent: outer, opacity: outer ? .12 : 1,
              depthWrite: !outer, side: THREE.DoubleSide
            })
          }
        })
        root.add(model); root.rotation.y = -.12; root.rotation.x = 0
        draw(); setStatus('ready')
      } catch { if (!disposed) setStatus('error') }
    }
    init()
    return () => { disposed = true; rotate.current = () => {}; cleanup() }
  }, [])
  return <div className={'medical-visual' + (compact ? ' visual-compact' : '')}>
    <div className="visual-label"><span className="status-dot" /> 医学三维示意 <span className="visual-demo">教育模型</span></div>
    <div ref={host} className="model-canvas" role="img" aria-label="公开授权口腔解剖模型，展示牙列及口腔软组织，非患者影像，非 AI 结果"/>
    {status === 'loading' && <div className="model-loading" role="status"><SpinnerGap className="spin" size={24}/><span>正在加载口腔结构示意…</span></div>}
    {status === 'error' && <div className="model-fallback"><img src="/assets/mouth-anatomy.png" alt="BruceBlaus 绘制的口腔解剖教育示意"/><span>三维视图暂不可用，已显示解剖示意图。</span></div>}
    {!compact && <><Link to="/care/screening" className="floating-card floating-screen"><span className="float-icon"><Scan size={23}/></span><span><strong>癌前筛查</strong><small>影像与动态追踪 · 演示</small></span><span className="demo-label">演示内容</span></Link><Link to="/care/diagnosis" className="floating-card floating-ct"><span className="float-icon"><Cube size={23}/></span><span><strong>CT 三维影像</strong><small>多源信息协同 · 演示内容</small></span><ArrowRight size={16}/></Link><Link to="/care/rehabilitation" className="floating-card floating-recovery"><span className="float-icon"><Heartbeat size={23}/></span><span><strong>康复随访</strong><small>连接院内与日常 · 演示</small></span><span className="demo-label">演示内容</span></Link></>}
    <div className="visual-bottom"><span>HRA 口腔解剖参考模型 · 非诊断影像</span><div className="model-controls"><button className="icon-button" disabled={status !== 'ready'} aria-label="向左旋转医学示意模型" onClick={() => rotate.current(-.3)}><ArrowCounterClockwise size={17}/></button><button className="icon-button" disabled={status !== 'ready'} aria-label="向右旋转医学示意模型" onClick={() => rotate.current(.3)}><ArrowClockwise size={17}/></button></div></div>
  </div>
}

