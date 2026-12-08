// 可靠度与全生命周期成本类型定义

// ── 可靠度分析 ──────────────────────────────────────────────

export interface ReliabilitySensitivity {
  name: string
  label: string
  /** 方向余弦，绝对值越大越关键 */
  alpha: number
  absAlpha: number
}

export interface ReliabilityLimitState {
  key: string
  name: string
  /** ultimate 承载能力 / serviceability 正常使用 */
  kind: string
  /** 可靠指标 β */
  beta: number
  /** 失效概率 */
  pf: number
  /** 目标可靠指标 */
  betaTarget: number
  passed: boolean
  margin: number
  iterations: number
  converged: boolean
  /** 设计点（最可能失效时的参数组合） */
  designPoint: Record<string, number>
  sensitivity: ReliabilitySensitivity[]
  responseSurfaceR2?: number | null
  verification: {
    gCenter: number
    gTrue: number
    consistent: boolean
  }
}

export interface ReliabilityVariable {
  name: string
  label: string
  mean: number
  cov: number
  dist: string
  unit: string
}

export interface ReliabilityData {
  limitStates: ReliabilityLimitState[]
  summary: {
    minBeta: number
    controllingCase: string
    controllingBeta: number
    allPassed: boolean
    safetyGrade: number
    designLife: number
  }
  variables: ReliabilityVariable[]
  method: string
  monteCarlo?: {
    samples: number
    checks: Array<{
      key: string
      name: string
      mcBeta: number
      mcPf: number
      failures: number
      samples: number
    }>
  }
}

// ── 帕累托前沿 ──────────────────────────────────────────────

export interface ParetoPoint {
  betaTarget: number
  feasible: boolean
  girderHeight?: number
  rebarRatio?: number
  betaAchieved?: number
  betaFlexure?: number
  betaShear?: number
  cost?: number
  concreteVol?: number
  rebarWeight?: number
  note?: string
}

export interface MarginalCost {
  fromBeta: number
  toBeta: number
  deltaBeta: number
  deltaCost: number
  costPerBeta: number | null
  note: string
}

export interface ParetoData {
  points: ParetoPoint[]
  marginalCost: MarginalCost[]
  recommended: ParetoPoint | null
  referenceBeta: number
  referenceLines: Array<{ beta: number; label: string; grade: number; kind: string }>
  conclusion: string
  note: string
}

// ── 可靠度约束优化 ──────────────────────────────────────────

export interface ReliabilityOptimizationResult {
  feasible: boolean
  optimal?: {
    girderHeight: number
    rebarRatio: number
    betaFlexure: number
    betaShear: number
    betaCrack: number
    betaDeflection: number
    minBeta: number
    concreteVol: number
    rebarWeight: number
    cost: number
  }
  initial?: {
    girderHeight: number
    rebarRatio: number
    minBeta: number | null
    cost: number | null
    feasible: boolean | null
  } | null
  saving?: { costDelta: number; percent: number } | null
  improvement?: string | null
  betaTarget: number
  betaTargetService: number
  candidates?: Array<{
    girderHeight: number
    rebarRatio: number
    minBeta: number
    cost: number
  }>
  message?: string
  note?: string
}

export interface LifecycleCostItem {
  key: string
  name: string
  /** once / annual / interval */
  period: string
  intervalYears: number
  /** 单次金额（万元） */
  amount: number
  /** 现值（万元） */
  presentValue: number
  count: number
  /** 占总现值百分比 */
  share: number
  note: string
}

export interface LifecycleData {
  items: LifecycleCostItem[]
  summary: {
    initialCost: number
    totalPV: number
    maintenancePV: number
    maintenanceRatio: number
    annualAnnuity: number
    lifeCycleFactor: number
    discountRate: number
    designLife: number
    perM2Total?: number | null
    perM2Initial?: number | null
    /** 设计是否可行（年失效概率是否在合理范围） */
    feasible?: boolean
    annualFailureProb?: number
  }
  note: string
  /** 设计不可行时的警示 */
  warning?: string | null
  basis?: {
    initialCost: number
    unitCost?: number
    spanFactor?: number
    deckArea: number
    materialOnlyCost?: number
    minBeta: number
    annualFailureProb: number
    note?: string
  }
}
