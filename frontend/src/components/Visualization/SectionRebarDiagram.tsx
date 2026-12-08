import React, { useMemo } from 'react'

/**
 * 截面配筋示意图
 *
 * 用途：把「配筋面积 16258 mm²」这种抽象数字变成看得见的钢筋布置。
 *
 * 设计要点
 * ────────
 * · 按真实比例绘制截面轮廓（T 梁 / 箱梁 / 矩形）
 * · 钢筋按实际根数与直径排布，不是象征性画几根
 * · 标注关键尺寸与配筋量
 * · 受压区高度用阴影表示，直观展示 x/h₀
 */

export interface SectionRebarProps {
  /** 梁型：T_BEAM / I_BEAM / BOX_SINGLE / BOX_DOUBLE / RECT */
  girderType?: string
  /** 梁高 (mm) */
  height?: number
  /** 单梁有效翼缘宽度 (mm) */
  width?: number
  /** 总配筋面积 (mm²) */
  rebarArea?: number
  /** 受压区高度 (mm)，可选 */
  compressionDepth?: number
  /** 有效高度 h₀ (mm) */
  effectiveDepth?: number
  /** 图宽 */
  svgWidth?: number
  /** 图高 */
  svgHeight?: number
  /** 标题 */
  title?: string
}

/** 常用钢筋直径（mm） */
const REBAR_DIAMETERS = [20, 22, 25, 28, 32]

/** 单根钢筋面积 (mm²) */
const areaOf = (d: number) => Math.PI * d * d / 4

