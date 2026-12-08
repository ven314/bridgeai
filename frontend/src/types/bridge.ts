// 项目基本信息
export interface ProjectInfo {
  projectName: string
  location: string
  designCompany: string
}

// 桥梁基本参数
export interface BridgeBasicParams {
  // 跨径参数
  totalLength?: number
  spanType: 'single' | 'multi' | 'custom'
  spanCount?: number
  customSpans?: string
  calculatedSpan?: number
  
  // 桥型选择
  bridgeType: string[]
  aiRecommend?: boolean
  girderType?: string
  boxCells?: number
  
  // 下部结构
  pierType?: string
  abutmentType?: string
  foundationType?: string
  
  // 截面尺寸
  girderHeightMode: 'auto' | 'manual'
  girderHeight?: number
  deckWidth?: number
  laneCount?: number
  sidewalkWidth?: number
  cantileverLength?: number
  /** 主梁片数（缺省自动推定） */
  girdersCount?: number
  /** 主梁间距 m（缺省按桥宽/梁数） */
  girderSpacing?: number
  /** 横向分布计算方法：auto / lever / eccentric / rigid */
  transverseMethod?: string
  /** 手动指定跨中弯矩横向分布系数（0~1） */
  transverseEtaMoment?: number
  /** 手动指定支点剪力横向分布系数（0~1） */
  transverseEtaShear?: number
}

// 材料参数
export interface MaterialParams {
  // 混凝土
  mainGirderConcrete: string
  pierConcrete: string
  
  // 桥面铺装
  pavementType: 'asphalt' | 'concrete'
  pavementThickness?: number
  
  // 钢材
  rebarGrade: string
  
  // 预应力
  usePrestress: boolean
  prestressType?: 'strand' | 'wire' | 'bar'
  prestressGrade?: string
  prestressSpec?: string
  
  // 结构钢
  structuralSteelGrade?: string
}

// 荷载参数
export interface LoadParams {
  // 汽车荷载
  vehicleLoadGrade: string
  laneReductionMode: 'auto' | 'manual'
  laneReductionFactor?: number
  
  // 人群荷载
  sidewalkLoad: number
  customSidewalkLoad?: number
  
  // 温度效应
  maxTemperature?: number
  minTemperature?: number
  temperatureGradientMode: 'auto' | 'custom'
  
  // 风荷载
  basicWindSpeed?: number
  locationForWind?: string
  terrainCategory: string
  enableStaticWind: boolean
  enableDynamicWind: boolean
  
  // 地震作用
  seismicIntensity: string
  locationForSeismic?: string
  siteCategory: string
  seismicGroup: string
  enableResponseSpectrum: boolean
  enableTimeHistory: boolean
  
  // 其他荷载
  enableWaterPressure: boolean
  waterVelocity?: number
  enableIcePressure: boolean
  iceThickness?: number
  enableShipCollision: boolean
  waterwayGrade?: string
  enableBearingFriction: boolean
}

// 设计要求
export interface DesignRequirements {
  // 设计规范
  designCodes: string[]
  
  // 设计目标
  designLife: number
  safetyGrade: number
  optimizationGoals: string[]
  
  // 施工条件
  constructionMethods: string[]
  aiRecommendConstruction?: boolean
  temporarySupportCondition: 'full' | 'partial' | 'none'
  constructionDuration?: number
  
  // 环境条件
  environmentCategory: string
  hasNavigation: boolean
  waterwayGrade?: string
  navigationWidth?: number
  navigationHeight?: number
  
  // 经济约束
  budgetLimit?: number
  useMaterialPriceMode: 'default' | 'custom'
}

// 完整的桥梁设计参数
export interface BridgeDesignParams {
  projectInfo: ProjectInfo
  basicParams: BridgeBasicParams
  materialParams: MaterialParams
  loadParams: LoadParams
  designRequirements: DesignRequirements
}

// 分析结果
export interface AnalysisResults {
  // 静力分析
  staticAnalysis?: {
    deadLoad: LoadEffect[]
    liveLoad: LoadEffect[]
    temperature: LoadEffect[]
    prestress: LoadEffect[]
  }
  
  // 承载力验算
  capacityCheck?: {
    flexure: CheckResult[]
    shear: CheckResult[]
    torsion: CheckResult[]
    crack: CheckResult[]
    deflection: CheckResult[]
  }
  
  // 抗风分析
  windAnalysis?: {
    staticWind: WindResult
    flutter?: FlutterResult
    vortex?: VortexResult
    buffeting?: BuffetingResult
  }
  
