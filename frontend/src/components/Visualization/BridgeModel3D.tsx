import React, { Component, useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Environment, Grid, Lightformer, OrbitControls, RoundedBox } from '@react-three/drei'
import { Box3, Group, PerspectiveCamera, Vector3 } from 'three'
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib'
import type { BridgeDesignParams } from '@/types/bridge'
import BridgeAssembly from './BridgeAssembly'
import { buildBridgeGeometry, BRIDGE_NAMES, GIRDER_NAMES } from './bridgeGeometry'
import type { BridgeGeometry } from './bridgeGeometry'
import './BridgeModel3D.css'

type View = 'iso' | 'side' | 'front' | 'top'
type Setting = 'traffic' | 'grid' | 'rotate'
const VIEWS: { key: View; label: string }[] = [
  { key: 'iso', label: '透视' }, { key: 'side', label: '立面' },
  { key: 'front', label: '端视' }, { key: 'top', label: '俯视' },
]
const DIRECTIONS: Record<View, [number, number, number]> = {
  iso: [1, 0.58, 1.6], side: [0, 0.015, 1], front: [1, 0.015, 0], top: [0, 1, 0.001],
}

/** Fit the actual assembly, including towers, rather than assuming a low girder bridge. */
function CameraDirector({ model, view, reset, controls, rotate }: {
  model: React.RefObject<Group>; view: View; reset: number;
  controls: React.RefObject<OrbitControlsImpl>; rotate: boolean;
}) {
  const { camera, size, invalidate } = useThree()
  const destination = useRef(new Vector3())
  const center = useRef(new Vector3())
  const moving = useRef(false)
  const first = useRef(true)

  useEffect(() => {
    if (!model.current || !(camera instanceof PerspectiveCamera)) return
    model.current.updateWorldMatrix(true, true)
    const bounds = new Box3().setFromObject(model.current)
    if (bounds.isEmpty()) return
    const target = bounds.getCenter(new Vector3())
    const eye = new Vector3(...DIRECTIONS[view]).normalize()
    const right = new Vector3().crossVectors(new Vector3(0, 1, 0), eye).normalize()
    const up = new Vector3().crossVectors(eye, right).normalize()
    const tangent = Math.tan(camera.fov * Math.PI / 360)
    const aspect = Math.max(0.25, size.width / Math.max(size.height, 1))
    let distance = 8
    for (const x of [bounds.min.x, bounds.max.x]) {
      for (const y of [bounds.min.y, bounds.max.y]) {
        for (const z of [bounds.min.z, bounds.max.z]) {
          const p = new Vector3(x, y, z).sub(target)
          const depth = p.dot(eye)
          distance = Math.max(distance,
            depth + Math.abs(p.dot(right)) / (tangent * aspect),
            depth + Math.abs(p.dot(up)) / tangent)
        }
      }
    }
    destination.current.copy(target).addScaledVector(eye, distance * 1.22)
    center.current.copy(target)
    moving.current = true
    if (first.current) {
      camera.position.copy(destination.current)
      controls.current?.target.copy(target)
      camera.lookAt(target)
      first.current = false
    }
    invalidate()
  }, [model, camera, controls, size.width, size.height, view, reset, invalidate])

  useFrame((_, dt) => {
    if (moving.current && controls.current) {
      const fraction = 1 - Math.exp(-8 * Math.min(dt, 0.1))
      camera.position.lerp(destination.current, fraction)
      controls.current.target.lerp(center.current, fraction)
      controls.current.update()
      moving.current = camera.position.distanceTo(destination.current) > 0.015
      invalidate()
    }
    if (rotate) invalidate()
  })
  return null
}

/** A restrained architectural site model; procedural materials require no network assets. */
function Approach({ side, width, startY, endY }: { side: number; width: number; startY: number; endY: number }) {
  // A sloping approach, so the bridge deck doesn't terminate above an unrelated road.
  const vertices = useMemo(() => new Float32Array([
    side * 40.2, startY, -width / 2, side * 55, endY, -width / 2, side * 55, endY, width / 2,
    side * 40.2, startY, -width / 2, side * 55, endY, width / 2, side * 40.2, startY, width / 2,
  ]), [side, width, startY, endY])
  return <mesh receiveShadow>
    <bufferGeometry onUpdate={geometry => geometry.computeVertexNormals()}><bufferAttribute attach="attributes-position" args={[vertices, 3]} /></bufferGeometry>
    <meshStandardMaterial color="#858c82" roughness={0.98} side={2} />
  </mesh>
}

