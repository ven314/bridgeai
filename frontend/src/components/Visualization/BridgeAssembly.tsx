import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import { RoundedBox } from '@react-three/drei'
import * as THREE from 'three'
import type { BridgeGeometry } from './bridgeGeometry'

type Point = [number, number, number]
type SectionPoint = [number, number] // z, y, in the bridge's cross-section

function usePalette(clay: boolean) {
  const palette = useMemo(() => {
    const material = (color: string, roughness = 0.72, metalness = 0.03) =>
      new THREE.MeshStandardMaterial({ color: clay ? '#ded9ce' : color,
        roughness: clay ? 0.88 : roughness, metalness: clay ? 0 : metalness })
    return {
      concrete: material('#e5e1d6'), recessed: material('#c8c5bb'),
      asphalt: material('#343b3d', 0.94), steel: material('#849896', 0.48, 0.5),
      cable: material('#adb9b5', 0.4, 0.6), bearing: material('#465053', 0.75),
      marking: material('#f0eee4', 0.85), yellow: material('#c8ad68', 0.82),
      car: material('#557e82', 0.43, 0.16), carWarm: material('#c08e69', 0.46, 0.12),
      glass: material('#354b53', 0.23, 0.3), tyre: material('#283033', 0.95),
    }
  }, [clay])
  useEffect(() => () => Object.values(palette).forEach((material) => material.dispose()), [palette])
  return palette
}
type Palette = ReturnType<typeof usePalette>

function Block({ position, size, material, radius = 0.06 }: {
  position: Point; size: Point; material: THREE.Material; radius?: number
}) {
  return (
    <RoundedBox position={position} args={size} radius={Math.min(radius, ...size.map((d) => d * 0.15))}
      smoothness={2} bevelSegments={1} material={material} castShadow receiveShadow />
  )
}

/** Cylinders are aligned from their native +Y axis to the exact 3D endpoints. */
function Member({ from, to, radius, material, square = false }: {
  from: Point; to: Point; radius: number; material: THREE.Material; square?: boolean
}) {
  const transform = useMemo(() => {
    const a = new THREE.Vector3(...from)
    const b = new THREE.Vector3(...to)
    const direction = b.clone().sub(a)
    const length = direction.length()
    return { length, midpoint: a.add(b).multiplyScalar(0.5),
      quaternion: new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0),
        length > 1e-8 ? direction.divideScalar(length) : new THREE.Vector3(0, 1, 0)) }
  }, [from[0], from[1], from[2], to[0], to[1], to[2]])
  if (transform.length <= 1e-8) return null
  return (
    <mesh position={transform.midpoint} quaternion={transform.quaternion} material={material} castShadow>
      {square ? <boxGeometry args={[radius * 2, transform.length, radius * 2]} />
        : <cylinderGeometry args={[radius, radius, transform.length, 10]} />}
    </mesh>
  )
}

/** Efficient repeated road markings and rail posts: one draw call per material. */
function Instances({ positions, size, material, shadow = false }: {
  positions: Point[]; size: Point; material: THREE.Material; shadow?: boolean
}) {
  const ref = useRef<THREE.InstancedMesh>(null)
  useLayoutEffect(() => {
    if (!ref.current) return
    const matrix = new THREE.Matrix4()
    positions.forEach((position, i) => ref.current!.setMatrixAt(i, matrix.makeTranslation(...position)))
    ref.current.instanceMatrix.needsUpdate = true
    ref.current.computeBoundingSphere()
  }, [positions])
  if (!positions.length) return null
  return (
    <instancedMesh ref={ref} args={[undefined, material, positions.length]} castShadow={shadow} receiveShadow>
      <boxGeometry args={size} />
    </instancedMesh>
  )
}

