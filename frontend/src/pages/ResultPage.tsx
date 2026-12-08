import React, { useState, useEffect, lazy, Suspense } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Tabs, Button, Space, message, Result, Modal, Skeleton } from 'antd'
import { LeftOutlined, DownloadOutlined, FileTextOutlined, BookOutlined, ThunderboltOutlined, SwapOutlined, ExperimentOutlined, FileImageOutlined, SafetyCertificateOutlined, BuildOutlined } from '@ant-design/icons'
import RecommendationPanel from '@/components/Analysis/RecommendationPanel'
import StaticAnalysisPanel from '@/components/Analysis/StaticAnalysisPanel'
import CapacityCheckPanel from '@/components/Analysis/CapacityCheckPanel'
import WindAnalysisPanel from '@/components/Analysis/WindAnalysisPanel'
import SeismicAnalysisPanel from '@/components/Analysis/SeismicAnalysisPanel'
import OptimizationPanel from '@/components/Analysis/OptimizationPanel'
import ReliabilityPanel from '@/components/Analysis/ReliabilityPanel'
import LifecyclePanel from '@/components/Analysis/LifecyclePanel'
import ConstructionStagePanel from '@/components/Analysis/ConstructionStagePanel'
import EconomicBetaPanel from '@/components/Analysis/EconomicBetaPanel'
import SchemeComparePanel from '@/components/Analysis/SchemeComparePanel'
import BenchmarkPanel from '@/components/Analysis/BenchmarkPanel'
import DrawingPanel from '@/components/Analysis/DrawingPanel'
import VerificationPanel from '@/components/Analysis/VerificationPanel'
import SubstructurePanel from '@/components/Analysis/SubstructurePanel'
import { analysisApi, designApi, reportApi } from '@/services/api'
import type {
  BridgeDesignParams,
  AIRecommendation,
  StaticAnalysisData,
  CapacityCheckData,
  WindAnalysisData,
  SeismicAnalysisData,
} from '@/types/bridge'
import type { ReliabilityData, LifecycleData } from '@/types/reliability'
import './ResultPage.css'

// 重型组件按需加载：Three.js 与 ECharts 不会进入首屏 bundle
const BridgeModel3D = lazy(() => import('@/components/Visualization/BridgeModel3D'))
const InternalForceChart = lazy(() => import('@/components/Visualization/InternalForceChart'))
const ConstructionSimulation = lazy(() => import('@/components/Visualization/ConstructionSimulation'))

interface AnalysisResults {
  recommendations?: AIRecommendation[]
  staticAnalysis?: StaticAnalysisData
  capacityCheck?: CapacityCheckData
  windAnalysis?: WindAnalysisData
  seismicAnalysis?: SeismicAnalysisData
  reliability?: ReliabilityData
  lifecycle?: LifecycleData
}

// 重型标签页统一加载占位
const PanelLoading: React.FC<{ label: string }> = ({ label }) => (
  <div style={{ padding: '24px 0' }}>
    <Skeleton active paragraph={{ rows: 6 }} />
    <div style={{ textAlign: 'center', color: 'var(--c-text-3)', fontSize: 12, marginTop: 8 }}>
      正在加载{label}…
    </div>
  </div>
)

// 计算等待占位（Spin 裸用不显示文字，这里用统一的等待块）
const PanelWaiting: React.FC<{ label: string }> = ({ label }) => (
  <div className="analysis-loader" style={{ padding: '70px 0' }}>
    <div className="analysis-loader-bar" />
    <div className="analysis-loader-text">{label}计算中…</div>
    <div className="analysis-loader-sub">ENGINE ANALYSIS · PLEASE WAIT</div>
  </div>
)