function Site({ g, studio }: { g: BridgeGeometry; studio: boolean }) {
  const roadWidth = g.width * g.scale
  const bankStart = 40.7
  const terrainY = g.clearance * g.scale * 0.35
  return (
    <group>
      <RoundedBox args={[112, 1.4, 48]} radius={0.65} smoothness={3} position={[0, -1.1, 0]} receiveShadow>
        <meshStandardMaterial color={studio ? '#deded7' : '#c6cfc1'} roughness={0.85} />
      </RoundedBox>
      {!studio && <>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.34, 0]} receiveShadow>
          <planeGeometry args={[82, 46]} />
          <meshStandardMaterial color="#6e9898" roughness={0.3} metalness={0.15} />
        </mesh>
        {[-1, 1].map(side => (
          <group key={side}>
            <RoundedBox args={[15, Math.max(0.6, terrainY), 47]} radius={0.3} smoothness={3}
              position={[side * (bankStart + 7.5), terrainY / 2 - 0.1, 0]} receiveShadow>
              <meshStandardMaterial color="#b0bd9f" roughness={0.96} />
            </RoundedBox>
            {/* Riverbank contour strips: readable terrain without noisy textures. */}
            {[0, 1, 2].map(i => <mesh key={i} position={[side * (bankStart + i * 0.9), -0.17 + i * 0.11, 0]} receiveShadow>
              <boxGeometry args={[0.75, 0.2, 45]} />
              <meshStandardMaterial color={i === 0 ? '#bbcab8' : '#a3b59b'} roughness={1} />
            </mesh>)}
            <Approach side={side} width={roadWidth * 0.92} startY={g.deckY * g.scale - 0.02} endY={terrainY + 0.02} />
          </group>
        ))}
        {/* Very subtle water lines; no animation cost when the viewport is idle. */}
        {Array.from({ length: 9 }, (_, i) => <mesh key={i} rotation={[-Math.PI / 2, 0, 0]}
          position={[-27 + (i % 3) * 21, -0.331, -17 + i * 4]}>
          <planeGeometry args={[7 + i % 4, 0.04]} />
          <meshBasicMaterial color="#a6c3bd" transparent opacity={0.18} />
        </mesh>)}
      </>}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.84, 0]} receiveShadow>
        <planeGeometry args={[1200, 1200]} />
        <meshStandardMaterial color="#e7e9e3" roughness={1} />
      </mesh>
    </group>
  )
}

class ViewportBoundary extends Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (this.state.failed) return <div className="bridge-viewer-error" role="alert">
      <strong>三维视图暂时无法加载</strong>
      <p>请检查显卡加速设置，或重新打开此页面。其余分析功能不受影响。</p>
    </div>
    return this.props.children
  }
}

const format = (n: number) => new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 }).format(n)

