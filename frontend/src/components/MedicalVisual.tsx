import { useEffect, useRef, useState } from 'react'
import { ArrowCounterClockwise, ArrowClockwise, Cube, Scan, Heartbeat, SpinnerGap, ArrowRight } from '@phosphor-icons/react'
import { Link } from 'react-router-dom'
import type { OralParticleRegion } from './oralParticles'
const emptyRegions: readonly OralParticleRegion[] = []
export default function MedicalVisual({ compact = false, particleRegions = emptyRegions }: { compact?: boolean; particleRegions?: readonly OralParticleRegion[] }) {
  const host = useRef<HTMLDivElement>(null)
  const rotate = useRef<(angle: number) => void>(() => {})
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  useEffect(() => {
    setStatus('loading')
    let disposed = false
    let cleanup = () => {}
    async function init() {
      try {
        const [THREE, { GLTFLoader }, { createOralParticles }] = await Promise.all([import('three'), import('three/addons/loaders/GLTFLoader.js'), import('./oralParticles')])
        if (disposed || !host.current) return
        const element = host.current
        const scene = new THREE.Scene()
        // 偏正面的 3/4 视角：上下牙列与咬合线都清楚，也不至于正对镜头显得平板（FE-04）。
        const camera = new THREE.PerspectiveCamera(34, 1, .1, 50)
        camera.position.set(1.1, .32, 5.6)
        camera.lookAt(0, 0, 0)
        const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' })
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.7))
        renderer.setClearColor(0, 0)
        renderer.outputColorSpace = THREE.SRGBColorSpace
        // 旧配置没有色调映射，环境光 2.4 + 主光 3.5 直接把牙面打爆；ACES 把高光压回釉质质感。
        renderer.toneMapping = THREE.ACESFilmicToneMapping
        renderer.toneMappingExposure = 1.05
        renderer.domElement.setAttribute('aria-hidden', 'true')
        element.appendChild(renderer.domElement)
        const root = new THREE.Group()
        scene.add(root)
        let frame = 0
        let particles: ReturnType<typeof createOralParticles> | undefined
        const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
        let visible = true
        // 柔和半球光做环境底，暖白主光塑形，弱冷边缘光把模型从浅底上分离；
        // 不再使用高强度蓝色补光，那是整体偏蓝过曝的主要来源。
        scene.add(new THREE.HemisphereLight(0xf5f8fc, 0xd9e2ec, .95))
        const light = new THREE.DirectionalLight(0xfff6ea, 1.55)
        light.position.set(3.2, 4.6, 4.2); scene.add(light)
        const fill = new THREE.DirectionalLight(0xe4edf7, .5)
        fill.position.set(-3.5, 2.2, -3); scene.add(fill)
        const draw = () => { if (!disposed) renderer.render(scene, camera) }
        const resize = () => {
          camera.aspect = element.clientWidth / Math.max(element.clientHeight, 1)
          camera.position.z = 5.6 / Math.max(.65, Math.min(1, camera.aspect))
          camera.updateProjectionMatrix()
          renderer.setSize(element.clientWidth, element.clientHeight)
          draw()
        }
        const observer = new ResizeObserver(resize); observer.observe(element)
        const visibility = new IntersectionObserver(entries => { visible = entries[0]?.isIntersecting ?? false; resume() })
        visibility.observe(element)
        const animate = (time: number) => {
          frame = 0
          if (disposed || !visible || document.hidden || motion.matches) return
          particles?.update(time / 1000, renderer.getPixelRatio())
          draw()
          frame = requestAnimationFrame(animate)
        }
        function resume() {
          cancelAnimationFrame(frame)
          frame = 0
          if (disposed) return
          particles?.update(0, renderer.getPixelRatio())
          draw()
          if (visible && !document.hidden && !motion.matches) frame = requestAnimationFrame(animate)
        }
        document.addEventListener('visibilitychange', resume)
        motion.addEventListener('change', resume)
        rotate.current = angle => { root.rotation.y += angle; draw() }
        const release = () => {
          cancelAnimationFrame(frame)
          visibility.disconnect()
          document.removeEventListener('visibilitychange', resume)
          motion.removeEventListener('change', resume)
          particles?.dispose()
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
          // 略收一点比例，给三张演示浮卡留出呼吸空间，模型不再顶到卡片下面。
          const scale = 3.05 / Math.max(size.x, size.y, size.z)
        model.position.sub(center); model.scale.setScalar(scale); model.position.multiplyScalar(scale)
        model.traverse(object => {
          if (object instanceof THREE.Mesh) {
            object.geometry.computeVertexNormals()
            const name = object.name.toLowerCase()
              // 资产里的牙列节点叫 VH_F_tooth_row，旧判断只匹配 'teeth'，
              // 导致整排牙和牙龈一起落进默认的蓝灰材质（FE-04 实测问题）。
              const teeth = name.includes('teeth') || name.includes('tooth')
              const gums = name.includes('gingiva') || name.includes('ginviva')
            const tongue = name.includes('tongue') || name.includes('papillae')
            const old = Array.isArray(object.material) ? object.material : [object.material]
            old.forEach(m => m.dispose())
              if (teeth) {
                // 象牙白釉质：clearcoat 给一层薄而柔和的高光，不做镜面反射。
                object.material = new THREE.MeshPhysicalMaterial({
                  color: '#ece4d4', roughness: .34, metalness: 0,
                  clearcoat: .35, clearcoatRoughness: .3, side: THREE.DoubleSide
                })
              } else if (gums) {
                // 低饱和自然粉，柔和健康，不红润不荧光。
                object.material = new THREE.MeshStandardMaterial({
                  color: '#bd9793', roughness: .58, metalness: 0, side: THREE.DoubleSide
                })
              } else if (tongue) {
                object.material = new THREE.MeshStandardMaterial({
                  color: '#b97674', roughness: .62, metalness: 0, side: THREE.DoubleSide
                })
              } else {
                // 腭部、颌部等支撑结构：冷白灰，与牙面形成层次而不是同色糊成一片。
                object.material = new THREE.MeshStandardMaterial({
                  color: '#c2ccd8', roughness: .6, metalness: 0, side: THREE.DoubleSide
                })
              }
          }
        })
          // 轻微后仰，把资产顶部的腭部切面转出主视线，弱化低模截面感。
          root.add(model); root.rotation.y = -.42; root.rotation.x = -.05
        // Region coordinates share the normalized anatomy's local space and rotate with it.
        // Empty by default until a real localization source supplies regions.
        particles = createOralParticles(model, particleRegions)
        root.add(particles.group)
        resume()
        draw(); setStatus('ready')
      } catch { if (!disposed) setStatus('error') }
    }
    init()
    return () => { disposed = true; rotate.current = () => {}; cleanup() }
  }, [particleRegions])
  return <div className={'medical-visual' + (compact ? ' visual-compact' : '')}>
    <div className="visual-label"><span className="status-dot" /> 医学三维示意 <span className="visual-demo">教育模型</span></div>
    <div ref={host} className="model-canvas" role="img" aria-label="公开授权口腔解剖模型，展示牙列及口腔软组织，非患者影像，非 AI 结果"/>
    {status === 'loading' && <div className="model-loading" role="status"><SpinnerGap className="spin" size={24}/><span>正在加载口腔结构示意…</span></div>}
    {status === 'error' && <div className="model-fallback"><img src="/assets/mouth-anatomy.png" alt="BruceBlaus 绘制的口腔解剖教育示意"/><span>三维视图暂不可用，已显示解剖示意图。</span></div>}
    {!compact && <><Link to="/care/screening" className="floating-card floating-screen"><span className="float-icon"><Scan size={23}/></span><span><strong>癌前筛查</strong><small>影像与动态追踪 · 演示</small></span><span className="demo-label">演示内容</span></Link><Link to="/care/diagnosis" className="floating-card floating-ct"><span className="float-icon"><Cube size={23}/></span><span><strong>CT 三维影像</strong><small>多源信息协同 · 演示内容</small></span><ArrowRight size={16}/></Link><Link to="/care/rehabilitation" className="floating-card floating-recovery"><span className="float-icon"><Heartbeat size={23}/></span><span><strong>康复随访</strong><small>连接院内与日常 · 演示</small></span><span className="demo-label">演示内容</span></Link></>}
    <div className="visual-bottom"><span>HRA 口腔解剖参考模型 · 非诊断影像</span><div className="model-controls"><button className="icon-button" disabled={status !== 'ready'} aria-label="向左旋转医学示意模型" onClick={() => rotate.current(-.3)}><ArrowCounterClockwise size={17}/></button><button className="icon-button" disabled={status !== 'ready'} aria-label="向右旋转医学示意模型" onClick={() => rotate.current(.3)}><ArrowClockwise size={17}/></button></div></div>
  </div>
}