// 主加载屏：品牌图标 + 进度光带
const AnalysisLoader: React.FC = () => (
  <div className="analysis-loader">
    <div className="analysis-loader-mark">
      <svg viewBox="0 0 22 22" fill="none" xmlns="http://www.w3.org/2000/svg">
        <line x1="2" y1="13" x2="20" y2="13" stroke="currentColor" strokeWidth="1.5" />
        <line x1="7" y1="3" x2="7" y2="13" stroke="currentColor" strokeWidth="1.5" />
        <line x1="15" y1="3" x2="15" y2="13" stroke="currentColor" strokeWidth="1.5" />
        <line x1="7" y1="4" x2="2" y2="12" stroke="currentColor" strokeWidth="0.8" opacity="0.6" />
        <line x1="7" y1="4" x2="11" y2="12" stroke="currentColor" strokeWidth="0.8" opacity="0.6" />
        <line x1="15" y1="4" x2="11" y2="12" stroke="currentColor" strokeWidth="0.8" opacity="0.6" />
        <line x1="15" y1="4" x2="20" y2="12" stroke="currentColor" strokeWidth="0.8" opacity="0.6" />
        <path d="M2 13 Q11 6 20 13" stroke="currentColor" strokeWidth="1" opacity="0.5" fill="none" />
      </svg>
    </div>
    <div className="analysis-loader-text">正在进行结构分析，请稍候…</div>
    <div className="analysis-loader-bar" />
    <div className="analysis-loader-sub">STATIC · CAPACITY · WIND · SEISMIC</div>
  </div>
)

