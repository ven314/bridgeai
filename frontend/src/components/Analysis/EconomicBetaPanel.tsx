import React, { useState, useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import {
  Card, Row, Col, Statistic, Alert, Table, Tag, Button, Space,
  Divider, Segmented, Typography,
} from 'antd'
import {
  ThunderboltOutlined, SafetyCertificateOutlined, DollarOutlined,
  BulbOutlined,
} from '@ant-design/icons'
import { optimizeApi } from '@/services/api'
import type { BridgeDesignParams } from '@/types/bridge'

const { Text, Paragraph } = Typography

// ══════════════════════════════════════════════════════════════
// 类型
// ══════════════════════════════════════════════════════════════

interface EconomicPoint {
  beta: number
  feasible: boolean
  girderHeight?: number
  rebarRatio?: number
  betaAchieved?: number
  buildCost?: number
  fullBridgeCost?: number
  failureCost?: number
  totalCost?: number
  annualPf?: number
  failureShare?: number
}

interface EconomicData {
  feasible: boolean
  points: EconomicPoint[]
  optimal: EconomicPoint
  codeTarget: { beta: number; point: EconomicPoint }
  comparison: {
    verdict: string
    headline: string
    deltaBeta: number
    deltaCost: number
    optFailureShare: number
    codeFailureShare: number
    insights: string[]
    note: string
  }
  recommendation: {
    recommendedBeta: number
    codeLowerBound: number
    economicOptimal: number
    reason: string
    note: string
  }
  settings: {
    designLife: number
    discountRate: number
    deckArea: number
    failureRatio: number
    trafficDelayCost: number
  }
  referenceLines: Array<{ beta: number; label: string; grade: number; kind: string }>
  note: string
}

interface Props {
  params: BridgeDesignParams
}

// ══════════════════════════════════════════════════════════════
// 主面板
// ══════════════════════════════════════════════════════════════

const EconomicBetaPanel: React.FC<Props> = ({ params }) => {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<EconomicData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [consequence, setConsequence] = useState<string>('moderate')

  const run = async (level = consequence) => {
    setLoading(true)
    setError(null)
    try {
      const res = await optimizeApi.runEconomicBeta(params, level)
      setData(res as unknown as EconomicData)
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      setError(err?.response?.data?.detail || err?.message || '计算失败')
    } finally {
      setLoading(false)
    }
  }

  const feasible = useMemo(
    () => (data?.points ?? []).filter(p => p.feasible && typeof p.totalCost === 'number'),
    [data],
  )

  // ── 成本曲线 ──
  const costOption = useMemo(() => {
    if (!feasible.length || !data) return {}
    const opt = data.optimal
    const code = data.codeTarget.point

    return {
      grid: { left: 72, right: 72, top: 56, bottom: 64 },
      tooltip: {
        trigger: 'axis',
        formatter: (ps: Array<{ dataIndex: number }>) => {
          const p = feasible[ps[0]?.dataIndex ?? 0]
          if (!p) return ''
          return (
            `<b>目标 β = ${p.beta.toFixed(2)}</b><br/>` +
            `建设成本 ${p.buildCost?.toFixed(1)} 万元<br/>` +
            `失效损失 ${p.failureCost?.toFixed(3)} 万元<br/>` +
            `<b style="color:#2b6cb0">总成本 ${p.totalCost?.toFixed(3)} 万元</b><br/>` +
            `梁高 ${p.girderHeight?.toFixed(3)} m / 配筋率 ${((p.rebarRatio ?? 0) * 100).toFixed(2)}%`
          )
        },
      },
      legend: {
        data: ['建设成本', '失效损失', '总成本'],
        top: 10,
        textStyle: { fontSize: 11 },
        itemGap: 20,
      },
      xAxis: {
        type: 'value',
        name: '目标可靠指标 β',
        nameLocation: 'middle',
        nameGap: 30,
        min: 'dataMin',
        max: 'dataMax',
        axisLabel: { fontSize: 10, color: '#5b6b7c' },
        splitLine: { lineStyle: { type: 'dashed', color: '#eef1f5' } },
      },
      yAxis: [
        {
          type: 'value',
          name: '成本（万元）',
          nameLocation: 'middle',
          nameGap: 56,
          axisLabel: { fontSize: 10, color: '#5b6b7c' },
          splitLine: { lineStyle: { type: 'dashed', color: '#eef1f5' } },
        },
        {
          // 失效损失单独一根轴
          //
          // 建设成本约 20~26 万元，失效损失 0~4 万元，
          // 量级差 5 倍以上。共用一根轴时失效损失几乎贴在 0 轴上，
          // 看不出随 β 下降的趋势——而这条趋势正是经济最优的成因。
          type: 'value',
          name: '失效损失（万元）',
          nameLocation: 'middle',
          nameGap: 50,
          axisLabel: { fontSize: 10, color: '#c05621' },
          splitLine: { show: false },
          axisLine: { show: true, lineStyle: { color: '#c05621' } },
        },
      ],
      series: [
        {
          name: '建设成本',
          type: 'line',
          smooth: true,
          symbol: 'circle',
          symbolSize: 7,
          lineStyle: { width: 2, color: '#2b6cb0' },
          itemStyle: { color: '#2b6cb0' },
          data: feasible.map(p => [p.beta, p.buildCost]),
        },
        {
          name: '失效损失',
          type: 'line',
          yAxisIndex: 1,
          smooth: true,
          symbol: 'triangle',
          symbolSize: 8,
          lineStyle: { width: 2.5, color: '#c05621', type: 'dashed' },
          itemStyle: { color: '#c05621' },
          areaStyle: {
            color: {
              type: 'linear',
              x: 0, y: 0, x2: 0, y2: 1,
              colorStops: [
                { offset: 0, color: 'rgba(192,86,33,0.18)' },
                { offset: 1, color: 'rgba(192,86,33,0.01)' },
              ],
            },
          },
          data: feasible.map(p => [p.beta, p.failureCost]),
        },
        {
          name: '总成本',
          type: 'line',
          smooth: true,
          symbol: 'diamond',
          symbolSize: 10,
          lineStyle: { width: 3.5, color: '#2f855a' },
          itemStyle: { color: '#2f855a', borderColor: '#fff', borderWidth: 2 },
          data: feasible.map(p => [p.beta, p.totalCost]),
          markPoint: {
            symbol: 'circle',
            symbolSize: 26,
            itemStyle: {
              color: '#d69e2e',
              borderColor: '#fff',
              borderWidth: 3,
              shadowBlur: 10,
              shadowColor: 'rgba(214,158,46,0.5)',
            },
            label: {
              show: true,
              position: 'top',
              formatter: '经济最优',
              color: '#b7791f',
              fontSize: 11,
              fontWeight: 'bold',
            },
            data: [{ coord: [opt.beta, opt.totalCost] }],
          },
          markLine: {
            silent: true,
            symbol: ['none', 'none'],
            lineStyle: { type: 'dashed', color: '#c05621', width: 1.3, opacity: 0.8 },
            label: {
              position: 'end',
              formatter: `规范 β=${code.beta}`,
              color: '#c05621',
              fontSize: 10,
            },
            data: [{ xAxis: code.beta }],
          },
        },
      ],
    }
  }, [feasible, data])

  // ── 表格列 ──
  const columns = [
    {
      title: '目标 β',
      dataIndex: 'beta',
      key: 'beta',
      width: 92,
      render: (v: number) => {
        const isOpt = Math.abs(v - (data?.optimal.beta ?? -1)) < 0.01
        const isCode = Math.abs(v - (data?.codeTarget.beta ?? -1)) < 0.01
        return (
          <span>
            <span style={{ fontFamily: 'var(--mono)', fontWeight: isOpt ? 650 : 450 }}>
              {v.toFixed(2)}
            </span>
            {isOpt && <Tag color="gold" style={{ marginLeft: 4, fontSize: 9 }}>最优</Tag>}
            {isCode && <Tag color="orange" style={{ marginLeft: 4, fontSize: 9 }}>规范</Tag>}
          </span>
        )
      },
    },
    {
      title: '建设成本',
      dataIndex: 'buildCost',
      key: 'buildCost',
      width: 92,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(1)}</span>,
    },
    {
      title: '失效损失',
      dataIndex: 'failureCost',
      key: 'failureCost',
      width: 96,
      render: (v: number) => (
        <span style={{
          fontFamily: 'var(--mono)',
          color: v > 1 ? 'var(--c-danger)' : 'var(--c-text-2)',
        }}>
          {v.toFixed(4)}
        </span>
      ),
    },
    {
      title: '总成本',
      dataIndex: 'totalCost',
      key: 'totalCost',
      width: 96,
      render: (v: number) => (
        <span style={{ fontFamily: 'var(--mono)', fontWeight: 600 }}>{v.toFixed(3)}</span>
      ),
    },
    {
      title: '失效占比',
      dataIndex: 'failureShare',
      key: 'failureShare',
      width: 82,
      render: (v: number) => (
        <span style={{ fontFamily: 'var(--mono)', fontSize: 11 }}>{v.toFixed(3)}%</span>
      ),
    },
    {
      title: '梁高 (m)',
      dataIndex: 'girderHeight',
      key: 'girderHeight',
      width: 82,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)', fontSize: 11 }}>{v.toFixed(3)}</span>,
    },
    {
      title: '配筋率',
      dataIndex: 'rebarRatio',
      key: 'rebarRatio',
      width: 78,
      render: (v: number) => (
        <span style={{ fontFamily: 'var(--mono)', fontSize: 11 }}>{(v * 100).toFixed(2)}%</span>
      ),
    },
  ]

  // ── 未计算状态 ──
  if (!data && !loading && !error) {
    return (
      <div style={{ padding: '16px 0' }}>
        <Card
          style={{
            background: 'linear-gradient(135deg, #f7faff 0%, #eef5ff 100%)',
            border: '1px solid #cfe3ff',
          }}
        >
          <div style={{ textAlign: 'center', padding: '24px 0' }}>
            <SafetyCertificateOutlined style={{ fontSize: 44, color: '#2b6cb0' }} />
            <h2 style={{ margin: '16px 0 8px', fontSize: 19, color: '#0d47a1' }}>
              经济最优可靠度分析
            </h2>
            <Paragraph style={{ fontSize: 13, color: '#5b6b7c', maxWidth: 640, margin: '0 auto 20px' }}>
              规范规定的目标可靠指标 β 是安全底线，但它<b>经济上是否合理</b>？
              本分析沿造价-可靠度前沿逐点计算「建设成本 + 失效损失」，
              找出总成本最低的可靠指标，并与规范目标对比。
            </Paragraph>

            <Space direction="vertical" size={14} style={{ marginBottom: 20 }}>
              <div>
                <Text style={{ fontSize: 12, color: '#5b6b7c', marginRight: 10 }}>
                  失效后果等级：
                </Text>
                <Segmented
                  value={consequence}
                  onChange={(v) => setConsequence(v as string)}
                  options={[
                    { label: '次要', value: 'minor' },
                    { label: '中等', value: 'moderate' },
                    { label: '严重', value: 'severe' },
                  ]}
                />
              </div>
            </Space>

            <div style={{ marginTop: 8 }}>
              <Button
                type="primary"
                size="large"
                icon={<ThunderboltOutlined />}
                onClick={() => run()}
              >
                开始分析
              </Button>
              <div style={{ fontSize: 11, color: '#8fa3b8', marginTop: 10 }}>
                约需 15~30 秒（需计算多个可靠度水平下的最优设计）
              </div>
            </div>
          </div>
        </Card>
      </div>
    )
  }

  if (loading) {
    return (
      <div className="analysis-loader" style={{ padding: '80px 0' }}>
        <div className="analysis-loader-bar" />
        <div className="analysis-loader-text">正在计算经济最优可靠度…</div>
        <div className="analysis-loader-sub">ECONOMIC OPTIMAL RELIABILITY</div>
      </div>
    )
  }

  if (error) {
    return (
      <div>
        <Alert type="error" showIcon message="计算失败" description={error} />
        <div style={{ marginTop: 12 }}>
          <Button onClick={() => run()}>重试</Button>
        </div>
      </div>
    )
  }

  if (!data) return null

  const { optimal, codeTarget, comparison, recommendation, settings } = data

  // 判定颜色
  const verdictColor =
    comparison.verdict === '一致' ? 'var(--c-success)'
      : comparison.verdict === '规范偏保守' ? 'var(--c-primary)'
        : 'var(--c-danger)'

  return (
    <div>
      {/* 顶部结论 */}
      <Alert
        type={
          comparison.verdict === '一致' ? 'success'
            : comparison.verdict === '规范偏保守' ? 'info'
              : 'warning'
        }
        showIcon
        style={{ marginBottom: 16 }}
        message={
          <span style={{ fontSize: 13, fontWeight: 600 }}>
            结论：{comparison.verdict}
          </span>
        }
        description={
          <div style={{ fontSize: 12, lineHeight: 1.9 }}>
            {comparison.headline}
            {comparison.insights.map((ins, i) => (
              <div key={i} style={{ marginTop: 4, color: 'var(--c-text-3)' }}>· {ins}</div>
            ))}
          </div>
        }
      />

      {/* 关键指标 */}
      <Row gutter={14} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card size="small" className="stat-accent-primary">
            <Statistic
              title={
                <span>
                  <SafetyCertificateOutlined style={{ marginRight: 4 }} />
                  经济最优 β
                </span>
              }
              value={optimal.beta}
              precision={2}
              valueStyle={{ color: 'var(--c-primary)', fontFamily: 'var(--mono)', fontSize: 22 }}
            />
            <div style={{ fontSize: 10, color: 'var(--c-text-3)', marginTop: 2 }}>
              总成本 {optimal.totalCost?.toFixed(2)} 万元
            </div>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title="规范目标 β"
              value={codeTarget.beta}
              precision={2}
              valueStyle={{ fontFamily: 'var(--mono)', fontSize: 22 }}
            />
            <div style={{ fontSize: 10, color: 'var(--c-text-3)', marginTop: 2 }}>
              总成本 {codeTarget.point.totalCost?.toFixed(2)} 万元
            </div>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" style={{ borderColor: verdictColor }}>
            <Statistic
              title="成本差异"
              value={Math.abs(comparison.deltaCost)}
              suffix="万元"
              precision={2}
              valueStyle={{ color: verdictColor, fontFamily: 'var(--mono)', fontSize: 20 }}
            />
            <div style={{ fontSize: 10, color: 'var(--c-text-3)', marginTop: 2 }}>
              Δβ = {comparison.deltaBeta > 0 ? '+' : ''}{comparison.deltaBeta.toFixed(2)}
            </div>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" className="stat-accent-success">
            <Statistic
              title={
                <span>
                  <DollarOutlined style={{ marginRight: 4 }} />
                  建议目标 β
                </span>
              }
              value={recommendation.recommendedBeta}
              precision={2}
              valueStyle={{ color: 'var(--c-success)', fontFamily: 'var(--mono)', fontSize: 22 }}
            />
            <div style={{ fontSize: 10, color: 'var(--c-text-3)', marginTop: 2 }}>
              规范下限 {recommendation.codeLowerBound}
            </div>
          </Card>
        </Col>
      </Row>

      {/* 成本曲线 */}
      <Card
        size="small"
        title="成本构成随可靠度的变化"
        style={{ marginBottom: 16 }}
        extra={
          <Space size={8}>
            <Text style={{ fontSize: 11, color: 'var(--c-text-3)' }}>
              失效后果：
            </Text>
            <Segmented
              size="small"
              value={consequence}
              onChange={(v) => {
                setConsequence(v as string)
                run(v as string)
              }}
              options={[
                { label: '次要', value: 'minor' },
                { label: '中等', value: 'moderate' },
                { label: '严重', value: 'severe' },
              ]}
            />
          </Space>
        }
      >
        <ReactECharts
          option={costOption}
          style={{ height: 380 }}
          notMerge
          key={`econ-${feasible.length}-${optimal.beta}`}
        />
        <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 8, lineHeight: 1.8 }}>
          蓝线为建设成本（左轴，随 β 上升），橙线为失效损失（<b style={{ color: '#c05621' }}>右轴</b>，随 β 下降），
          绿线为两者之和（左轴）。<b>绿线的最低点就是经济最优可靠度</b>。
          失效损失量级比建设成本小一个数量级，故单独用右轴显示，以免被压平看不出趋势。
        </div>
      </Card>

      {/* 详细数据 */}
      <Card size="small" title="各可靠度水平的成本明细" style={{ marginBottom: 16 }}>
        <Table
          dataSource={feasible}
          columns={columns}
          pagination={false}
          size="small"
          rowKey="beta"
        />
      </Card>

      {/* 建议 */}
      <Card
        size="small"
        title={<><BulbOutlined /> 目标可靠度建议</>}
        style={{ marginBottom: 16 }}
      >
        <div style={{
          padding: '12px 16px',
          background: 'var(--c-surface-2)',
          borderRadius: 4,
          marginBottom: 12,
        }}>
          <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>
            建议采用 β = {recommendation.recommendedBeta}
          </div>
          <div style={{ fontSize: 12, color: 'var(--c-text-2)', lineHeight: 1.85 }}>
            {recommendation.reason}
          </div>
        </div>
        <Divider style={{ margin: '12px 0' }} />
        <div style={{ fontSize: 11, color: 'var(--c-text-3)', lineHeight: 1.85 }}>
          {recommendation.note}
        </div>
      </Card>

      {/* 计算参数与说明 */}
      <Card size="small" title="计算参数与说明">
        <Row gutter={16} style={{ marginBottom: 12 }}>
          <Col span={5}>
            <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>设计使用年限</div>
            <div style={{ fontFamily: 'var(--mono)', fontSize: 13 }}>{settings.designLife} 年</div>
          </Col>
          <Col span={5}>
            <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>社会折现率</div>
            <div style={{ fontFamily: 'var(--mono)', fontSize: 13 }}>
              {(settings.discountRate * 100).toFixed(0)}%
            </div>
          </Col>
          <Col span={5}>
            <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>桥面面积</div>
            <div style={{ fontFamily: 'var(--mono)', fontSize: 13 }}>{settings.deckArea} m²</div>
          </Col>
          <Col span={4}>
            <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>失效后果</div>
            <div style={{ fontFamily: 'var(--mono)', fontSize: 13 }}>
              {settings.failureRatio} 倍造价
            </div>
          </Col>
          <Col span={5}>
            <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>交通延误成本</div>
            <div style={{ fontFamily: 'var(--mono)', fontSize: 13 }}>
              {settings.trafficDelayCost} 元/车·时
            </div>
          </Col>
        </Row>
        <div style={{ fontSize: 11, color: 'var(--c-text-3)', lineHeight: 1.9 }}>
          {data.note}
        </div>
      </Card>
    </div>
  )
}

export default EconomicBetaPanel
