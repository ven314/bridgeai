import type { BridgeDesignParams } from '../../types/bridge'
import { parseSpanLayout } from '../../utils/validation'

export const BRIDGE_NAMES: Record<string, string> = {
  SIMPLY_SUPPORTED: '简支梁桥',
  CONTINUOUS: '连续梁桥',
  RIGID_FRAME: '刚构桥',
  CABLE_STAYED: '斜拉桥',
  SUSPENSION: '悬索桥',
  ARCH: '拱桥',
}

export const GIRDER_NAMES: Record<string, string> = {
  T_BEAM: 'T 梁',
  I_BEAM: '工字梁',
  BOX_SINGLE: '单箱单室',
  BOX_DOUBLE: '单箱双室',
  BOX_TRIPLE: '单箱三室',
  STEEL_TRUSS: '钢桁架',
}

/** All dimensions are metres, before the scene's single uniform scale. */
export interface BridgeGeometry {
  length: number
  width: number
  girderHeight: number
  deckThickness: number
  pavementThickness: number
  /** Finished roadway elevation; the girder bottom is at clearance. */
  deckY: number
  clearance: number
  spans: number[]
  pierXs: number[]
  pierType: string
  bridgeType: string
  girderType: string
  laneCount: number
  sidewalkWidth: number
  roadWidth: number
  boxCells: number
  towerXs: number[]
  towerStyle: 'H' | 'A'
  /** Absolute tower-top elevation, not tower height above the deck. */
  towerHeight: number
  towerLegWidth: number
  towerZ: number
  archRise: number
  archRadius: number
  scale: number
  /** Conservative highest assembly elevation, including rails and vehicles. */
  maxY: number
  assumptions: string[]
}

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value))
const positive = (value: number | undefined): value is number =>
  typeof value === 'number' && Number.isFinite(value) && value > 0

/**
 * An architectural concept, not a structural verification or construction model.
 * Missing tower, cable, bearing and clearance data use declared visual assumptions.
 */