export default function BridgeModel3D({ params, height = 640 }: { params: BridgeDesignParams; height?: number }) {
  const geometry = useMemo(() => buildBridgeGeometry(params), [params])
  const [view, setView] = useState<View>('iso')
  const [reset, setReset] = useState(0)
  const [clay, setClay] = useState(false)
  const [studio, setStudio] = useState(false)
  const [settings, setSettings] = useState({ traffic: true, grid: false, rotate: false })
  const [expanded, setExpanded] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const model = useRef<Group>(null)
  const controls = useRef<OrbitControlsImpl>(null)

  useEffect(() => { setReset(n => n + 1) }, [geometry])
  useEffect(() => {
    const onChange = () => setExpanded(document.fullscreenElement === root.current)
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [])
  const toggle = (key: Setting) => setSettings(s => ({ ...s, [key]: !s[key] }))
  const fullscreen = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else if (root.current?.requestFullscreen) await root.current.requestFullscreen()
      else setExpanded(s => !s)
    } catch { setExpanded(s => !s) }
  }

  return (
    <section ref={root} className={`bridge-viewer${expanded ? ' is-expanded' : ''}`} style={{ height }}
      aria-label="桥梁三维方案展示">
      <header className="bridge-viewer-header">
        <div>
          <span className="bridge-eyebrow">MODEL STUDY / 三维方案</span>
          <h2>{BRIDGE_NAMES[geometry.bridgeType]}<span>结构与场地</span></h2>
        </div>
        <div className="bridge-viewer-actions">
          <button type="button" onClick={() => { setView('iso'); setReset(n => n + 1) }}>重置视角</button>
          <button type="button" onClick={fullscreen} aria-pressed={expanded}>{expanded ? '退出全屏' : '全屏查看'}</button>
        </div>
      </header>
      <div className="bridge-viewer-body">
        <aside className="bridge-inspector">
          <div className="bridge-inspector-section">
            <span className="bridge-section-label">方案参数</span>
            <dl>
              <div><dt>跨径布置</dt><dd>{geometry.spans.map(format).join(' + ')}<small>m</small></dd></div>
              <div><dt>总长</dt><dd>{format(geometry.length)}<small>m</small></dd></div>
              <div><dt>桥面宽度</dt><dd>{format(geometry.width)}<small>m</small></dd></div>
              <div><dt>梁高</dt><dd>{format(geometry.girderHeight)}<small>m</small></dd></div>
              <div><dt>梁型</dt><dd className="text">{GIRDER_NAMES[geometry.girderType]}</dd></div>
            </dl>
          </div>
          <fieldset className="bridge-inspector-section">
            <legend className="bridge-section-label">材质表达</legend>
            <div className="bridge-segmented">
              <button type="button" aria-pressed={!clay} onClick={() => setClay(false)}>实材</button>
              <button type="button" aria-pressed={clay} onClick={() => setClay(true)}>白模</button>
            </div>
          </fieldset>
          <fieldset className="bridge-inspector-section">
            <legend className="bridge-section-label">展示环境</legend>
            <div className="bridge-segmented">
              <button type="button" aria-pressed={!studio} onClick={() => setStudio(false)}>河岸</button>
              <button type="button" aria-pressed={studio} onClick={() => setStudio(true)}>摄影棚</button>
            </div>
          </fieldset>
          <div className="bridge-inspector-section bridge-switches">
            <span className="bridge-section-label">视图辅助</span>
            {(['traffic', 'grid', 'rotate'] as Setting[]).map(key => <label key={key}>
              <span>{{ traffic: '车辆尺度', grid: '参考网格', rotate: '自动环绕' }[key]}</span>
              <input type="checkbox" checked={settings[key]} onChange={() => toggle(key)} />
            </label>)}
          </div>
          <details className="bridge-assumptions">
            <summary>模型说明与假设</summary>
            <p>仅用于概念方案展示。缺省塔高、索距、墩高及细部采用示意值，不参与结构验算。</p>
            <ul>{geometry.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul>
          </details>
        </aside>
        <div className="bridge-stage">
          <div className="bridge-camera-tabs" role="group" aria-label="标准视角">
            {VIEWS.map(v => <button type="button" key={v.key} aria-pressed={view === v.key}
              onClick={() => { setView(v.key); setReset(n => n + 1) }}>{v.label}</button>)}
          </div>
          <ViewportBoundary key={geometry.bridgeType}>
            <Canvas shadows frameloop="demand" dpr={[1, 1.75]}
              camera={{ position: [90, 55, 125], fov: 34, near: 0.05, far: 1400 }}
              gl={{ antialias: true }}
              fallback={<div className="bridge-viewer-error">此设备未启用 WebGL，请开启图形硬件加速。</div>}>
              <color attach="background" args={['#e7e9e3']} />
              <ambientLight intensity={0.45} />
              <hemisphereLight args={['#ffffff', '#91a698', 0.85]} />
              <directionalLight position={[32, 65, 35]} intensity={2.4} color="#fff4de" castShadow
                shadow-mapSize={[2048, 2048]} shadow-camera-left={-75} shadow-camera-right={75}
                shadow-camera-top={65} shadow-camera-bottom={-65} shadow-camera-far={200}
                shadow-normalBias={0.035} shadow-bias={-0.00012} />
              <directionalLight position={[-40, 35, -25]} intensity={1.1} color="#c9dce9" />
              {/* Local light cards provide metal highlights, without downloading HDR files. */}
              <Environment resolution={128}>
                <Lightformer form="rect" intensity={2} position={[0, 40, 0]} rotation={[Math.PI / 2, 0, 0]} scale={[100, 60, 1]} />
                <Lightformer form="rect" intensity={1.4} position={[0, 15, 45]} scale={[90, 30, 1]} color="#fff3df" />
              </Environment>
              <group ref={model} scale={geometry.scale}>
                <BridgeAssembly geometry={geometry} clay={clay} traffic={settings.traffic} />
              </group>
              <Site g={geometry} studio={studio} />
              {settings.grid && <Grid position={[0, -0.33, 0]} args={[110, 48]} cellSize={5} sectionSize={20}
                cellColor="#7c9388" sectionColor="#5b7c6f" fadeDistance={140} infiniteGrid={false} />}
              <OrbitControls ref={controls} makeDefault enableDamping dampingFactor={0.08} rotateSpeed={0.5}
                autoRotate={settings.rotate} autoRotateSpeed={0.6} minDistance={6} maxDistance={500}
                minPolarAngle={0.001} maxPolarAngle={Math.PI * 0.495} />
              <CameraDirector model={model} controls={controls} view={view} reset={reset} rotate={settings.rotate} />
            </Canvas>
          </ViewportBoundary>
          <div className="bridge-stage-caption"><span>方案比例示意</span><span>拖动旋转 · 滚轮缩放 · 右键平移</span></div>
        </div>
      </div>
      <footer className="bridge-viewer-footer">
        <span><i />{clay ? '白模 · 形体研究' : '实材 · 方案展示'} / {studio ? '摄影棚环境' : '河岸场地'}</span>
        <span>显示参数与工程计算分离 · 未绘制部分不表示已验算</span>
      </footer>
    </section>
  )
}