  // 抗震分析
  seismicAnalysis?: {
    responseSpectrum?: SeismicResult
    timeHistory?: SeismicResult
  }
  
  // 动力特性
  dynamicCharacteristics?: {
    frequencies: number[]
    modeShapes: ModeShape[]
  }
  
  // 优化建议
  recommendations?: string[]
}

// 荷载效应
export interface LoadEffect {
  location: string
  moment: number
  shear: number
  axial: number
}

// 验算结果
export interface CheckResult {
  location: string
  demand: number
  capacity: number
  ratio: number
  passed: boolean
  message?: string
}

// 风分析结果
export interface WindResult {
  dragForce: number
  liftForce: number
  moment: number
  passed: boolean
}

export interface FlutterResult {
  criticalWindSpeed: number
  safetyFactor: number
  passed: boolean
  recommendation?: string
}

export interface VortexResult {
  vortexWindSpeed: number[]
  amplitude: number[]
  passed: boolean
}

export interface BuffetingResult {
  rmsDisplacement: number
  peakDisplacement: number
  passed: boolean
}

// 抗震结果
export interface SeismicResult {
  maxDisplacement: number
  maxForce: number
  maxMoment: number
  ductilityDemand: number
  passed: boolean
}

// 振型
export interface ModeShape {
  mode: number
  frequency: number
  period: number
  participation: number
  description: string
}

// AI推荐方案
export interface AIRecommendation {
  bridgeType: string
  score: number
  advantages: string[]
  disadvantages: string[]
  estimatedCost: number
  constructionDifficulty: number
  aesthetics: number
}

// 完整分析响应
export interface AnalysisResponse {
  staticAnalysis?: StaticAnalysisData
  capacityCheck?: CapacityCheckData
  windAnalysis?: WindAnalysisData
  seismicAnalysis?: SeismicAnalysisData
  /** 可靠度分析结果 */
  reliability?: import('./reliability').ReliabilityData
  /** 全生命周期成本 */
  lifecycle?: import('./reliability').LifecycleData
  dynamicCharacteristics?: Record<string, unknown>
  aiRecommendations?: AIRecommendation[]
  recommendations?: string[]
  estimatedCost?: number
  allPassed?: boolean
}

// ── 具体分析数据结构（与后端返回对齐） ──────────────────────────

// 静力分析
export interface StaticLoadEffect {
  location: string
  moment: number
  shear: number
  axial?: number
}

// 横向分布系数
export interface TransverseDistributionData {
  girderCount: number
  spacing: number
  method: string
  coefficients: number[]
  maxCoefficient: number
  maxGirderIndex: number
  supportMethod: string
  supportCoefficients: number[]
  supportMaxCoefficient: number
  note: string
  /** 是否被手动覆盖 */
  manuallyOverridden?: boolean
  /** 程序计算值（用于与手动值对照） */
  computedEtaMoment?: number
  computedEtaShear?: number
}

export interface StaticAnalysisData {
  deadLoad: StaticLoadEffect[]
  liveLoad: StaticLoadEffect[]
  temperature: StaticLoadEffect[]
  /** 单梁活载（已乘横向分布系数） */
  liveLoadSingle?: StaticLoadEffect[]
  deadLoadSingle?: StaticLoadEffect[]
  temperatureSingle?: StaticLoadEffect[]
  /** 承载能力极限状态基本组合结果 */
  combination?: StaticLoadEffect[]
  /** 单梁组合结果（承载力验算采用） */
  combinationSingle?: StaticLoadEffect[]
  /** 荷载横向分布 */
  transverseDistribution?: TransverseDistributionData
  summary: {
    /** 标准值：各单项效应绝对值的最大值（未组合） */
    maxMoment: number
    maxShear: number
    /** 设计值：组合并乘分项系数后，承载力验算采用 */
    designMoment?: number
    designShear?: number
    /** 单梁设计值 */
    designMomentSingle?: number
    designShearSingle?: number
    /** 横向分布 */
    girderCount?: number
    transverseMethod?: string
    etaMoment?: number
    etaShear?: number
    /** 组合公式说明 */
    combinationNote?: string
    /** 恒载集度 kN/m */
    deadLoadIntensity?: number
    /** 主梁截面面积 m² */
    sectionArea?: number
    /** 各跨跨径 */
    spans?: number[]
    /** 是否连续梁 */
    isContinuous?: boolean
  }
}

// 承载力验算
export interface CapacityCheckItem {
  location: string
  demand: number
  capacity: number
  ratio: number
  passed: boolean
  message?: string
}