/** Rounded polygon corners, without bevels extending past the girder's endpoints. */
function outline<T extends THREE.Path>(path: T, points: SectionPoint[], rounding = 0.045): T {
  const vertices = points.map(([z, y]) => new THREE.Vector2(-z, y))
  vertices.forEach((v, i) => {
    const previous = vertices[(i + vertices.length - 1) % vertices.length]
    const next = vertices[(i + 1) % vertices.length]
    const r = Math.min(rounding, v.distanceTo(previous) * 0.15, v.distanceTo(next) * 0.15)
    const before = v.clone().lerp(previous, r / v.distanceTo(previous))
    const after = v.clone().lerp(next, r / v.distanceTo(next))
    if (i === 0) path.moveTo(before.x, before.y)
    else path.lineTo(before.x, before.y)
    path.quadraticCurveTo(v.x, v.y, after.x, after.y)
  })
  path.closePath()
  return path
}

function GirderSection({ g, m, start, length }: {
  g: BridgeGeometry; m: Palette; start: number; length: number
}) {
  const { shape, beamCount, spacing } = useMemo(() => {
    const h = g.girderHeight
    const count = Math.max(3, Math.min(16, Math.round(g.width / 2.1)))
    const spacing = (g.width - 0.8) / count
    const shape = new THREE.Shape()
    if (g.girderType.startsWith('BOX')) {
      const upper = g.width * 0.47
      const lower = g.width * 0.29
      const top = Math.min(0.3, h * 0.19)
      const bottom = Math.min(0.24, h * 0.16)
      outline(shape, [[-upper, h], [upper, h], [upper, h - top],
        [lower, 0], [-lower, 0], [-upper, h - top]])
      const web = Math.min(0.32, h * 0.17, lower / (g.boxCells * 3))
      for (let i = 0; i < g.boxCells; i++) {
        const z0 = -lower + 2 * lower * i / g.boxCells
        const z1 = -lower + 2 * lower * (i + 1) / g.boxCells
        const flare = (upper - lower) * 0.55
        const leftTop = i === 0 ? z0 - flare + web : z0 + web / 2
        const rightTop = i === g.boxCells - 1 ? z1 + flare - web : z1 - web / 2
        shape.holes.push(outline(new THREE.Path(), [[z0 + web, bottom], [z1 - web, bottom],
          [rightTop, h - top - 0.06], [leftTop, h - top - 0.06]], 0.035))
      }
    } else {
      const topWidth = spacing * 0.92
      const flange = Math.min(0.26, h * 0.16)
      const web = Math.min(0.28, spacing * 0.18)
      const footWidth = g.girderType === 'I_BEAM' ? topWidth * 0.72 : web * 2.1
      const foot = Math.min(0.22, h * 0.17)
      // T/I sections include a tapered haunch, slim web and shaped lower shoe.
      outline(shape, [[-footWidth / 2, 0], [footWidth / 2, 0], [footWidth / 2, foot],
        [web / 2, foot * 1.65], [web / 2, h - flange * 1.8],
        [topWidth * 0.3, h - flange], [topWidth / 2, h - flange], [topWidth / 2, h],
        [-topWidth / 2, h], [-topWidth / 2, h - flange], [-topWidth * 0.3, h - flange],
        [-web / 2, h - flange * 1.8], [-web / 2, foot * 1.65], [-footWidth / 2, foot]])
    }
    return { shape, beamCount: count, spacing }
  }, [g.width, g.girderHeight, g.girderType, g.boxCells])
  const isBox = g.girderType.startsWith('BOX')
  return (
    <group position={[start, g.clearance, 0]}>
      {Array.from({ length: isBox ? 1 : beamCount }, (_, i) => (
        <mesh key={i} position={[0, 0, isBox ? 0 : (i - (beamCount - 1) / 2) * spacing]}
          rotation={[0, Math.PI / 2, 0]} material={m.concrete} castShadow receiveShadow>
          <extrudeGeometry args={[shape, { depth: length, bevelEnabled: false, steps: 1, curveSegments: 4 }]} />
        </mesh>
      ))}
    </group>
  )
}