const ResultPage: React.FC = () => {
  const location = useLocation()
  const navigate = useNavigate()
  const params = location.state?.params as BridgeDesignParams | undefined

  const [loading, setLoading] = useState(false)
  const [activeTab, setActiveTab] = useState('economic')
  const [results, setResults] = useState<AnalysisResults>({})
  const [reportLoading, setReportLoading] = useState(false)
  const [reportVisible, setReportVisible] = useState(false)
  const [reportHtml, setReportHtml] = useState('')

  useEffect(() => {
    if (!params) {
      message.error('缺少设计参数，请重新提交')
      navigate('/design')
      return
    }
    runAnalysis(params)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params])

  /**
   * 横向分布参数变更：更新覆盖状态并重算静力与承载力
   *
   * 只重算这两项即可——抗风、抗震、可靠度的结论不受横向分布影响
   * （它们是整体结构层面的分析），重算全部会浪费十几秒。
   */
  const handleTransverseChange = async (patch: Record<string, unknown>) => {
    const cleaned: Record<string, unknown> = {}
    Object.entries(patch).forEach(([k, v]) => {
      if (v !== null && v !== undefined && v !== '') cleaned[k] = v
    })
    if (!params) return

    setLoading(true)
    try {
      const merged = {
        ...params,
        basicParams: { ...params.basicParams, ...cleaned },
      } as BridgeDesignParams
      const r = await analysisApi.runFullAnalysis(merged)
      setResults(prev => ({
        ...prev,
        staticAnalysis: r.staticAnalysis,
        capacityCheck: r.capacityCheck,
        reliability: r.reliability,
        lifecycle: r.lifecycle,
      }))
      message.success('已按新的横向分布参数重新计算')
    } catch (error) {
      console.error('Recompute failed:', error)
      message.error('重新计算失败')
    } finally {
      setLoading(false)
    }
  }

  const runAnalysis = async (params: BridgeDesignParams) => {
    setLoading(true)
    try {
      // 1. AI推荐
      const recs = await designApi.getRecommendations(params)
      setResults(prev => ({ ...prev, recommendations: recs }))

      // 2. 完整分析
      const analysisResults = await analysisApi.runFullAnalysis(params)
      setResults(prev => ({
        ...prev,
        staticAnalysis: analysisResults.staticAnalysis,
        capacityCheck: analysisResults.capacityCheck,
        windAnalysis: analysisResults.windAnalysis,
        seismicAnalysis: analysisResults.seismicAnalysis,
        reliability: analysisResults.reliability,
        lifecycle: analysisResults.lifecycle,
      }))

      message.success('分析计算完成')
    } catch (error) {
      console.error('Analysis failed:', error)
      message.error('分析计算失败，请检查参数后重试')
    } finally {
      setLoading(false)
    }
  }

  const handleBack = () => {
    navigate('/design', { state: { params } })
  }

  const handleGenerateReport = async () => {
    if (!params) return
    setReportLoading(true)
    try {
      const html = await reportApi.generateReport(params)
      setReportHtml(html)
      setReportVisible(true)
    } catch (error) {
      console.error('Report generation failed:', error)
      message.error('报告生成失败，请重试')
    } finally {
      setReportLoading(false)
    }
  }

  const handleExportReport = () => {
    if (!reportHtml) {
      message.warning('请先生成报告')
      return
    }
    const win = window.open('', '_blank')
    if (win) {
      win.document.write(reportHtml)
      win.document.close()
      win.focus()
      message.success('报告已在新窗口打开，可用 Ctrl+P 保存为 PDF')
    } else {
      message.error('浏览器拦截了弹出窗口，请允许弹窗')
    }
  }

  /**
   * 导出设计计算书
   *
   * 与报告的差别：计算书是面向审查归档的完整版，含逐项计算过程、
   * 规范条文号、校核清单与签字栏。耗时略长（要跑可靠度分析）。
   */
  const [bookLoading, setBookLoading] = useState(false)

  const handleExportBook = async () => {
    if (!params) return
    setBookLoading(true)
    try {
      const html = await reportApi.generateCalculationBook(params)
      const win = window.open('', '_blank')
      if (win) {
        win.document.write(html)
        win.document.close()
        win.focus()
        message.success('计算书已在新窗口打开，可用 Ctrl+P 打印为 PDF 归档')
      } else {
        message.error('浏览器拦截了弹出窗口，请允许弹窗')
      }
    } catch (error) {
      console.error('Calculation book generation failed:', error)
      message.error('计算书生成失败，请重试')
    } finally {
      setBookLoading(false)
    }
  }

  if (!params) {
    return (
      <Result
        status="404"
        title="缺少设计参数"
        subTitle="请先完成参数输入"
        extra={
          <Button type="primary" onClick={() => navigate('/design')}>
            返回设计
          </Button>
        }
      />
    )
  }

  const tabs = [
    {
      key: 'economic',
      label: (
        <span>
          <ThunderboltOutlined style={{ marginRight: 4 }} />
          经济最优
        </span>
      ),
      children: <EconomicBetaPanel params={params} />,
    },
    {
      key: 'model',
      label: '3D模型',
      children: (
        <Suspense fallback={<PanelLoading label="3D模型" />}>
          <BridgeModel3D params={params} />
        </Suspense>
      ),
    },
    {
      key: 'forces',
      label: '内力图',
      children: (
        <Suspense fallback={<PanelLoading label="内力图" />}>
          <InternalForceChart params={params} />
        </Suspense>
      ),
    },
    {
      key: 'construction',
      label: '施工仿真',
      children: (
        <Suspense fallback={<PanelLoading label="施工仿真" />}>
          <ConstructionSimulation params={params} />
        </Suspense>
      ),
    },
    {
      key: 'stages',
      label: '施工阶段受力',
      children: (
        <Suspense fallback={<PanelLoading label="施工阶段受力" />}>
          <ConstructionStagePanel params={params} />
        </Suspense>
      ),
    },
    {
      key: 'drawings',
      label: (
        <span>
          <FileImageOutlined style={{ marginRight: 4 }} />
          施工图
        </span>
      ),
      children: <DrawingPanel params={params} />,
    },
    {
      key: 'substructure',
      label: (
        <span>
          <BuildOutlined style={{ marginRight: 4 }} />
          下部结构
        </span>
      ),
      children: <SubstructurePanel params={params} />,
    },
    {
      key: 'verification',
      label: (
        <span>
          <SafetyCertificateOutlined style={{ marginRight: 4 }} />
          验证体系
        </span>
      ),
      children: <VerificationPanel />,
    },
    {
      key: 'compare',
      label: (
        <span>
          <SwapOutlined style={{ marginRight: 4 }} />
          方案对比
        </span>
      ),
      children: <SchemeComparePanel baseParams={params} />,
    },
    {
      key: 'benchmark',
      label: (
        <span>
          <ExperimentOutlined style={{ marginRight: 4 }} />
          验证算例
        </span>
      ),
      children: <BenchmarkPanel />,
    },
    {
      key: 'optimization',
      label: '参数优化',
      children: <OptimizationPanel params={params} />,
    },
    {
      key: 'recommendations',
      label: 'AI推荐方案',
      children: results.recommendations ? (
        <RecommendationPanel recommendations={results.recommendations} />
      ) : (
        <PanelWaiting label="AI推荐" />
      ),
    },
    {
      key: 'static',
      label: '静力分析',
      children: results.staticAnalysis ? (
        <StaticAnalysisPanel
          results={results.staticAnalysis}
          onTransverseChange={handleTransverseChange}
        />
      ) : (
        <PanelWaiting label="静力分析" />
      ),
    },
    {
      key: 'capacity',
      label: '承载力验算',
      children: results.capacityCheck ? (
        <CapacityCheckPanel
          results={results.capacityCheck}
          girderType={params?.basicParams?.girderType}
          girderHeight={
            (params?.basicParams?.girderHeight || 2.5) * 1000
          }
          deckWidth={(params?.basicParams?.deckWidth || 12) * 1000}
          girderCount={results.staticAnalysis?.summary?.girderCount ?? 1}
        />
      ) : (
        <PanelWaiting label="承载力验算" />
      ),
    },
    {
      key: 'wind',
      label: '抗风分析',
      children: results.windAnalysis ? (
        <WindAnalysisPanel results={results.windAnalysis} />
      ) : (
        <PanelWaiting label="抗风分析" />
      ),
    },
    {
      key: 'seismic',
      label: '抗震分析',
      children: results.seismicAnalysis ? (
        <SeismicAnalysisPanel results={results.seismicAnalysis} />
      ) : (
        <PanelWaiting label="抗震分析" />
      ),
    },
    {
      key: 'reliability',
      label: '可靠度分析',
      children: results.reliability ? (
        <ReliabilityPanel results={results.reliability} />
      ) : (
        <PanelWaiting label="可靠度分析" />
      ),
    },
    {
      key: 'lifecycle',
      label: '全寿命成本',
      children: results.lifecycle ? (
        <LifecyclePanel results={results.lifecycle} />
      ) : (
        <PanelWaiting label="全寿命成本" />
      ),
    },
  ]

  return (
    <div className="result-page">
      <div className="result-header">
        <Space>
          <Button icon={<LeftOutlined />} onClick={handleBack}>
            返回修改参数
          </Button>
          <span className="result-title">
            {params.projectInfo.projectName}
            <span className="subtitle">分析结果</span>
          </span>
        </Space>
        <Space>
          <Button
            icon={<FileTextOutlined />}
            onClick={handleGenerateReport}
            loading={reportLoading}
          >
            生成报告
          </Button>
          <Button
            icon={<BookOutlined />}
            onClick={handleExportBook}
            loading={bookLoading}
          >
            导出计算书
          </Button>
          <Button type="primary" icon={<DownloadOutlined />} onClick={handleExportReport}>
            导出报告
          </Button>
        </Space>
      </div>

      <div className="result-content">
        {loading ? (
          <AnalysisLoader />
        ) : (
          <Tabs
            activeKey={activeTab}
            onChange={setActiveTab}
            items={tabs}
            type="card"
          />
        )}
      </div>

      {/* 报告预览弹窗 */}
      <Modal
        title="设计计算报告预览"
        open={reportVisible}
        onCancel={() => setReportVisible(false)}
        width={900}
        footer={[
          <Button key="close" onClick={() => setReportVisible(false)}>
            关闭
          </Button>,
          <Button key="export" type="primary" onClick={handleExportReport}>
            在新窗口打开（可打印 PDF）
          </Button>,
        ]}
      >
        <iframe
          title="report-preview"
          srcDoc={reportHtml}
          style={{ width: '100%', height: '70vh', border: 'none', background: '#fff' }}
        />
      </Modal>
    </div>
  )
}

export default ResultPage