export interface CapacityCheckData {
  flexure: CapacityCheckItem[]
  shear: CapacityCheckItem[]
  crack: CapacityCheckItem[]
  deflection: CapacityCheckItem[]
  passed: boolean
  summary: {
    maxRatio: number
    totalChecks: number
    passedChecks: number
    /** 设计弯矩 kN·m */
    designMoment?: number
    /** 设计剪力 kN */
    designShear?: number
    /** 配筋面积 mm² */
    rebarArea?: number
    /** 配筋率 % */
    rebarRatio?: number
  }
}

// 抗风分析
export interface StaticWindData {
  designWindSpeed?: number
  dragForce: number
  liftForce: number
  moment: number
  passed: boolean
  message?: string
}

export interface FlutterData {
  criticalWindSpeed: number
  safetyFactor: number
  /** 扭转频率 Hz */
  torsionalFrequency?: number
  /** 折减质量比 */
  massRatio?: number
  /** 单位长度质量 kg/m */
  unitMass?: number
  passed: boolean
  recommendation?: string
  message?: string
}

export interface VortexData {
  vortexWindSpeed: number[]
  amplitude: number[]
  /** 振幅限值 m */
  limit?: number
  strouhal?: number
  /** 共振风速是否落在设计风速可达范围 */
  inRange?: boolean
  passed: boolean
  message?: string
}

export interface BuffetingData {
  rmsDisplacement: number
  peakDisplacement: number
  /** 位移限值 m */
  limit?: number
  turbulenceIntensity?: number
  dragCoefficient?: number
  ratio?: number
  passed: boolean
  message?: string
}

export interface WindAnalysisData {
  staticWind: StaticWindData
  flutter?: FlutterData
  vortex?: VortexData
  buffeting?: BuffetingData
  passed: boolean
}

// 抗震分析
export interface SeismicResponseData {
  maxDisplacement: number
  maxForce: number
  maxMoment: number
  period?: number
  seismicCoeff?: number
  passed: boolean
  message?: string
}

export interface ModeShapeData {
  mode: number
  frequency: number
  period: number
  participationRatio?: number
  description: string
}

export interface DynamicCharacteristicsData {
  modes: ModeShapeData[]
  totalParticipation?: number
  message?: string
}

export interface SeismicAnalysisData {
  responseSpectrum?: SeismicResponseData
  timeHistory?: TimeHistoryData
  dynamicCharacteristics?: DynamicCharacteristicsData
  passed: boolean
}

// 时程分析（真实逐步积分）
export interface MotionModeResult {
  order: number
  period: number
  /** 该阶模态位移 mm */
  sd: number
  participation: number
}

export interface MotionResult {
  key: string
  name: string
  /** 峰值加速度 g */
  pga: number
  /** 缩放系数 */
  scaleFactor: number
  /** 位移响应 mm */
  sd: number
  /** 谱加速度 g */
  sa: number
  /** 地震力 kN */
  force: number
  /** 弯矩 kN·m */
  moment: number
  /** 各阶模态响应 */
  modes: MotionModeResult[]
  /** T1 处谱匹配偏差 */
  t1Deviation: number
  /** 关心区间频谱形状偏差 */
  spectrumDeviation: number
}

export interface TimeHistoryData {
  maxDisplacement: number
  maxForce: number
  maxMoment: number
  avgSpectralAccel?: number
  displacementLimit: number
  motionsUsed: number
  motions: MotionResult[]
  maxT1Deviation?: number
  maxSpectrumDeviation?: number
  passed: boolean
  message?: string
}

// 地震波预设
export interface GroundMotionPreset {
  key: string
  name: string
  description: string
  pga: number
  duration: number
  dominantPeriod: number
  nearFault: boolean
}

// ── 优化结果 ────────────────────────────────────────────────

export interface OptimizationVariables {
  girderHeight: number
  topFlangThickness: number
  bottomFlangThickness: number
  webThickness: number
  rebarRatio: number
  prestressArea: number
}

export interface OptimizationObjectives {
  cost: number
  costWan: number
  weight: number
  safetyReserve: number
  concreteVol: number
}

export interface OptimizationData {
  variables: OptimizationVariables
  objectives: OptimizationObjectives
  constraintsOk: boolean
  iterations: number
  improvements: string[]
}

// ── 施工进度 ────────────────────────────────────────────────

export interface ConstructionPhase {
  key: string
  name: string
  startDay: number
  endDay: number
  duration: number
  /** 占总进度百分比 */
  progressStart: number
  progressEnd: number
  description: string
}

export interface ConstructionSchedule {
  method: string
  methodName: string
  totalDays: number
  segmentCount: number
  segmentDays: number
  phases: ConstructionPhase[]
  notes: string[]
}
