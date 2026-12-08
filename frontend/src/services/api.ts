import axios from 'axios'
import type {
  BridgeDesignParams,
  AnalysisResponse,
  AIRecommendation,
  OptimizationData,
  ConstructionSchedule,
} from '@/types/bridge'
import type {
  ParetoData,
  ReliabilityOptimizationResult,
} from '@/types/reliability'

const API_BASE = '/api'

const apiClient = axios.create({
  baseURL: API_BASE,
  timeout: 60000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// 请求拦截器
apiClient.interceptors.request.use(
  (config) => {
    // 可以在这里添加token等
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// 响应拦截器
apiClient.interceptors.response.use(
  (response) => response.data,
  (error) => {
    console.error('API Error:', error)
    return Promise.reject(error)
  }
)

export const designApi = {
  // 参数验证
  validateParams: (params: BridgeDesignParams) => {
    return apiClient.post('/design/validate', params)
  },

  // AI推荐桥型
  getRecommendations: (params: BridgeDesignParams): Promise<AIRecommendation[]> => {
    return apiClient.post('/design/recommend', params)
  },

  // 提交设计任务
  submitDesign: (params: BridgeDesignParams) => {
    return apiClient.post('/design/submit', params)
  },

  // 查询任务结果
  getTaskResult: (taskId: string) => {
    return apiClient.get(`/design/task/${taskId}`)
  },
}

export const analysisApi = {
  // 静力分析
  runStaticAnalysis: (params: BridgeDesignParams) => {
    return apiClient.post('/analysis/static', params)
  },

  // 承载力验算
  runCapacityCheck: (params: BridgeDesignParams) => {
    return apiClient.post('/analysis/capacity', params)
  },

  // 抗风分析
  runWindAnalysis: (params: BridgeDesignParams) => {
    return apiClient.post('/analysis/wind', params)
  },

  // 抗震分析
  runSeismicAnalysis: (params: BridgeDesignParams) => {
    return apiClient.post('/analysis/seismic', params)
  },

  // 施工阶段分析（结构受力，非工期估算）
  runConstructionStages: (params: BridgeDesignParams, segments = 6) => {
    return apiClient.post(
      `/analysis/construction-stages?segments=${segments}`,
      params,
      { timeout: 180000 },
    )
  },

  // 完整分析
  runFullAnalysis: (params: BridgeDesignParams): Promise<AnalysisResponse> => {
    return apiClient.post('/analysis/full', params)
  },
}

export const optimizeApi = {
  // 多目标优化
  runOptimization: (params: BridgeDesignParams): Promise<OptimizationData> => {
    return apiClient.post('/optimize/run', params)
  },

  // 可靠度约束优化
  runReliabilityOptimization: (
    params: BridgeDesignParams,
    hSteps = 6,
    bisectIter = 8,
  ): Promise<ReliabilityOptimizationResult> => {
    return apiClient.post(
      `/optimize/reliability?hSteps=${hSteps}&bisectIter=${bisectIter}`,
      params,
    )
  },

  // 造价-可靠度帕累托前沿（耗时较长，默认超时 180s）
  runPareto: (
    params: BridgeDesignParams,
    hSteps = 6,
    bisectIter = 8,
    points = 7,
  ): Promise<ParetoData> => {
    return apiClient.post(
      `/optimize/pareto?hSteps=${hSteps}&bisectIter=${bisectIter}&points=${points}`,
      params,
      { timeout: 180000 },
    )
  },

  // 经济最优可靠度（总成本最小化，含失效损失）
  runEconomicBeta: (
    params: BridgeDesignParams,
    failureConsequence = 'moderate',
    hSteps = 5,
    bisectIter = 7,
  ) => {
    return apiClient.post(
      `/optimize/economic-beta?hSteps=${hSteps}&bisectIter=${bisectIter}` +
      `&failureConsequence=${failureConsequence}`,
      params,
      { timeout: 300000 },
    )
  },
}

export const reportApi = {
  // 生成HTML报告（面向汇报）
  generateReport: (params: BridgeDesignParams): Promise<string> => {
    return apiClient.post('/report/generate', params)
  },

  // 生成设计计算书（面向审查归档，含完整计算过程）
  generateCalculationBook: (params: BridgeDesignParams): Promise<string> => {
    return apiClient.post('/report/calculation-book', params, {
      timeout: 180000,
    })
  },

  // 生成文本摘要
  generateTextReport: (params: BridgeDesignParams) => {
    return apiClient.post('/report/text', params)
  },
}

export const constructionApi = {
  // 施工进度计划
  getSchedule: (params: BridgeDesignParams): Promise<ConstructionSchedule> => {
    return apiClient.post('/construction/schedule', params)
  },
}

// ══════════════════════════════════════════════════════════════
// 高级功能：基准算例 / 多方案对比
// ══════════════════════════════════════════════════════════════

export const advancedApi = {
  // 基准算例（手算 vs 软件，公开计算过程）
  getBenchmarks: (): Promise<unknown> => {
    return apiClient.get('/advanced/benchmarks', { timeout: 180000 })
  },

  // 多方案对比
  compareSchemes: (
    schemes: BridgeDesignParams[],
    weights?: Record<string, number>,
    rebarMargin = 1.0,
  ): Promise<unknown> => {
    return apiClient.post(
      '/advanced/compare',
      { schemes, weights, rebarMargin },
      { timeout: 600000 },
    )
  },
}

// ══════════════════════════════════════════════════════════════
// 施工图生成
// ══════════════════════════════════════════════════════════════

export const drawingsApi = {
  // 图纸清单（仅元数据）
  listDrawings: (params: BridgeDesignParams, sheet = 'A2'): Promise<unknown> => {
    return apiClient.post(`/drawings/list?sheet=${sheet}`, params, { timeout: 180000 })
  },

  // 全套图纸（含 SVG 内容）
  getAllDrawings: (params: BridgeDesignParams, sheet = 'A2'): Promise<unknown> => {
    return apiClient.post(`/drawings/all?sheet=${sheet}`, params, { timeout: 300000 })
  },

  // 单张 SVG（返回原始文本）
  getElevationSvg: async (params: BridgeDesignParams, sheet = 'A2'): Promise<string> => {
    const r = await apiClient.post(`/drawings/elevation?sheet=${sheet}`, params, {
      timeout: 120000,
      responseType: 'text',
    })
    return r as unknown as string
  },

  // 图纸集 PDF（封面+目录+三张图，共 5 页）
  getDrawingSetPdf: (params: BridgeDesignParams, sheet = 'A2'): Promise<Blob> => {
    return apiClient
      .post(`/drawings/pdf?sheet=${sheet}`, params, {
        timeout: 300000,
        responseType: 'blob',
      })
      .then((r) => r as unknown as Blob)
  },

  // DXF 导出（AutoCAD 可编辑）
  getDxf: (
    params: BridgeDesignParams,
    sheet = 'A2',
    which = 'all',
  ): Promise<Blob> => {
    return apiClient
      .post(`/drawings/dxf?sheet=${sheet}&which=${which}`, params, {
        timeout: 300000,
        responseType: 'blob',
      })
      .then((r) => r as unknown as Blob)
  },

  // 图纸可调参数说明
  getDrawingParams: (params: BridgeDesignParams): Promise<unknown> => {
    return apiClient.post('/drawings/params', params, { timeout: 60000 })
  },
}

export default apiClient
// ══════════════════════════════════════════════════════════════
// 验证体系
// ══════════════════════════════════════════════════════════════

export const verificationApi = {
  // 验证体系总览（脚本清单、检查项、已知局限）
  getStatus: (): Promise<unknown> => {
    return apiClient.get('/verification/status', { timeout: 60000 })
  },

  // 已知局限清单
  getLimitations: (): Promise<unknown> => {
    return apiClient.get('/verification/limitations', { timeout: 60000 })
  },

  // 各模块验证详情
  getModules: (): Promise<unknown> => {
    return apiClient.get('/verification/modules', { timeout: 60000 })
  },
}
// ══════════════════════════════════════════════════════════════
// 下部结构
// ══════════════════════════════════════════════════════════════

export const substructureApi = {
  // 下部结构完整设计
  design: (design: BridgeDesignParams, substructure?: unknown): Promise<unknown> => {
    return apiClient.post(
      '/substructure/design',
      { design, substructure },
      { timeout: 180000 },
    )
  },

  // 基础形式推荐
  recommend: (soil: unknown, verticalLoad: number, pierHeight: number): Promise<unknown> => {
    return apiClient.post('/substructure/recommend', { soil, verticalLoad, pierHeight })
  },

  // 默认参数
  getDefaults: (): Promise<unknown> => {
    return apiClient.get('/substructure/defaults')
  },

  // 土层类型
  getSoilTypes: (): Promise<unknown> => {
    return apiClient.get('/substructure/soil-types')
  },
}