function SteelGirder({ g, m }: { g: BridgeGeometry; m: Palette }) {
  const panels = Math.max(4, Math.min(48, Math.ceil(g.length / Math.max(4, g.girderHeight * 2.5))))
  const radius = Math.min(0.2, g.girderHeight * 0.08)
  const bottom = g.clearance + radius
  const top = g.clearance + g.girderHeight - radius
  const z = g.width * 0.36
  return (
    <group>
      {[-z, z].map((side) => (
        <group key={side}>
          {[bottom, top].map((y) => <Member key={y} from={[-g.length / 2, y, side]}
            to={[g.length / 2, y, side]} radius={radius} square material={m.steel} />)}
          {Array.from({ length: panels + 1 }, (_, i) => {
            const x = -g.length / 2 + g.length * i / panels
            return <group key={i}>
              <Member from={[x, bottom, side]} to={[x, top, side]} radius={radius * 0.6} square material={m.steel} />
              {i < panels && <Member from={[x, i % 2 ? top : bottom, side]}
                to={[x + g.length / panels, i % 2 ? bottom : top, side]}
                radius={radius * 0.64} square material={m.steel} />}
            </group>
          })}
        </group>
      ))}
      {Array.from({ length: panels + 1 }, (_, i) => {
        const x = -g.length / 2 + g.length * i / panels
        return <Member key={i} from={[x, top, -z]} to={[x, top, z]} radius={radius * 0.7} square material={m.steel} />
      })}
    </group>
  )
}

function Girders({ g, m }: { g: BridgeGeometry; m: Palette }) {
  if (g.girderType === 'STEEL_TRUSS') return <SteelGirder g={g} m={m} />
  if (g.bridgeType !== 'SIMPLY_SUPPORTED') return <GirderSection g={g} m={m} start={-g.length / 2} length={g.length} />
  let x = -g.length / 2
  return <group>{g.spans.map((span, i) => {
    const start = x
    x += span
    const gap = Math.min(0.06, span * 0.005)
    return <GirderSection key={i} g={g} m={m} start={start + gap / 2} length={span - gap} />
  })}</group>
}

function Roadway({ g, m }: { g: BridgeGeometry; m: Palette }) {
  const markings = useMemo(() => {
    const white: Point[] = []
    const yellow: Point[] = []
    const dashCount = Math.max(2, Math.min(80, Math.floor(g.length / 7)))
    const dashLength = Math.min(3, g.length / dashCount * 0.45)
    for (let lane = 1; lane < g.laneCount; lane++) {
      const z = -g.roadWidth / 2 + g.roadWidth * lane / g.laneCount
      for (let i = 0; i < dashCount; i++) {
        const p: Point = [-g.length / 2 + (i + 0.5) * g.length / dashCount, g.deckY + 0.007, z]
        if (g.laneCount % 2 === 0 && lane === g.laneCount / 2) yellow.push(p)
        else white.push(p)
      }
    }
    return { white, yellow, dashLength }
  }, [g.length, g.laneCount, g.roadWidth, g.deckY])
  const posts = useMemo(() => {
    const count = Math.max(3, Math.min(64, Math.ceil(g.length / 3)))
    return [-1, 1].flatMap((side) => Array.from({ length: count + 1 }, (_, i): Point =>
      [-g.length / 2 + i * g.length / count, g.deckY + 0.55, side * (g.width / 2 - 0.12)]))
  }, [g.length, g.width, g.deckY])
  return (
    <group>
      <Block position={[0, g.clearance + g.girderHeight + g.deckThickness / 2, 0]}
        size={[g.length, g.deckThickness, g.width]} material={m.concrete} radius={0.035} />
      <mesh position={[0, g.deckY - g.pavementThickness / 2, 0]} material={m.asphalt} receiveShadow>
        <boxGeometry args={[g.length - 0.04, g.pavementThickness, g.roadWidth + 0.25]} />
      </mesh>
      {[-1, 1].map((side) => <group key={side}>
        <Block position={[0, g.deckY + 0.065, side * (g.width / 2 - Math.max(0.2, g.sidewalkWidth) / 2 - 0.1)]}
          size={[g.length, 0.13, Math.max(0.2, g.sidewalkWidth)]} material={m.concrete} radius={0.025} />
        <mesh position={[0, g.deckY + 0.008, side * (g.roadWidth / 2 - 0.12)]} material={m.marking}>
          <boxGeometry args={[g.length - 0.4, 0.009, 0.12]} />
        </mesh>
        {[0.52, 1.08].map((height) => <Member key={height}
          from={[-g.length / 2, g.deckY + height, side * (g.width / 2 - 0.12)]}
          to={[g.length / 2, g.deckY + height, side * (g.width / 2 - 0.12)]}
          radius={height > 1 ? 0.047 : 0.027} material={m.steel} />)}
      </group>)}
      <Instances positions={posts} size={[0.065, 1.1, 0.065]} material={m.steel} />
      <Instances positions={markings.white} size={[markings.dashLength, 0.009, 0.12]} material={m.marking} />
      <Instances positions={markings.yellow} size={[markings.dashLength, 0.009, 0.13]} material={m.yellow} />
      {g.pierXs.map((x, i) => <mesh key={i} position={[x, g.deckY + 0.012, 0]} material={m.bearing}>
        <boxGeometry args={[0.035, 0.01, g.roadWidth + 0.25]} />
      </mesh>)}
    </group>
  )
}

