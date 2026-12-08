import React, { useState, useEffect } from 'react'
import ReactECharts from 'echarts-for-react'
import {
  Card, Row, Col, Statistic, Table, Tag, Alert, Descriptions, Divider, Empty,
} from 'antd'
import { analysisApi } from '@/services/api'
import type { BridgeDesignParams } from '@/types/bridge'

interface StageData {
  name: string
  step: number
  activeElements: number
  totalElements: number
  progress: number
  maxMoment: number
  maxMomentLocation: number
  minMoment: number
  minMomentLocation: number
  maxDeflection: number
  supportMoment: number
  description: string
}

interface CreepData {
  params: {
    f_cm: number
    h0: number
    humidity: number
    t0: number
    wallThickness: number
    designLife: number
    note: string
  }
  phiCurve: Array<{ t: number; phi: number }>
  shrinkCurve: Array<{ t: number; eps: number }>
  contributions: Array<{
    loadTime: number
    ratio: number
    creepMultiplier: number
    totalMultiplier: number
  }>
  summary: {
    phiInfinity: number
    shrinkInfinityMicro: number
    longTermMultiplier: number
  }
  deflectionGrowth: {
    longTermMultiplier: number
    creepPart: number
    note: string
  }
  note: string
}

interface PrestressData {
  tendons: Array<{
    name: string
    area: number
    conStress: number
    conForce: number
    totalLoss: number
    effectiveStress: number
    effectiveForce: number
    lossRatio: number
    losses: Array<{
      key: string
      name: string
      value: number
      formula: string
      note: string
    }>
  }>
  summary: {
    tendonCount: number
    totalArea: number
    totalConForce: number
    totalEffectiveForce: number
    averageLossRatio: number
  }
  lossSummary: Record<string, { name: string; average: number; max: number }>
  equivalentLoad: {
    equivalentLoad: number
    equivalentLoadDirection: string
    endMoment: number
    axialForce: number
    eccentricity: number
    span: number
    note: string
  }
  designBasis: {
    tendonCount: number
    strandPerTendon: number
    span: number
    eccentricity: number
    curvatureDeg: number
    creepPhi: number
  }
  note: string
}

interface ConstructionStageData {
  method: string
  methodName: string
  spanCount: number
  spans: number[]
  totalLength: number
  girderHeight: number
  deadLoadIntensity: number
  EI: number
  stages: StageData[]
  summary: {
    stageCount: number
    maxStageMoment: number
    controlStage: string
    finalMoment: number
    redistribution: number
    redistributionNote?: string
  }
  finalMomentDistribution: Array<{ x: number; moment: number }>
  notes: string[]
  limitations: string[]
  creep?: CreepData | null
  prestress?: PrestressData | null
  longTermDeflection?: {
    instant: number
    longTerm: number
    growthFactor: number
    note: string
  } | null
}

interface Props {
  params: BridgeDesignParams
}