export function buildBridgeGeometry(params: BridgeDesignParams): BridgeGeometry {
  const b = params.basicParams
  const assumptions: string[] = ['概念示意模型；不代表结构验算、配筋、施工或工程可行性。']
  const requestedLength = positive(b.totalLength) ? b.totalLength : 50
  if (!positive(b.totalLength)) assumptions.push('未提供有效总长，示意总长取 50 m。')

  let spans: number[]
  if (b.spanType === 'custom' && b.customSpans?.trim()) {
    spans = parseSpanLayout(b.customSpans)
    if (spans.length === 0) {
      spans = [requestedLength]
      assumptions.push('自定义跨径无有效值，按单跨总长示意。')
    } else if (spans.some((span) => !Number.isFinite(span))) {
      spans = [requestedLength]
      assumptions.push('自定义跨径含非有限值，按单跨总长示意。')
    } else if (Math.abs(spans.reduce((sum, span) => sum + span, 0) - requestedLength) > 0.01) {
      assumptions.push('模型总长采用自定义跨径之和，而非总长输入。')
    }
  } else {
    const count = b.spanType === 'multi' && positive(b.spanCount)
      ? clamp(Math.round(b.spanCount), 1, 40)
      : 1
    spans = Array.from({ length: count }, () => requestedLength / count)
    if (b.spanType === 'multi') assumptions.push('未逐跨指定时，采用等跨布置。')
  }
  // Bound pathological form values without changing ordinary metre-scale inputs.
  if (spans.length > 40) {
    const sum = spans.reduce((total, span) => total + span, 0)
    spans = Array.from({ length: 40 }, () => sum / 40)
    assumptions.push('为保持交互性能，超过 40 跨时采用 40 等跨示意。')
  }
  const rawLength = spans.reduce((sum, span) => sum + span, 0)
  const length = clamp(rawLength, 5, 10000)
  if (length !== rawLength) {
    spans = spans.map((span) => span * length / rawLength)
    assumptions.push('极端总长限制在 5–10000 m 的可视化范围内。')
  }
  const longestSpan = Math.max(...spans)
  const selectedType = b.bridgeType?.[0]
  const inferredType = length > 500 ? 'SUSPENSION' : length > 150 ? 'CABLE_STAYED'
    : spans.length > 1 ? 'CONTINUOUS' : 'SIMPLY_SUPPORTED'
  const bridgeType = selectedType && BRIDGE_NAMES[selectedType] ? selectedType : inferredType
  if (!selectedType || !BRIDGE_NAMES[selectedType]) assumptions.push('桥型未明确，采用仅供展示的概念桥型。')
  if ((b.bridgeType?.length ?? 0) > 1) assumptions.push('同时选中多个桥型时，本模型展示第一种。')

  const rawWidth = positive(b.deckWidth) ? b.deckWidth : 12
  const width = clamp(rawWidth, 4, 80)
  if (!positive(b.deckWidth)) assumptions.push('未提供桥面宽，取 12 m。')
  if (width !== rawWidth) assumptions.push('极端桥面宽限制在 4–80 m 的可视化范围内。')
  const laneCount = clamp(Math.round(positive(b.laneCount) ? b.laneCount : 2), 1, 12)
  const hasSidewalkWidth = typeof b.sidewalkWidth === 'number' && Number.isFinite(b.sidewalkWidth) && b.sidewalkWidth >= 0
  const sidewalkWidth = clamp(hasSidewalkWidth ? b.sidewalkWidth! : 0.8, 0, width * 0.2)
  if (!hasSidewalkWidth) assumptions.push('未提供人行道宽度，两侧各取 0.8 m 示意路缘/边带，不视为已设计人行道。')
  if (sidewalkWidth === 0) assumptions.push('输入不设人行道；两侧仅保留 0.2 m 示意路缘带。')
  const roadWidth = width - sidewalkWidth * 2 - 0.4
  if (roadWidth / laneCount < 2.7) assumptions.push('车道按可用桥面等宽排布；输入宽度不足常规车道宽，非合规断面。')

  const girderType = b.girderType && GIRDER_NAMES[b.girderType] ? b.girderType : 'BOX_SINGLE'
  const ratios: Record<string, number> = {
    SIMPLY_SUPPORTED: 18, CONTINUOUS: 22, RIGID_FRAME: 22,
    CABLE_STAYED: 65, SUSPENSION: 100, ARCH: 45,
  }
  const automaticHeight = clamp(longestSpan / ratios[bridgeType], 0.9,
    bridgeType === 'CABLE_STAYED' || bridgeType === 'SUSPENSION' ? 6 : 10)
  const providedHeight = positive(b.girderHeight)
  const girderHeight = providedHeight ? b.girderHeight! : automaticHeight
  if (!providedHeight) assumptions.push('未提供有效梁高，按最大单跨和桥型作视觉比例估计，不按整桥总长放大。')

  const navigation = params.designRequirements
  const rawClearance = navigation?.hasNavigation && positive(navigation.navigationHeight)
    ? navigation.navigationHeight : 6
  const clearance = clamp(rawClearance, 2, 100)
  if (clearance !== rawClearance) assumptions.push('极端净高限制在 2–100 m 的可视化范围内。')
  if (!(navigation?.hasNavigation && positive(navigation.navigationHeight))) {
    assumptions.push('未指定通航净高，梁底离示意地面取 6 m；不包含真实地形。')
  }
  const deckThickness = 0.28
  // The form/API stores pavement thickness in centimetres; geometry uses metres.
  const rawPavement = positive(params.materialParams?.pavementThickness)
    ? params.materialParams.pavementThickness / 100 : 0.08
  const pavementThickness = clamp(rawPavement, 0.01, 0.3)
  if (rawPavement !== pavementThickness) assumptions.push('极端铺装厚度限制在 0.01–0.30 m 的可视化范围内。')
  const deckY = clearance + girderHeight + deckThickness + pavementThickness
  const pierXs: number[] = []
  let cursor = -length / 2
  for (let i = 0; i < spans.length - 1; i++) {
    cursor += spans[i]
    pierXs.push(cursor)
  }

  let towerXs: number[] = []
  let towerStyle: 'H' | 'A' = 'H'
  let towerHeight = 0
  const towerLegWidth = clamp(width * 0.075, 0.65, 2.2)
  const towerZ = width / 2 + towerLegWidth * 0.65
  if (bridgeType === 'CABLE_STAYED' || bridgeType === 'SUSPENSION') {
    if (bridgeType === 'CABLE_STAYED' && length <= 150 && spans.length < 3) {
      towerXs = [0]
      towerStyle = 'A'
    } else {
      const mainIndex = spans.indexOf(longestSpan)
      if (spans.length >= 3 && mainIndex > 0 && mainIndex < spans.length - 1) {
        const left = -length / 2 + spans.slice(0, mainIndex).reduce((sum, span) => sum + span, 0)
        towerXs = [left, left + longestSpan]
      } else towerXs = [-length * 0.28, length * 0.28]
    }
    const mainSpan = towerXs.length === 2 ? towerXs[1] - towerXs[0] : length * 0.5
    const rise = bridgeType === 'SUSPENSION' ? clamp(mainSpan * 0.19, 8, 180)
      : clamp(mainSpan * (towerStyle === 'A' ? 0.42 : 0.24), 8, 150)
    towerHeight = deckY + rise
    assumptions.push(`未提供桥塔、索锚点及塔位，采用${towerStyle} 型${towerXs.length === 1 ? '单塔' : '双塔'}概念布置；塔高按主跨估计。`)
    if (spans.length < 3 && towerXs.length === 2) assumptions.push('未单列边跨时，索桥塔位采用总长 ±28% 的概念位置。')
    assumptions.push('索径、支座及塔柱截面仅按视觉尺度表示，未据荷载设计。')
  }
  const archRise = bridgeType === 'ARCH' ? clamp(longestSpan * 0.18, 4, 120) : 0
  const archRadius = clamp(longestSpan * 0.006, 0.28, 1.2)
  if (bridgeType === 'ARCH') assumptions.push('拱桥采用逐跨下承式系杆拱的双肋与吊杆概念示意；拱矢高、截面和节点未设计。')
  const namedCells = girderType === 'BOX_TRIPLE' ? 3 : girderType === 'BOX_DOUBLE' ? 2 : 1
  const boxCells = girderType.startsWith('BOX')
    ? clamp(Math.round(positive(b.boxCells) ? b.boxCells : namedCells), 1, 5) : 0
  assumptions.push('梁截面、盖梁、承台、桥台与护栏按简化建筑造型表现；地基及配筋未建模。')

  return {
    length, width, girderHeight, deckThickness, pavementThickness, deckY, clearance,
    spans, pierXs, pierType: b.pierType ?? 'COLUMN', bridgeType, girderType,
    laneCount, sidewalkWidth, roadWidth, boxCells, towerXs, towerStyle, towerHeight,
    towerLegWidth, towerZ, archRise, archRadius, scale: 80 / length,
    maxY: Math.max(deckY + 1.8, towerHeight + towerLegWidth * 0.55,
      deckY + archRise + (bridgeType === 'ARCH' ? archRadius : 0)),
    assumptions,
  }
}