function Supports({ g, m }: { g: BridgeGeometry; m: Palette }) {
  const bearingH = Math.min(0.18, g.clearance * 0.08)
  const capH = Math.min(0.65, g.clearance * 0.16)
  const capTop = g.clearance - bearingH
  const footingH = Math.min(0.55, g.clearance * 0.16)
  const shaftTop = capTop - capH
  const bearingZ = g.width * 0.27
  const normalPierXs = g.pierXs.filter((x) => !g.towerXs.some((tower) => Math.abs(tower - x) < 0.5))
  return (
    <group>
      {normalPierXs.map((x, i) => <group key={i} position={[x, 0, 0]}>
        <Block position={[0, footingH / 2, 0]} size={[2.8, footingH, g.width * 0.65]} material={m.recessed} radius={0.1} />
        {g.pierType === 'COLUMN' ? [-1, 1].map((side) => <mesh key={side}
          position={[0, (footingH + shaftTop) / 2, side * g.width * 0.23]} material={m.concrete} castShadow receiveShadow>
          <cylinderGeometry args={[0.48, 0.61, shaftTop - footingH, 24]} />
        </mesh>) : <Block position={[0, (footingH + shaftTop) / 2, 0]}
          size={[1.1, shaftTop - footingH, g.width * 0.5]} material={m.concrete} radius={0.12} />}
        <Block position={[0, capTop - capH / 2, 0]} size={[1.65, capH, g.width * 0.77]} material={m.concrete} radius={0.08} />
        {[-1, 1].map((side) => <Block key={side} position={[0, g.clearance - bearingH / 2, side * bearingZ]}
          size={[0.75, bearingH, 0.65]} material={m.bearing} radius={0.025} />)}
        {g.bridgeType === 'RIGID_FRAME' && [-1, 1].map((side) => <Member key={`haunch-${side}`}
          from={[0, shaftTop - 0.6, 0]} to={[side * 2.4, g.clearance - 0.32, 0]}
          radius={0.3} square material={m.concrete} />)}
      </group>)}
      {[-1, 1].map((side) => {
        const x = side * g.length / 2
        const depth = Math.min(2.3, g.length * 0.07)
        return <group key={side}>
          <Block position={[x + side * depth * 0.32, footingH / 2, 0]}
            size={[depth * 1.4, footingH, g.width + 0.7]} material={m.recessed} radius={0.12} />
          <Block position={[x + side * depth * 0.3, (footingH + capTop) / 2, 0]}
            size={[depth, capTop - footingH, g.width * 0.96]} material={m.concrete} radius={0.1} />
          {[-1, 1].map((zside) => <Block key={zside}
            position={[x - side * 0.2, g.clearance - bearingH / 2, zside * bearingZ]}
            size={[0.75, bearingH, 0.65]} material={m.bearing} radius={0.025} />)}
          {/* Back walls are OUTSIDE the girder's X extent; seats stop below its bottom. */}
          <Block position={[x + side * (depth * 0.76 + 0.2), (capTop + g.deckY) / 2, 0]}
            size={[0.35, g.deckY - capTop, g.width]} material={m.recessed} radius={0.04} />
          {[-1, 1].map((zside) => <Block key={`wing-${zside}`}
            position={[x + side * depth * 0.62, capTop / 2, zside * (g.width / 2 + 0.14)]}
            size={[depth * 1.6, capTop, 0.32]} material={m.recessed} radius={0.055} />)}
        </group>
      })}
    </group>
  )
}

