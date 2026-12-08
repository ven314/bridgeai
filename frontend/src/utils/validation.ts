/**
 * 参数验证工具
 */

/**
 * 验证梁高/跨径比是否合理
 */
export const validateGirderHeightRatio = (span: number, height: number, bridgeType?: string): {
  valid: boolean
  message?: string
  suggested?: number
} => {
  const ratio = span / height

  // 不同桥型的建议范围
  const ranges: Record<string, [number, number]> = {
    SIMPLY_SUPPORTED: [12, 18],
    CONTINUOUS: [15, 22],
    RIGID_FRAME: [16, 20],
    CABLE_STAYED: [40, 80],
    ARCH: [10, 20],
  }

  const [minRatio, maxRatio] = ranges[bridgeType || 'CONTINUOUS'] || [15, 22]

  if (ratio < minRatio) {
    return {
      valid: false,
      message: `梁高偏大，梁高/跨径比 ${ratio.toFixed(1)} 小于建议下限 ${minRatio}`,
      suggested: span / ((minRatio + maxRatio) / 2),
    }
  }

  if (ratio > maxRatio) {
    return {
      valid: false,
      message: `梁高偏小，梁高/跨径比 ${ratio.toFixed(1)} 超过建议上限 ${maxRatio}`,
      suggested: span / ((minRatio + maxRatio) / 2),
    }
  }

  return { valid: true }
}

/**
 * 验证桥面宽度是否满足车道要求
 */
export const validateDeckWidth = (deckWidth: number, laneCount: number, sidewalkWidth?: number): {
  valid: boolean
  message?: string
} => {
  const minLaneWidth = 3.5 // 单车道最小宽度 (m)
  const requiredWidth = laneCount * minLaneWidth + (sidewalkWidth || 0) * 2

  if (deckWidth < requiredWidth) {
    return {
      valid: false,
      message: `桥面宽度 ${deckWidth}m 不足，${laneCount}车道 + 人行道至少需要 ${requiredWidth.toFixed(1)}m`,
    }
  }

  return { valid: true }
}

/**
 * 建议梁高
 */
export const suggestGirderHeight = (span: number, bridgeType?: string): number => {
  const ratios: Record<string, number> = {
    SIMPLY_SUPPORTED: 15,
    CONTINUOUS: 18,
    RIGID_FRAME: 18,
    CABLE_STAYED: 60,
    ARCH: 15,
  }

  const ratio = ratios[bridgeType || 'CONTINUOUS'] || 18
  return Math.round((span / ratio) * 100) / 100
}

/**
 * 检查预应力混凝土强度等级
 */
export const validatePrestressConcrete = (grade: string, usePrestress: boolean): {
  valid: boolean
  message?: string
} => {
  if (!usePrestress) return { valid: true }

  const gradeNum = parseInt(grade.replace('C', ''))
  if (gradeNum < 40) {
    return {
      valid: false,
      message: '预应力混凝土主梁强度等级建议不低于C40',
    }
  }

  return { valid: true }
}

/**
 * 检查大跨径桥梁是否需要动力分析
 */
export const checkDynamicAnalysisRequired = (span: number, enableDynamic: boolean): {
  required: boolean
  message?: string
} => {
  if (span > 100 && !enableDynamic) {
    return {
      required: true,
      message: '跨径超过100m，建议启用动力抗风分析（颤振/涡振）以确保桥梁气动稳定性',
    }
  }

  return { required: false }
}

/**
 * 检查高烈度地震区是否需要时程分析
 */
export const checkTimeHistoryRequired = (intensity: string, enableTimeHistory: boolean): {
  required: boolean
  message?: string
} => {
  if ((intensity === '8' || intensity === '9') && !enableTimeHistory) {
    return {
      required: true,
      message: '高烈度地震区（8度/9度），重要桥梁建议启用时程分析法',
    }
  }

  return { required: false }
}

/**
 * 格式化数字（千分位）
 */
export const formatNumber = (num: number, decimals: number = 0): string => {
  return num.toFixed(decimals).replace(/\B(?=(\d{3})+(?!\d))/g, ',')
}

/**
 * 解析跨径布置字符串
 */
export const parseSpanLayout = (layout: string): number[] => {
  return layout
    .split('+')
    .map(s => parseFloat(s.trim()))
    .filter(n => !isNaN(n) && n > 0)
}

/**
 * 计算总跨径
 */
export const calculateTotalSpan = (layout: string): number => {
  const spans = parseSpanLayout(layout)
  return spans.reduce((sum, span) => sum + span, 0)
}