const SectionRebarDiagram: React.FC<SectionRebarProps> = ({
  girderType = 'T_BEAM',
  height = 2500,
  width = 2400,
  rebarArea = 16258,
  compressionDepth,
  effectiveDepth,
  svgWidth = 360,
  svgHeight = 420,
  title,
}) => {
  const geom = useMemo(() => {
    const H = height
    const B = width

    // ── 选择钢筋直径与根数 ──
    //
    // 约束条件（按 JTG 3362-2018 §9.1）：
    //   · 净距 ≥ max(25mm, d)（本实现取 d + 25 的保守值）
    //   · 每排至少 2 根
    //   · 排数 ≤ 4（再多则构造不合理，应增大直径）
    //
    // 策略：从大直径往小直径尝试，找第一个「排得下」的组合。
    // 若所有直径都排不下（配筋量过大），则限制排数并提示。
    const cover = 60               // 保护层 (mm)
    const stirrupD = 12            // 箍筋直径 (mm)

    const gt0 = (girderType || '').toUpperCase()
    // 可布筋宽度：T/I 梁为腹板宽，箱梁/矩形为梁宽或底板宽
    let barZoneWidth = B - 2 * (cover + stirrupD)
    if (gt0 === 'T_BEAM' || gt0 === 'I_BEAM') {
      const tW = gt0 === 'T_BEAM' ? 300 : 240
      barZoneWidth = tW - 2 * (cover + stirrupD)
    }
    const availWidth = Math.max(barZoneWidth, 120)

    const MAX_ROWS = 4
    let chosenD = 32
    let n = 0
    let perRow = 2
    let rows = 1

    // 从大到小尝试
    for (const d of [...REBAR_DIAMETERS].reverse()) {
      const count = Math.ceil(rebarArea / areaOf(d))
      const spacing = d + 25
      const pr = Math.max(2, Math.floor(availWidth / spacing) + 1)
      const rw = Math.ceil(count / pr)
      if (rw <= MAX_ROWS) {
        chosenD = d
        n = count
        perRow = pr
        rows = rw
        break
      }
    }
    // 都排不下：用最大直径，排数封顶
    if (n === 0) {
      chosenD = 32
      n = Math.ceil(rebarArea / areaOf(32))
      const spacing = chosenD + 25
      perRow = Math.max(2, Math.floor(availWidth / spacing) + 1)
      rows = Math.min(MAX_ROWS, Math.ceil(n / perRow))
    }

    // 按实际排数反算每排根数（避免出现「4 排 × 3 根」却共 21 根的不一致）
    perRow = Math.ceil(n / rows)

    // ── 截面轮廓（按比例缩放） ──
    const padL = 46
    const padR = 24
    const padT = title ? 34 : 16
    const padB = 52
    const drawW = svgWidth - padL - padR
    const drawH = svgHeight - padT - padB

    // 保持纵横比
    const scale = Math.min(drawW / B, drawH / H)
    const w = B * scale
    const h = H * scale
    const x0 = padL + (drawW - w) / 2
    const y0 = padT + (drawH - h) / 2

    // ── 截面路径 ──
    let outline = ''
    let flangeH = 0
    let webW = 0
    let nWeb = 1

    const gt = (girderType || '').toUpperCase()

    if (gt.startsWith('BOX')) {
      // 箱梁：顶板 + 底板 + 腹板
      const tTop = Math.min(350, Math.max(220, 0.09 * B))
      const tBot = Math.min(300, Math.max(180, 0.08 * B))
      const tWeb = Math.min(600, Math.max(400, 0.15 * H))
      nWeb = B <= 12000 ? 2 : B <= 18000 ? 3 : 4
      const cells = nWeb - 1

      // 外轮廓
      outline = `M ${x0} ${y0} L ${x0 + w} ${y0} L ${x0 + w} ${y0 + h} ` +
                `L ${x0} ${y0 + h} Z`
      flangeH = tTop * scale
      webW = tWeb * scale

      // 内腔
      const innerTop = y0 + tTop * scale
      const innerBot = y0 + h - tBot * scale
      const cellW = (w - nWeb * tWeb * scale) / cells
      const innerParts = []
      let cx = x0 + tWeb * scale
      for (let k = 0; k < cells; k++) {
        innerParts.push(
          `M ${cx} ${innerTop} L ${cx + cellW} ${innerTop} ` +
          `L ${cx + cellW} ${innerBot} L ${cx} ${innerBot} Z`
        )
        cx += cellW + tWeb * scale
      }
      return {
        outline, innerParts, flangeH, webW, nWeb,
        scale, x0, y0, w, h, B, H, cover, stirrupD,
        chosenD, n, perRow, rows, areaAvail: availWidth,
        bars: layoutBars(x0, y0, w, h, scale, cover, stirrupD,
                         chosenD, n, perRow, rows),
        // 箱梁箍筋围住全截面
        stirrupRect: {
          x: x0 + (cover + stirrupD / 2) * scale,
          y: y0 + (cover + stirrupD / 2) * scale,
          width: (B - cover * 2 - stirrupD) * scale,
          height: (H - cover * 2 - stirrupD) * scale,
        },
      }
    }

    if (gt === 'T_BEAM' || gt === 'I_BEAM') {
      const tFl = gt === 'T_BEAM' ? 250 : 200
      const tWeb = gt === 'T_BEAM' ? 300 : 240
      nWeb = 1

      // T 形轮廓
      outline =
        `M ${x0} ${y0} L ${x0 + w} ${y0} ` +
        `L ${x0 + w} ${y0 + tFl * scale} ` +
        `L ${x0 + w / 2 + tWeb * scale / 2} ${y0 + tFl * scale} ` +
        `L ${x0 + w / 2 + tWeb * scale / 2} ${y0 + h} ` +
        `L ${x0 + w / 2 - tWeb * scale / 2} ${y0 + h} ` +
        `L ${x0 + w / 2 - tWeb * scale / 2} ${y0 + tFl * scale} ` +
        `L ${x0} ${y0 + tFl * scale} Z`
      flangeH = tFl * scale
      webW = tWeb * scale

      return {
        outline, innerParts: [], flangeH, webW, nWeb,
        scale, x0, y0, w, h, B, H, cover, stirrupD,
        chosenD, n, perRow, rows, areaAvail: availWidth,
        // T/I 梁的受力钢筋只布置在腹板底部，不在翼缘内
        bars: layoutBars(
          x0 + w / 2 - tWeb * scale / 2, y0, tWeb * scale, h,
          scale, cover, stirrupD,
          chosenD, n, perRow, rows,
        ),
        // 箍筋范围：仅围住腹板（T 梁箍筋在腹板内）
        stirrupRect: {
          x: x0 + w / 2 - tWeb * scale / 2 + (cover + stirrupD / 2) * scale,
          y: y0 + (tFl) * scale + (cover + stirrupD / 2) * scale,
          width: (tWeb - cover * 2 - stirrupD) * scale,
          height: (H - tFl - cover * 2 - stirrupD) * scale,
        },
      }
    }

    // 矩形
    outline = `M ${x0} ${y0} L ${x0 + w} ${y0} L ${x0 + w} ${y0 + h} L ${x0} ${y0 + h} Z`
    return {
      outline, innerParts: [], flangeH: 0, webW: 0, nWeb: 1,
      scale, x0, y0, w, h, B, H, cover, stirrupD,
      chosenD, n, perRow, rows, areaAvail: availWidth,
      bars: layoutBars(x0, y0, w, h, scale, cover, stirrupD,
                       chosenD, n, perRow, rows),
      stirrupRect: {
        x: x0 + (cover + stirrupD / 2) * scale,
        y: y0 + (cover + stirrupD / 2) * scale,
        width: (B - cover * 2 - stirrupD) * scale,
        height: (H - cover * 2 - stirrupD) * scale,
      },
    }
  }, [girderType, height, width, rebarArea, svgWidth, svgHeight, title])

  const {
    outline, innerParts, scale, x0, y0, w, h,
    cover, stirrupD, chosenD, n, perRow, rows, bars,
    stirrupRect,
  } = geom

  // 截面原始尺寸（mm），用于尺寸标注
  const H = height
  const B = width

  // 受压区
  const compH = compressionDepth && compressionDepth > 0
    ? Math.min(compressionDepth * scale, h)
    : 0

  const h0 = effectiveDepth ?? (H - cover - stirrupD - chosenD / 2)

  return (
    <svg
      width={svgWidth}
      height={svgHeight}
      style={{ display: 'block', overflow: 'visible' }}
    >
      <defs>
        <pattern id="hatchComp" patternUnits="userSpaceOnUse" width="6" height="6">
          <path d="M0,6 L6,0" stroke="#e8a87c" strokeWidth="1.2" opacity="0.55" />
        </pattern>
        <pattern id="hatchConc" patternUnits="userSpaceOnUse" width="8" height="8">
          <circle cx="2" cy="2" r="0.7" fill="#c9d1dc" opacity="0.5" />
        </pattern>
        <linearGradient id="rebarGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#f6c88a" />
          <stop offset="100%" stopColor="#d69e2e" />
        </linearGradient>
      </defs>

      {title && (
        <text x={svgWidth / 2} y={20} textAnchor="middle"
              fontSize="12" fontWeight="600" fill="#2d3748">
          {title}
        </text>
      )}

      {/* 混凝土 */}
      <path d={outline} fill="#eef1f5" stroke="#5b6b7c" strokeWidth="1.6" />
      <path d={outline} fill="url(#hatchConc)" opacity="0.7" />

      {/* 箱梁内腔 */}
      {innerParts.map((p, i) => (
        <path key={i} d={p} fill="#ffffff" stroke="#5b6b7c" strokeWidth="1.2" />
      ))}

      {/* 受压区 */}
      {compH > 0 && (
        <rect
          x={x0} y={y0} width={w} height={compH}
          fill="url(#hatchComp)" stroke="#c05621"
          strokeWidth="1.2" strokeDasharray="3 2"
        />
      )}

      {/* 箍筋 */}
      <rect
        x={stirrupRect.x}
        y={stirrupRect.y}
        width={stirrupRect.width}
        height={stirrupRect.height}
        fill="none"
        stroke="#8fa3b8"
        strokeWidth="1.4"
        strokeDasharray="5 3"
      />

      {/* 钢筋 */}
      {bars.map((b, i) => (
        <circle
          key={i}
          cx={b.cx} cy={b.cy} r={b.r}
          fill="url(#rebarGrad)" stroke="#b7791f" strokeWidth="0.8"
        />
      ))}

      {/* 尺寸标注：梁高 */}
      <line x1={x0 - 20} y1={y0} x2={x0 - 20} y2={y0 + h}
            stroke="#8fa3b8" strokeWidth="1" />
      <line x1={x0 - 24} y1={y0} x2={x0 - 16} y2={y0}
            stroke="#8fa3b8" strokeWidth="1" />
      <line x1={x0 - 24} y1={y0 + h} x2={x0 - 16} y2={y0 + h}
            stroke="#8fa3b8" strokeWidth="1" />
      <text
        x={x0 - 26} y={y0 + h / 2}
        textAnchor="middle" fontSize="10" fill="#5b6b7c"
        transform={`rotate(-90 ${x0 - 26} ${y0 + h / 2})`}
      >
        h = {H}
      </text>

      {/* 尺寸标注：宽度 */}
      <line x1={x0} y1={y0 + h + 16} x2={x0 + w} y2={y0 + h + 16}
            stroke="#8fa3b8" strokeWidth="1" />
      <line x1={x0} y1={y0 + h + 12} x2={x0} y2={y0 + h + 20}
            stroke="#8fa3b8" strokeWidth="1" />
      <line x1={x0 + w} y1={y0 + h + 12} x2={x0 + w} y2={y0 + h + 20}
            stroke="#8fa3b8" strokeWidth="1" />
      <text x={x0 + w / 2} y={y0 + h + 32}
            textAnchor="middle" fontSize="10" fill="#5b6b7c">
        b = {B}
      </text>

      {/* 配筋信息 */}
      <text x={svgWidth / 2} y={svgHeight - 6}
            textAnchor="middle" fontSize="10.5" fill="#2d3748">
        <tspan fontWeight="600">{n} ⌀{chosenD}</tspan>
        <tspan fill="#5b6b7c">（{rows} 排 × {perRow} 根）</tspan>
        <tspan fill="#2b6cb0" fontWeight="600">  A_s = {Math.round(rebarArea).toLocaleString()} mm²</tspan>
      </text>

      {/* 受压区标注 */}
      {compH > 0 && (
        <text
          x={x0 + w + 8}
          y={y0 + compH / 2 + 3}
          fontSize="9.5"
          fill="#c05621"
          fontWeight="600"
        >
          x={compressionDepth?.toFixed(0)}
        </text>
      )}

      {/* h₀ 标注 */}
      {h0 > 0 && h0 < H && (
        <>
          <line
            x1={x0 + w - 6} y1={y0 + (H - h0) * scale}
            x2={x0 + w + 6} y2={y0 + (H - h0) * scale}
            stroke="#2b6cb0" strokeWidth="1.2"
          />
          <text
            x={x0 + w + 8}
            y={y0 + (H - h0) * scale + 3}
            fontSize="9"
            fill="#2b6cb0"
          >
            h₀
          </text>
        </>
      )}
    </svg>
  )
}

/** 布置钢筋位置 */
function layoutBars(
  x0: number, y0: number, w: number, h: number,
  scale: number,
  cover: number, stirrupD: number,
  d: number, n: number, perRow: number, rows: number,
) {
  const bars: Array<{ cx: number; cy: number; r: number }> = []
  const r = Math.max(1.8, (d / 2) * scale)

  // 首排距底：保护层 + 箍筋 + 半筋径
  const firstY = y0 + h - (cover + stirrupD + d / 2) * scale
  // 排距
  const rowGap = Math.max(r * 2 + 2, (Math.max(d, 25) + 25) * scale)

  let remaining = n
  for (let row = 0; row < rows; row++) {
    const count = Math.min(perRow, remaining)
    if (count <= 0) break

    const cy = firstY - row * rowGap
    // 在可用宽度内均匀分布
    const left = x0 + (cover + stirrupD + d / 2) * scale
    const right = x0 + w - (cover + stirrupD + d / 2) * scale
    const span = right - left

    for (let k = 0; k < count; k++) {
      const cx = count === 1 ? (left + right) / 2 : left + span * k / (count - 1)
      bars.push({ cx, cy, r })
    }
    remaining -= count
  }

  return bars
}

export default SectionRebarDiagram