function Towers({ g, m }: { g: BridgeGeometry; m: Palette }) {
  const w = g.towerLegWidth
  const baseY = g.towerStyle === 'A' ? g.deckY + 1.25 : g.clearance - 0.6
  const topY = g.towerHeight
  return <group>{g.towerXs.map((x, index) => <group key={index}>
    {[-1, 1].map((side) => <group key={side}>
      <Block position={[x, 0.35, side * g.towerZ]} size={[w * 2.5, 0.7, w * 2.6]} material={m.recessed} radius={0.12} />
      <Block position={[x, (0.7 + baseY) / 2, side * g.towerZ]} size={[w * 1.3, baseY - 0.7, w * 1.1]}
        material={m.concrete} radius={0.075} />
      <Member from={[x, baseY, side * g.towerZ]}
        to={[x, topY, g.towerStyle === 'A' ? 0 : side * g.towerZ]}
        radius={w / 2} square material={m.concrete} />
    </group>)}
    <Block position={[x, g.clearance - 0.35, 0]}
      size={[w * 1.3, 0.7, g.towerZ * 2]} material={m.concrete} radius={0.07} />
    {g.towerStyle === 'H' ? <>
      <Block position={[x, topY - w * 1.4, 0]} size={[w, w, g.towerZ * 2]} material={m.concrete} radius={0.06} />
      <Block position={[x, g.deckY + (topY - g.deckY) * 0.32, 0]}
        size={[w * 0.72, w * 0.65, g.towerZ * 2]} material={m.concrete} radius={0.05} />
    </> : <mesh position={[x, topY, 0]} material={m.concrete} castShadow>
      <sphereGeometry args={[w * 0.53, 12, 8]} />
    </mesh>}
  </group>)}</group>
}

function StayedCables({ g, m }: { g: BridgeGeometry; m: Palette }) {
  const cableRadius = Math.max(0.038, Math.min(0.12, g.length * 0.0003))
  const count = Math.max(5, Math.min(12, Math.round(g.length / (g.towerXs.length * 16))))
  const baseY = g.towerStyle === 'A' ? g.deckY + 1.25 : g.clearance - 0.6
  return <group>{g.towerXs.flatMap((x, towerIndex) => [-1, 1].flatMap((direction) => {
    const boundary = direction < 0
      ? towerIndex === 0 ? -g.length / 2 : (g.towerXs[towerIndex - 1] + x) / 2
      : towerIndex === g.towerXs.length - 1 ? g.length / 2 : (g.towerXs[towerIndex + 1] + x) / 2
    return Array.from({ length: count }, (_, i) => {
      const t = (i + 1) / (count + 1)
      const anchorX = x + (boundary - x) * t
      const anchorY = g.deckY + (g.towerHeight - g.deckY) * (0.57 + t * 0.35)
      const anchorZ = g.towerStyle === 'A'
        ? g.towerZ * (g.towerHeight - anchorY) / (g.towerHeight - baseY) : g.towerZ
      return [-1, 1].map((side) => <Member key={`${towerIndex}-${direction}-${i}-${side}`}
        from={[x, anchorY, side * anchorZ]} to={[anchorX, g.deckY - 0.08, side * (g.width / 2 - 0.28)]}
        radius={cableRadius} material={m.cable} />)
    })
  }))}</group>
}