const ConstructionStagePanel: React.FC<Props> = ({ params }) => {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<ConstructionStageData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    const run = async () => {
      setLoading(true)
      setError(null)
      try {
        const res = await analysisApi.runConstructionStages(params, 6)
        if (!cancelled) setData((res as unknown) as ConstructionStageData)
      } catch (e: unknown) {
        const err = e as { response?: { data?: { detail?: string } }; message?: string }
        if (!cancelled) {
          setError(err?.response?.data?.detail || err?.message || '计算失败')
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    run()
    return () => { cancelled = true }
  }, [params])

  if (loading) {
    return (
      <div className="analysis-loader" style={{ padding: '60px 0' }}>
        <div className="analysis-loader-bar" />
        <div className="analysis-loader-text">施工阶段分析中…</div>
        <div className="analysis-loader-sub">STAGED CONSTRUCTION ANALYSIS</div>
      </div>
    )
  }

  if (error) {
    return <Alert type="error" showIcon message="施工阶段分析失败" description={error} />
  }

  if (!data) return <Empty description="暂无施工阶段数据" />

  const { stages, summary } = data

  // ── 阶段内力演化曲线 ──
  const evolutionOption = {
    grid: { left: 70, right: 60, top: 50, bottom: 70 },
    tooltip: {
      trigger: 'axis',
      formatter: (ps: Array<{ name: string; seriesName: string; value: number; dataIndex: number }>) => {
        const st = stages[ps[0]?.dataIndex ?? 0]
        if (!st) return ''
        return (
          `<b>${st.name}</b><br/>` +
          `进度 ${st.progress.toFixed(0)}%（${st.activeElements}/${st.totalElements} 单元）<br/>` +
          `墩顶弯矩 ${st.supportMoment.toFixed(0)} kN·m<br/>` +
          `最大弯矩 ${st.maxMoment.toFixed(0)} kN·m<br/>` +
          `最小弯矩 ${st.minMoment.toFixed(0)} kN·m<br/>` +
          `最大挠度 ${st.maxDeflection.toFixed(2)} mm`
        )
      },
    },
    legend: {
      data: ['墩顶弯矩', '截面最大弯矩', '截面最小弯矩'],
      top: 8,
      textStyle: { fontSize: 11 },
    },
    xAxis: {
      type: 'category',
      data: stages.map(s => s.name.replace('（', '\n（')),
      axisLabel: { fontSize: 10, interval: 0, rotate: 20 },
      axisLine: { lineStyle: { color: '#c9d1dc' } },
    },
    yAxis: [
      {
        type: 'value',
        name: '弯矩 (kN·m)',
        nameTextStyle: { fontSize: 11 },
        axisLabel: { fontSize: 10 },
        splitLine: { lineStyle: { type: 'dashed', color: '#eef1f5' } },
      },
      {
        type: 'value',
        name: '挠度 (mm)',
        nameTextStyle: { fontSize: 11 },
        axisLabel: { fontSize: 10 },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: '墩顶弯矩',
        type: 'line',
        data: stages.map(s => s.supportMoment),
        lineStyle: { width: 2.5, color: '#c05621' },
        itemStyle: { color: '#c05621' },
        symbol: 'circle',
        symbolSize: 7,
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { type: 'dashed', color: '#999', width: 1 },
          data: [{ yAxis: 0 }],
        },
      },
      {
        name: '截面最大弯矩',
        type: 'line',
        data: stages.map(s => s.maxMoment),
        lineStyle: { width: 2, color: '#2b6cb0' },
        itemStyle: { color: '#2b6cb0' },
        symbol: 'circle',
        symbolSize: 6,
      },
      {
        name: '截面最小弯矩',
        type: 'line',
        data: stages.map(s => s.minMoment),
        lineStyle: { width: 2, color: '#805ad5' },
        itemStyle: { color: '#805ad5' },
        symbol: 'circle',
        symbolSize: 6,
      },
      {
        name: '挠度',
        type: 'line',
        yAxisIndex: 1,
        data: stages.map(s => s.maxDeflection),
        lineStyle: { width: 1.5, color: '#2f855a', type: 'dashed' },
        itemStyle: { color: '#2f855a' },
        symbol: 'diamond',
        symbolSize: 7,
      },
    ],
  }

  // ── 成桥弯矩分布 ──
  const dist = data.finalMomentDistribution
  const momentDistOption = {
    grid: { left: 70, right: 40, top: 30, bottom: 50 },
    tooltip: {
      trigger: 'axis',
      formatter: (ps: Array<{ value: number[] }>) =>
        `x = ${ps[0]?.value?.[0]?.toFixed(1)} m<br/>M = ${ps[0]?.value?.[1]?.toFixed(0)} kN·m`,
    },
    xAxis: {
      type: 'value',
      name: '桥梁纵向 (m)',
      nameLocation: 'middle',
      nameGap: 28,
      nameTextStyle: { fontSize: 11 },
      axisLabel: { fontSize: 10 },
      axisLine: { lineStyle: { color: '#c9d1dc' } },
    },
    yAxis: {
      type: 'value',
      name: '弯矩 (kN·m)',
      nameTextStyle: { fontSize: 11 },
      axisLabel: { fontSize: 10 },
      splitLine: { lineStyle: { type: 'dashed', color: '#eef1f5' } },
    },
    series: [
      {
        type: 'line',
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 2.5, color: '#2b6cb0' },
        lineStyle2: undefined,
        data: dist.map(d => [d.x, d.moment]),
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { type: 'dashed', color: '#999' },
          label: { fontSize: 10 },
          data: [{ yAxis: 0 }],
        },
      },
    ],
  }

  const stageColumns = [
    {
      title: '阶段',
      dataIndex: 'name',
      key: 'name',
      render: (v: string, r: StageData) => (
        <span>
          <span style={{ fontWeight: 500 }}>{v}</span>
          {r.step === summary.stageCount && (
            <Tag color="orange" style={{ marginLeft: 6, fontSize: 10 }}>体系转换</Tag>
          )}
        </span>
      ),
    },
    {
      title: '进度',
      dataIndex: 'progress',
      key: 'progress',
      width: 80,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(0)}%</span>,
    },
    {
      title: '墩顶弯矩',
      dataIndex: 'supportMoment',
      key: 'supportMoment',
      width: 100,
      render: (v: number) => (
        <span style={{
          fontFamily: 'var(--mono)',
          color: v < 0 ? 'var(--c-danger)' : 'var(--c-text)',
          fontWeight: 550,
        }}>
          {v.toFixed(0)}
        </span>
      ),
    },
    {
      title: '最大弯矩',
      dataIndex: 'maxMoment',
      key: 'maxMoment',
      width: 95,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(0)}</span>,
    },
    {
      title: '最小弯矩',
      dataIndex: 'minMoment',
      key: 'minMoment',
      width: 95,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(0)}</span>,
    },
    {
      title: '挠度 (mm)',
      dataIndex: 'maxDeflection',
      key: 'maxDeflection',
      width: 90,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(2)}</span>,
    },
  ]

  return (
    <div>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message={`施工方法：${data.methodName}`}
        description={
          <span style={{ fontSize: 12, lineHeight: 1.8 }}>
            按桥型与跨径自动推定施工方法。本分析给出各施工阶段的结构内力与变形，
            并识别施工控制阶段——施工期的受力往往与成桥状态完全不同，必须单独验算。
          </span>
        }
      />

      {/* 关键指标 */}
      <Row gutter={14} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card size="small" className="stat-accent-danger">
            <Statistic
              title="施工阶段最大弯矩"
              value={summary.maxStageMoment}
              suffix="kN·m"
              precision={0}
              valueStyle={{ color: 'var(--c-danger)', fontFamily: 'var(--mono)', fontSize: 19 }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title="成桥状态弯矩"
              value={summary.finalMoment}
              suffix="kN·m"
              precision={0}
              valueStyle={{ fontFamily: 'var(--mono)', fontSize: 19 }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" className="stat-accent-primary">
            <Statistic
              title="施工/成桥 比值"
              value={summary.finalMoment > 0 ? summary.maxStageMoment / summary.finalMoment : 0}
              suffix="倍"
              precision={2}
              valueStyle={{ color: 'var(--c-primary)', fontFamily: 'var(--mono)', fontSize: 19 }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title="施工阶段数"
              value={summary.stageCount}
              suffix="个"
              valueStyle={{ fontFamily: 'var(--mono)', fontSize: 19 }}
            />
          </Card>
        </Col>
      </Row>

      {/* 控制阶段提示 */}
      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 16 }}
        message={`控制阶段：${summary.controlStage}`}
        description={
          <span style={{ fontSize: 12, lineHeight: 1.85 }}>
            该阶段的结构内力最大，是施工验算的控制工况。
            {summary.redistributionNote && <>　{summary.redistributionNote}</>}
          </span>
        }
      />

      {/* 内力演化曲线 */}
      <Card size="small" title="施工阶段内力与变形演化" style={{ marginBottom: 16 }}>
        <ReactECharts
          option={evolutionOption}
          style={{ height: 360 }}
          notMerge
          key={`evo-${stages.length}`}
        />
      </Card>

      {/* 阶段明细表 */}
      <Card size="small" title="各施工阶段明细" style={{ marginBottom: 16 }}>
        <Table
          dataSource={stages}
          columns={stageColumns}
          pagination={false}
          size="small"
          rowKey="step"
          expandable={{
            expandedRowRender: (r: StageData) => (
              <div style={{ fontSize: 12, color: 'var(--c-text-2)', paddingLeft: 8 }}>
                {r.description}
              </div>
            ),
          }}
        />
      </Card>

      {/* 成桥弯矩分布 */}
      <Card size="small" title="成桥状态弯矩分布" style={{ marginBottom: 16 }}>
        <ReactECharts
          option={momentDistOption}
          style={{ height: 280 }}
          notMerge
          key={`dist-${dist.length}`}
        />
      </Card>

      {/* 结构参数 */}
      <Card size="small" title="计算参数" style={{ marginBottom: 16 }}>
        <Descriptions column={4} size="small">
          <Descriptions.Item label="跨径布置">
            {data.spans.map(s => `${s.toFixed(1)}m`).join(' + ')}
          </Descriptions.Item>
          <Descriptions.Item label="梁高">{data.girderHeight.toFixed(3)} m</Descriptions.Item>
          <Descriptions.Item label="恒载集度">
            {data.deadLoadIntensity.toFixed(1)} kN/m
          </Descriptions.Item>
          <Descriptions.Item label="抗弯刚度 EI">
            {data.EI.toExponential(3)} kN·m²
          </Descriptions.Item>
        </Descriptions>
      </Card>

      {/* 徐变收缩 */}
      {data.creep && (
        <Card
          size="small"
          title="徐变收缩时变效应"
          style={{ marginBottom: 16 }}
          extra={<Tag color="purple">JTG 3362 附录 F</Tag>}
        >
          <Row gutter={14} style={{ marginBottom: 14 }}>
            <Col span={6}>
              <Statistic
                title="徐变系数 φ(∞)"
                value={data.creep.summary.phiInfinity}
                precision={3}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 19 }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="收缩应变 ε_sh,∞"
                value={data.creep.summary.shrinkInfinityMicro}
                suffix="με"
                precision={0}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 19 }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="长期挠度倍数"
                value={data.creep.summary.longTermMultiplier}
                suffix="倍"
                precision={2}
                valueStyle={{ color: 'var(--c-warning)', fontFamily: 'var(--mono)', fontSize: 19 }}
              />
            </Col>
            <Col span={6}>
              <Card size="small" style={{ background: 'var(--c-surface-2)' }}>
                <div style={{ fontSize: 10, color: 'var(--c-text-3)' }}>名义厚度 / 湿度</div>
                <div style={{ fontFamily: 'var(--mono)', fontSize: 14 }}>
                  {data.creep.params.h0.toFixed(0)}mm / {data.creep.params.humidity.toFixed(0)}%
                </div>
              </Card>
            </Col>
          </Row>

          {/* 长期挠度提示 */}
          {data.longTermDeflection && (
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 14 }}
              message={`长期挠度：${data.longTermDeflection.instant.toFixed(2)} mm → ${data.longTermDeflection.longTerm.toFixed(2)} mm`}
              description={
                <span style={{ fontSize: 12, lineHeight: 1.85 }}>
                  {data.longTermDeflection.note}
                </span>
              }
            />
          )}

          <ReactECharts
            option={{
              grid: { left: 66, right: 66, top: 40, bottom: 50 },
              tooltip: {
                trigger: 'axis',
                formatter: (ps: Array<{ dataIndex: number }>) => {
                  const i = ps[0]?.dataIndex ?? 0
                  const ph = data.creep!.phiCurve[i]
                  const sh = data.creep!.shrinkCurve[i]
                  if (!ph) return ''
                  const yrs = ph.t / 365
                  return (
                    `<b>t = ${ph.t.toFixed(0)} 天（${yrs.toFixed(2)} 年）</b><br/>` +
                    `徐变系数 φ = ${ph.phi.toFixed(4)}<br/>` +
                    `收缩应变 = ${sh ? sh.eps.toFixed(1) : '—'} με`
                  )
                },
              },
              legend: { data: ['徐变系数 φ', '收缩应变'], top: 6, textStyle: { fontSize: 11 } },
              xAxis: {
                type: 'category',
                data: data.creep.phiCurve.map(p => {
                  const y = p.t / 365
                  return y < 1 ? `${p.t.toFixed(0)}d` : `${y.toFixed(0)}y`
                }),
                axisLabel: { fontSize: 9, interval: Math.max(0, Math.floor(data.creep.phiCurve.length / 12)) },
                axisLine: { lineStyle: { color: '#c9d1dc' } },
              },
              yAxis: [
                {
                  type: 'value',
                  name: 'φ',
                  nameTextStyle: { fontSize: 11 },
                  axisLabel: { fontSize: 10 },
                  splitLine: { lineStyle: { type: 'dashed', color: '#eef1f5' } },
                },
                {
                  type: 'value',
                  name: '收缩 (με)',
                  nameTextStyle: { fontSize: 11 },
                  axisLabel: { fontSize: 10 },
                  splitLine: { show: false },
                },
              ],
              series: [
                {
                  name: '徐变系数 φ',
                  type: 'line',
                  smooth: true,
                  symbol: 'none',
                  lineStyle: { width: 2.5, color: '#805ad5' },
                  itemStyle: { color: '#805ad5' },
                  data: data.creep.phiCurve.map(p => p.phi),
                },
                {
                  name: '收缩应变',
                  type: 'line',
                  yAxisIndex: 1,
                  smooth: true,
                  symbol: 'none',
                  lineStyle: { width: 2, color: '#3182ce', type: 'dashed' },
                  itemStyle: { color: '#3182ce' },
                  data: data.creep.shrinkCurve.map(p => p.eps),
                },
              ],
            }}
            style={{ height: 260 }}
            notMerge
            key={`creep-${data.creep.phiCurve.length}`}
          />

          <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 10, lineHeight: 1.85 }}>
            {data.creep.note}
          </div>
        </Card>
      )}

      {/* 预应力 */}
      {data.prestress && (
        <Card
          size="small"
          title="预应力张拉与损失"
          style={{ marginBottom: 16 }}
          extra={<Tag color="orange">JTG 3362 §6.2</Tag>}
        >
          <Row gutter={14} style={{ marginBottom: 14 }}>
            <Col span={6}>
              <Statistic
                title="钢束配置"
                value={data.prestress.designBasis.tendonCount}
                suffix={`束 × ${data.prestress.designBasis.strandPerTendon}`}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="总张拉力"
                value={data.prestress.summary.totalConForce}
                suffix="kN"
                precision={0}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="总有效力"
                value={data.prestress.summary.totalEffectiveForce}
                suffix="kN"
                precision={0}
                valueStyle={{ color: 'var(--c-success)', fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="平均损失率"
                value={data.prestress.summary.averageLossRatio}
                suffix="%"
                precision={1}
                valueStyle={{ color: 'var(--c-warning)', fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
          </Row>

          {/* 损失瀑布图 */}
          <ReactECharts
            option={{
              grid: { left: 130, right: 60, top: 30, bottom: 40 },
              tooltip: {
                trigger: 'axis',
                axisPointer: { type: 'shadow' },
                formatter: (ps: Array<{ name: string; value: number; dataIndex: number }>) => {
                  const items = Object.values(data.prestress!.lossSummary)
                  const it = items[ps[0]?.dataIndex ?? 0]
                  if (!it) return ''
                  const con = data.prestress!.tendons[0]?.conStress ?? 1
                  return (
                    `<b>${it.name}</b><br/>` +
                    `平均 ${it.average.toFixed(1)} MPa（${(it.average / con * 100).toFixed(2)}%）<br/>` +
                    `最大 ${it.max.toFixed(1)} MPa`
                  )
                },
              },
              xAxis: {
                type: 'value',
                name: '损失 (MPa)',
                nameTextStyle: { fontSize: 11 },
                axisLabel: { fontSize: 10 },
                splitLine: { lineStyle: { type: 'dashed', color: '#eef1f5' } },
              },
              yAxis: {
                type: 'category',
                data: Object.values(data.prestress.lossSummary).map(v => v.name),
                axisLabel: { fontSize: 11 },
                axisLine: { lineStyle: { color: '#c9d1dc' } },
              },
              series: [
                {
                  type: 'bar',
                  data: Object.values(data.prestress.lossSummary).map(v => ({
                    value: v.average,
                    itemStyle: {
                      color: v.name.includes('收缩') ? '#805ad5'
                        : v.name.includes('摩擦') ? '#c05621'
                        : v.name.includes('松弛') ? '#3182ce'
                        : v.name.includes('锚具') ? '#b7791f'
                        : '#38a169',
                      borderRadius: [0, 3, 3, 0],
                    },
                  })),
                  barWidth: '58%',
                  label: {
                    show: true,
                    position: 'right',
                    formatter: '{c} MPa',
                    fontSize: 10,
                    color: '#5b6b7c',
                  },
                },
              ],
            }}
            style={{ height: 220 }}
            notMerge
            key={`loss-${Object.keys(data.prestress.lossSummary).length}`}
          />

          {/* 等效荷载 */}
          <div style={{
            marginTop: 12, padding: '10px 14px',
            background: 'var(--c-surface-2)', borderRadius: 4, fontSize: 12, lineHeight: 1.9,
          }}>
            <div style={{ marginBottom: 4 }}>
              <b>等效荷载</b>（可直接作为外荷载施加到分阶段模型）
            </div>
            <div style={{ fontFamily: 'var(--mono)', color: 'var(--c-text-2)' }}>
              有效预加力 P = {data.prestress.equivalentLoad.axialForce.toFixed(0)} kN
              　·　偏心距 e = {data.prestress.equivalentLoad.eccentricity.toFixed(3)} m
              <br />
              等效竖向荷载 q = {data.prestress.equivalentLoad.equivalentLoad.toFixed(2)} kN/m
              （{data.prestress.equivalentLoad.equivalentLoadDirection}）
              　·　端弯矩 M = {data.prestress.equivalentLoad.endMoment.toFixed(0)} kN·m
            </div>
          </div>

          <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 10, lineHeight: 1.85 }}>
            {data.prestress.note}
          </div>
        </Card>
      )}

      {/* 分析说明 */}
      <Card size="small" title="分析说明" style={{ marginBottom: 16 }}>
        {data.notes.map((n, i) => (
          <div key={i} style={{ fontSize: 12, lineHeight: 1.9, color: 'var(--c-text-2)' }}>
            · {n}
          </div>
        ))}
        <Divider style={{ margin: '12px 0' }} />
        <div style={{ fontSize: 11, color: 'var(--c-text-3)', lineHeight: 1.85 }}>
          <b style={{ color: 'var(--c-warning)' }}>本分析的限定：</b>
          {data.limitations.map((l, i) => (
            <div key={i}>· {l}</div>
          ))}
        </div>
      </Card>
    </div>
  )
}

export default ConstructionStagePanel