class ProfileCurve extends THREE.Curve<THREE.Vector3> {
  constructor(private evaluate: (t: number) => Point) { super() }
  getPoint(t: number, target = new THREE.Vector3()) { return target.set(...this.evaluate(t)) }
}

function Tube({ evaluate, radius, material, segments = 64 }: {
  evaluate: (t: number) => Point; radius: number; material: THREE.Material; segments?: number
}) {
  const curve = useMemo(() => new ProfileCurve(evaluate), [evaluate])
  return <mesh material={material} castShadow>
    <tubeGeometry args={[curve, segments, radius, 10, false]} />
  </mesh>
}

function Suspension({ g, m }: { g: BridgeGeometry; m: Palette }) {
  const [leftTower, rightTower] = g.towerXs
  const top = g.towerHeight
  const rise = top - g.deckY
  const low = g.deckY + Math.max(2.2, rise * 0.22)
  const radius = Math.max(0.1, Math.min(0.32, g.length * 0.00055))
  const cableY = (x: number) => {
    if (x <= leftTower) {
      const t = (x + g.length / 2) / (leftTower + g.length / 2)
      return g.deckY + 0.65 + (top - g.deckY - 0.65) * t - rise * 0.05 * 4 * t * (1 - t)
    }
    if (x >= rightTower) {
      const t = (g.length / 2 - x) / (g.length / 2 - rightTower)
      return g.deckY + 0.65 + (top - g.deckY - 0.65) * t - rise * 0.05 * 4 * t * (1 - t)
    }
    const u = (2 * x - leftTower - rightTower) / (rightTower - leftTower)
    return low + (top - low) * u * u
  }
  // Separate tubes terminate EXACTLY on tower saddles, preserving their corner.
  const intervals = [[-g.length / 2, leftTower], [leftTower, rightTower], [rightTower, g.length / 2]]
  return <group>
    <Towers g={g} m={m} />
    {[-1, 1].map((side) => <group key={side}>
      {intervals.map(([from, to], i) => <group key={i}>
        <Tube evaluate={(t) => { const x = from + (to - from) * t; return [x, cableY(x), side * g.towerZ] }}
          radius={radius} material={m.cable} />
        {Array.from({ length: i === 1 ? 20 : 7 }, (_, j) => {
          const x = from + (to - from) * (j + 1) / (i === 1 ? 21 : 8)
          return <Member key={j} from={[x, cableY(x), side * g.towerZ]}
            to={[x, g.deckY - 0.06, side * (g.width / 2 - 0.22)]}
            radius={radius * 0.3} material={m.cable} />
        })}
      </group>)}
      {g.towerXs.map((x, i) => <group key={i}>
        <mesh position={[x, top, side * g.towerZ]} material={m.cable} castShadow>
          <sphereGeometry args={[radius * 1.15, 12, 8]} />
        </mesh>
        <Block position={[x, top - radius * 1.2, side * g.towerZ]}
          size={[g.towerLegWidth * 1.2, radius * 1.8, g.towerLegWidth * 1.1]} material={m.steel} radius={0.04} />
      </group>)}
      {[-1, 1].map((end) => <Block key={end}
        position={[end * (g.length / 2 + 0.55), g.deckY + 0.2, side * g.towerZ]}
        size={[1.7, 1.1, 1.2]} material={m.recessed} radius={0.12} />)}
    </group>)}
  </group>
}

function Arches({ g, m }: { g: BridgeGeometry; m: Palette }) {
  let start = -g.length / 2
  return <group>{g.spans.map((span, index) => {
    const from = start
    start += span
    const rise = g.archRise * span / Math.max(...g.spans)
    const z = g.width / 2 + g.archRadius + 0.12
    const y = (t: number) => g.deckY + rise * 4 * t * (1 - t)
    return <group key={index}>
      {[-1, 1].map((side) => <group key={side}>
        <Tube evaluate={(t) => [from + span * t, y(t), side * z]}
          radius={g.archRadius} material={m.steel} segments={80} />
        {Array.from({ length: 13 }, (_, i) => {
          const t = (i + 1) / 14
          const x = from + span * t
          return <Member key={i} from={[x, g.deckY - 0.05, side * (g.width / 2 - 0.22)]} to={[x, y(t), side * z]}
            radius={0.045} material={m.cable} />
        })}
      </group>)}
      {Array.from({ length: 5 }, (_, i) => {
        const t = (i + 1) / 6
        const x = from + span * t
        return y(t) - g.deckY > 2.2 ? <Member key={i} from={[x, y(t), -z]} to={[x, y(t), z]}
          radius={g.archRadius * 0.38} material={m.steel} /> : null
      })}
    </group>
  })}</group>
}

function Vehicles({ g, m }: { g: BridgeGeometry; m: Palette }) {
  if (g.length < 14) return null
  const count = Math.min(7, Math.max(2, Math.floor(g.length / 45)))
  const carWidth = Math.min(1.75, g.roadWidth / g.laneCount * 0.72)
  return <group>{Array.from({ length: count }, (_, i) => {
    const lane = i % g.laneCount
    const x = (i / Math.max(1, count - 1) - 0.5) * g.length * 0.72
    const z = -g.roadWidth / 2 + (lane + 0.5) * g.roadWidth / g.laneCount
    const direction = lane < g.laneCount / 2 ? 0 : Math.PI
    return <group key={i} position={[x, g.deckY + 0.01, z]} rotation={[0, direction, 0]}>
      <Block position={[0, 0.51, 0]} size={[4.15, 0.62, carWidth]} material={i % 3 === 0 ? m.carWarm : m.car} radius={0.15} />
      <Block position={[-0.18, 1.02, 0]} size={[2.1, 0.54, carWidth * 0.82]} material={m.glass} radius={0.13} />
      <Block position={[-0.18, 1.3, 0]} size={[1.82, 0.075, carWidth * 0.77]} material={i % 3 === 0 ? m.carWarm : m.car} radius={0.025} />
      {[-1.25, 1.25].flatMap((wheelX) => [-1, 1].map((side) => <mesh key={`${wheelX}-${side}`}
        position={[wheelX, 0.27, side * carWidth * 0.48]} rotation={[Math.PI / 2, 0, 0]} material={m.tyre} castShadow>
        <cylinderGeometry args={[0.27, 0.27, 0.17, 12]} />
      </mesh>))}
      <Instances positions={[-1, 1].map((side): Point => [2.08, 0.58, side * carWidth * 0.32])}
        size={[0.025, 0.16, carWidth * 0.22]} material={m.marking} />
    </group>
  })}</group>
}

export interface BridgeAssemblyProps {
  geometry: BridgeGeometry
  clay: boolean
  traffic: boolean
}

/** The parent owns the ONLY scale, camera, lighting and ground. No remote assets. */
export default function BridgeAssembly({ geometry: g, clay, traffic }: BridgeAssemblyProps) {
  const m = usePalette(clay)
  return <group name="bridge-assembly">
    <Girders g={g} m={m} />
    <Roadway g={g} m={m} />
    <Supports g={g} m={m} />
    {g.bridgeType === 'CABLE_STAYED' && <><Towers g={g} m={m} /><StayedCables g={g} m={m} /></>}
    {g.bridgeType === 'SUSPENSION' && <Suspension g={g} m={m} />}
    {g.bridgeType === 'ARCH' && <Arches g={g} m={m} />}
    {traffic && <Vehicles g={g} m={m} />}
  </group>
}
