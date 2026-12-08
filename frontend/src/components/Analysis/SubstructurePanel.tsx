import React, { useState, useEffect } from 'react'
import {
  Card, Row, Col, Statistic, Table, Tag, Alert, Progress, Divider,
  Typography, Spin, Empty, Tabs, Collapse,
} from 'antd'
import {
  BuildOutlined, RiseOutlined, CheckCircleOutlined, WarningOutlined,
  InfoCircleOutlined,
} from '@ant-design/icons'
import { substructureApi } from '@/services/api'
import type { BridgeDesignParams } from '@/types/bridge'

const { Text } = Typography
const { Panel } = Collapse

// ══════════════════════════════════════════════════════════════
// 类型
// ══════════════════════════════════════════════════════════════

interface CheckItem {
  name: string
  demand: number
  capacity: number
  unit: string
  ratio: number
  passed: boolean
  formula: string
  note: string
}

interface SubstructureData {
  summary: {
    pierCount: number
    maxRatio: number
    passed: boolean
    hasLateralCheck: boolean
    hasDuctilityCheck: boolean
    recommendedFoundation: {
      type: string
      typeName: string
      reason: string
      bearingLayer?: string
      bearingDepth?: number
      applied?: boolean
    }
    cost: { totalWan: number }
  }
  loads: {
    deadReaction: number
    liveReaction: number
    longitudinalForce: number
    transverseForce: number
    seismicLongitudinal: number
    seismicTransverse: number
  }
  loadSources: string[]
  pier: {
    summary: {
      sectionArea: number
      pierHeight: number
      selfWeight: number
      totalVertical: number
      maxRatio: number
      passed: boolean
    }
    secondOrder: {
      criticalLoad: number
      axialLoad: number
      loadRatio: number
      amplificationFactor: number
      firstOrderDisplacement: number
      slenderness: number
    }
    checks: CheckItem[]
    geometry: Record<string, unknown>
  }
  foundation: {
    summary: Record<string, unknown>
    checks: CheckItem[]
    sideDetail?: Array<{
      layer: string
      depth: number
      thickness: number
      qsik: number
      resistance: number
    }>
    pileCap?: { summary: Record<string, unknown>; checks: CheckItem[] }
  }
  pileLateral?: {
    summary: {
      topDisplacement: number
      maxMoment: number
      maxMomentDepth: number
      characteristicLength: number
      maxRatio: number
      passed: boolean
    }
    checks: CheckItem[]
    method: string
    note: string
    limitations?: string[]
  }
  ductility?: {
    summary: {
      seismicIntensity: string
      performanceLevel: string
      axialRatio: number
      plasticMoment: number
      maxRatio: number
      passed: boolean
    }
    checks: CheckItem[]
    limitations?: string[]
  }
  cost: {
    items: Array<{ item: string; volume: number; unit: string; unitPrice: number; cost: number }>
    totalYuan: number
    totalWan: number
  }
  soilProfile: {
    layers: Array<{
      name: string
      type: string
      thickness: number
      depth: number
      fa0: number | null
      qsik: number
      qpk: number
    }>
    totalDepth: number
    waterLevel: number
  }
  limitations: string[]
}

interface Props {
  params: BridgeDesignParams
}

// ══════════════════════════════════════════════════════════════
// 单项验算表格
// ══════════════════════════════════════════════════════════════

const CheckTable: React.FC<{ checks: CheckItem[] }> = ({ checks }) => {
  const columns = [
    {
      title: '验算项', dataIndex: 'name', key: 'name', width: 180,
      render: (v: string) => <span style={{ fontSize: 11.5 }}>{v}</span>,
    },
    {
      title: '需求', dataIndex: 'demand', key: 'demand', width: 100,
      render: (v: number, r: CheckItem) => (
        <span style={{ fontFamily: 'var(--mono)', fontSize: 11 }}>
          {v.toLocaleString()} {r.unit && r.unit !== '%' ? r.unit : ''}
        </span>
      ),
    },
    {
      title: '能力/限值', dataIndex: 'capacity', key: 'capacity', width: 100,
      render: (v: number) => (
        <span style={{ fontFamily: 'var(--mono)', fontSize: 11 }}>
          {v.toLocaleString()}
        </span>
      ),
    },
    {
      title: '利用率', dataIndex: 'ratio', key: 'ratio', width: 160,
      render: (v: number) => {
        const pct = Math.min(100, v * 100)
        const color = v > 1 ? '#e53e3e' : v > 0.85 ? '#dd6b20' : '#38a169'
        return (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Progress
              percent={pct}
              size="small"
              showInfo={false}
              strokeColor={color}
              style={{ width: 70, margin: 0 }}
            />
            <span style={{
              fontFamily: 'var(--mono)', fontSize: 10.5,
              color, fontWeight: 550, minWidth: 42,
            }}>
              {(v * 100).toFixed(1)}%
            </span>
          </div>
        )
      },
    },
    {
      title: '结论', key: 'result', width: 60,
      render: (_: unknown, r: CheckItem) => (
        r.passed
          ? <CheckCircleOutlined style={{ color: '#38a169' }} />
          : <WarningOutlined style={{ color: '#e53e3e' }} />
      ),
    },
  ]

  return (
    <>
      <Table
        dataSource={checks}
        columns={columns}
        rowKey="name"
        pagination={false}
        size="small"
      />
      <Collapse ghost style={{ marginTop: 8 }}>
        <Panel
          header={<span style={{ fontSize: 11, color: 'var(--c-text-3)' }}>
            查看计算过程
          </span>}
          key="calc"
        >
          {checks.map(c => (
            <div key={c.name} style={{ marginBottom: 10, fontSize: 11.5 }}>
              <Text strong style={{ fontSize: 11.5 }}>{c.name}</Text>
              <div style={{
                fontFamily: 'var(--mono)', fontSize: 10.5,
                color: 'var(--c-text-2)', marginTop: 2,
                background: 'var(--c-surface-3)', padding: '4px 8px',
                borderRadius: 3,
              }}>
                {c.formula}
              </div>
              {c.note && (
                <div style={{ fontSize: 10.5, color: 'var(--c-text-3)', marginTop: 2 }}>
                  {c.note}
                </div>
              )}
            </div>
          ))}
        </Panel>
      </Collapse>
    </>
  )
}

// ══════════════════════════════════════════════════════════════
// 主面板
// ══════════════════════════════════════════════════════════════

const SubstructurePanel: React.FC<Props> = ({ params }) => {
  const [loading, setLoading] = useState(true)
  const [data, setData] = useState<SubstructureData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const r = await substructureApi.design(params) as SubstructureData
        if (!cancelled) setData(r)
      } catch (e: unknown) {
        const err = e as { response?: { data?: { detail?: string } }; message?: string }
        if (!cancelled) {
          setError(err?.response?.data?.detail || err?.message || '计算失败')
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params])

  if (loading) {
    return (
      <div style={{ padding: '80px 0', textAlign: 'center' }}>
        <Spin tip="正在计算下部结构…" size="large">
          <div style={{ height: 60 }} />
        </Spin>
      </div>
    )
  }

  if (error || !data) {
    return <Empty description={error || '无数据'} />
  }

  const { summary, loads, pier, foundation, cost, soilProfile, limitations } = data
  const rec = summary.recommendedFoundation
  const fsum = foundation.summary as Record<string, number | string | boolean>

  return (
    <div>
      {/* 总览 */}
      <Row gutter={12} style={{ marginBottom: 16 }}>
        <Col span={5}>
          <Card size="small" className="stat-accent-primary">
            <Statistic
              title={<span style={{ fontSize: 11.5 }}>桥墩数</span>}
              value={summary.pierCount}
              prefix={<BuildOutlined />}
              suffix="座"
              valueStyle={{ fontSize: 24, fontWeight: 600 }}
            />
          </Card>
        </Col>
        <Col span={5}>
          <Card size="small">
            <Statistic
              title={<span style={{ fontSize: 11.5 }}>下部结构造价</span>}
              value={summary.cost.totalWan}
              suffix="万元"
              prefix={<RiseOutlined />}
              valueStyle={{ fontSize: 24, fontWeight: 600, color: 'var(--c-primary)' }}
            />
          </Card>
        </Col>
        <Col span={5}>
          <Card size="small">
            <Statistic
              title={<span style={{ fontSize: 11.5 }}>最大利用率</span>}
              value={(summary.maxRatio * 100).toFixed(1)}
              suffix="%"
              valueStyle={{
                fontSize: 24, fontWeight: 600,
                color: summary.maxRatio > 1 ? '#e53e3e'
                  : summary.maxRatio > 0.85 ? '#dd6b20' : '#38a169',
              }}
            />
          </Card>
        </Col>
        <Col span={5}>
          <Card size="small">
            <Statistic
              title={<span style={{ fontSize: 11.5 }}>基础形式</span>}
              value={rec.typeName}
              valueStyle={{ fontSize: 17, fontWeight: 600 }}
            />
          </Card>
        </Col>
        <Col span={4}>
          <Card size="small">
            <Statistic
              title={<span style={{ fontSize: 11.5 }}>验算结论</span>}
              value={summary.passed ? '通过' : '不通过'}
              valueStyle={{
                fontSize: 22, fontWeight: 600,
                color: summary.passed ? '#38a169' : '#e53e3e',
              }}
            />
          </Card>
        </Col>
      </Row>

      {/* 基础形式推荐 */}
      <Alert
        type={rec.applied ? 'success' : 'info'}
        showIcon
        icon={<InfoCircleOutlined />}
        message={
          <span style={{ fontSize: 12 }}>
            推荐基础形式：<b>{rec.typeName}</b>
            {rec.bearingLayer && (
              <Tag color="blue" style={{ marginLeft: 8, fontSize: 10 }}>
                持力层 {rec.bearingLayer}（埋深 {rec.bearingDepth}m）
              </Tag>
            )}
            {rec.applied === false && (
              <Tag color="orange" style={{ marginLeft: 8, fontSize: 9.5 }}>
                已按用户指定参数计算
              </Tag>
            )}
          </span>
        }
        description={
          <div style={{ fontSize: 11.5, color: 'var(--c-text-2)', lineHeight: 1.85 }}>
            {rec.reason}
          </div>
        }
        style={{ marginBottom: 16 }}
      />

      <Tabs
        size="small"
        items={[
          {
            key: 'pier',
            label: <span><BuildOutlined /> 桥墩验算</span>,
            children: (
              <>
                <Row gutter={12} style={{ marginBottom: 14 }}>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>墩高 / 截面积</span>}
                        value={pier.summary.pierHeight}
                        suffix={`m / ${pier.summary.sectionArea.toFixed(2)} m²`}
                        valueStyle={{ fontSize: 18 }}
                      />
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>长细比 λ</span>}
                        value={pier.secondOrder.slenderness.toFixed(1)}
                        valueStyle={{
                          fontSize: 18,
                          color: pier.secondOrder.slenderness > 60 ? '#dd6b20' : undefined,
                        }}
                      />
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>二阶放大 η</span>}
                        value={pier.secondOrder.amplificationFactor.toFixed(3)}
                        valueStyle={{
                          fontSize: 18,
                          color: pier.secondOrder.amplificationFactor > 1.3 ? '#dd6b20' : undefined,
                        }}
                      />
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>墩顶位移</span>}
                        value={pier.secondOrder.firstOrderDisplacement.toFixed(2)}
                        suffix="mm"
                        valueStyle={{ fontSize: 18 }}
                      />
                    </Card>
                  </Col>
                </Row>
                <CheckTable checks={pier.checks} />
              </>
            ),
          },
          {
            key: 'foundation',
            label: <span><RiseOutlined /> 基础验算</span>,
            children: (
              <>
                <Row gutter={12} style={{ marginBottom: 14 }}>
                  {Object.entries(fsum)
                    .filter(([k]) => !['type', 'typeName', 'passed', 'maxRatio'].includes(k))
                    .slice(0, 8)
                    .map(([k, v]) => (
                      <Col span={6} key={k} style={{ marginBottom: 8 }}>
                        <Card size="small">
                          <div style={{ fontSize: 10.5, color: 'var(--c-text-3)' }}>
                            {LABEL_MAP[k] || k}
                          </div>
                          <div style={{
                            fontSize: 17, fontWeight: 600,
                            fontFamily: 'var(--mono)', marginTop: 2,
                          }}>
                            {typeof v === 'number' ? v.toLocaleString() : String(v)}
                          </div>
                        </Card>
                      </Col>
                    ))}
                </Row>

                <CheckTable checks={foundation.checks} />

                {foundation.sideDetail && foundation.sideDetail.length > 0 && (
                  <Card
                    size="small"
                    title="桩侧摩阻力分层明细"
                    style={{ marginTop: 14 }}
                  >
                    <Table
                      dataSource={foundation.sideDetail}
                      rowKey="layer"
                      size="small"
                      pagination={false}
                      columns={[
                        { title: '土层', dataIndex: 'layer', key: 'layer' },
                        {
                          title: '层顶深度(m)', dataIndex: 'depth', key: 'depth',
                          render: (v: number) => v.toFixed(2),
                        },
                        {
                          title: '计入厚度(m)', dataIndex: 'thickness', key: 'thickness',
                          render: (v: number) => v.toFixed(2),
                        },
                        {
                          title: 'qsik(kPa)', dataIndex: 'qsik', key: 'qsik',
                        },
                        {
                          title: '侧阻力(kN)', dataIndex: 'resistance', key: 'resistance',
                          render: (v: number) => (
                            <span style={{ fontFamily: 'var(--mono)' }}>
                              {v.toLocaleString()}
                            </span>
                          ),
                        },
                      ]}
                    />
                  </Card>
                )}

                {foundation.pileCap && (
                  <Card size="small" title="承台验算" style={{ marginTop: 14 }}>
                    <CheckTable checks={foundation.pileCap.checks} />
                  </Card>
                )}
              </>
            ),
          },
          {
            key: 'lateral',
            label: <span>水平承载</span>,
            children: data.pileLateral ? (
              <>
                <Row gutter={12} style={{ marginBottom: 14 }}>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>桩顶水平位移</span>}
                        value={data.pileLateral.summary.topDisplacement}
                        suffix="mm"
                        valueStyle={{ fontSize: 18 }}
                      />
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>桩身最大弯矩</span>}
                        value={data.pileLateral.summary.maxMoment}
                        suffix="kN·m"
                        valueStyle={{ fontSize: 18 }}
                      />
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>最大弯矩深度</span>}
                        value={data.pileLateral.summary.maxMomentDepth}
                        suffix="m"
                        valueStyle={{ fontSize: 18 }}
                      />
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>特征长度 1/α</span>}
                        value={data.pileLateral.summary.characteristicLength}
                        suffix="m"
                        valueStyle={{ fontSize: 18 }}
                      />
                    </Card>
                  </Col>
                </Row>
                <Alert
                  type="info"
                  showIcon
                  message={data.pileLateral.method}
                  description={
                    <div style={{ fontSize: 11.5, lineHeight: 1.8 }}>
                      {data.pileLateral.note}
                    </div>
                  }
                  style={{ marginBottom: 14 }}
                />
                <CheckTable checks={data.pileLateral.checks} />
                <div style={{
                  marginTop: 12, fontSize: 11, color: 'var(--c-text-3)',
                  lineHeight: 1.9,
                }}>
                  {data.pileLateral.limitations?.map((l, i) => (
                    <div key={i}>· {l}</div>
                  ))}
                </div>
              </>
            ) : (
              <Empty description="当前基础形式（扩大基础）无需水平承载分析" />
            ),
          },
          {
            key: 'ductility',
            label: <span>抗震延性</span>,
            children: data.ductility ? (
              <>
                <Row gutter={12} style={{ marginBottom: 14 }}>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>设防烈度</span>}
                        value={data.ductility.summary.seismicIntensity}
                        suffix="度"
                        valueStyle={{ fontSize: 18 }}
                      />
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>轴压比</span>}
                        value={data.ductility.summary.axialRatio}
                        valueStyle={{
                          fontSize: 18,
                          color: data.ductility.summary.axialRatio > 0.3
                            ? '#dd6b20' : undefined,
                        }}
                      />
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>塑性铰弯矩</span>}
                        value={data.ductility.summary.plasticMoment}
                        suffix="kN·m"
                        valueStyle={{ fontSize: 18 }}
                      />
                    </Card>
                  </Col>
                  <Col span={6}>
                    <Card size="small">
                      <Statistic
                        title={<span style={{ fontSize: 11 }}>性能水平</span>}
                        value={data.ductility.summary.performanceLevel}
                        valueStyle={{ fontSize: 18 }}
                      />
                    </Card>
                  </Col>
                </Row>
                <CheckTable checks={data.ductility.checks} />
                <div style={{
                  marginTop: 12, fontSize: 11, color: 'var(--c-text-3)',
                  lineHeight: 1.9,
                }}>
                  {data.ductility.limitations?.map((l, i) => (
                    <div key={i}>· {l}</div>
                  ))}
                </div>
              </>
            ) : (
              <Empty description="6 度及以下设防不要求延性验算" />
            ),
          },
          {
            key: 'soil',
            label: <span>地质剖面</span>,
            children: (
              <Card size="small">
                <Table
                  dataSource={soilProfile.layers}
                  rowKey="name"
                  size="small"
                  pagination={false}
                  columns={[
                    { title: '土层', dataIndex: 'name', key: 'name', width: 140 },
                    {
                      title: '深度(m)', dataIndex: 'depth', key: 'depth', width: 90,
                      render: (v: number) => v.toFixed(1),
                    },
                    {
                      title: '厚度(m)', dataIndex: 'thickness', key: 'thickness', width: 90,
                      render: (v: number) => v.toFixed(1),
                    },
                    {
                      title: '[fa0](kPa)', dataIndex: 'fa0', key: 'fa0', width: 100,
                      render: (v: number | null) => v ?? '—',
                    },
                    {
                      title: 'qsik(kPa)', dataIndex: 'qsik', key: 'qsik', width: 100,
                    },
                    {
                      title: 'qpk(kPa)', dataIndex: 'qpk', key: 'qpk', width: 100,
                      render: (v: number) => v > 0 ? v : '—',
                    },
                  ]}
                />
                <div style={{
                  marginTop: 10, fontSize: 11, color: 'var(--c-text-3)',
                }}>
                  总厚度 {soilProfile.totalDepth.toFixed(1)} m，地下水位{' '}
                  {soilProfile.waterLevel.toFixed(1)} m。
                  地质参数应取自实际勘察报告，默认剖面仅供估算。
                </div>
              </Card>
            ),
          },
          {
            key: 'loads',
            label: <span>荷载来源</span>,
            children: (
              <Card size="small">
                <Row gutter={12} style={{ marginBottom: 14 }}>
                  <Col span={6}>
                    <Statistic
                      title={<span style={{ fontSize: 11 }}>恒载支反力</span>}
                      value={loads.deadReaction}
                      suffix="kN"
                      valueStyle={{ fontSize: 17 }}
                    />
                  </Col>
                  <Col span={6}>
                    <Statistic
                      title={<span style={{ fontSize: 11 }}>活载支反力</span>}
                      value={loads.liveReaction}
                      suffix="kN"
                      valueStyle={{ fontSize: 17 }}
                    />
                  </Col>
                  <Col span={6}>
                    <Statistic
                      title={<span style={{ fontSize: 11 }}>顺桥向水平力</span>}
                      value={loads.longitudinalForce}
                      suffix="kN"
                      valueStyle={{ fontSize: 17 }}
                    />
                  </Col>
                  <Col span={6}>
                    <Statistic
                      title={<span style={{ fontSize: 11 }}>地震力（顺桥向）</span>}
                      value={loads.seismicLongitudinal}
                      suffix="kN"
                      valueStyle={{ fontSize: 17, color: '#dd6b20' }}
                    />
                  </Col>
                </Row>
                <Divider style={{ margin: '8px 0' }} />
                <div style={{ fontSize: 11.5, color: 'var(--c-text-2)' }}>
                  <b>数据来源：</b>
                  <ul style={{ margin: '4px 0 0 18px', padding: 0 }}>
                    {data.loadSources.map((s, i) => <li key={i}>{s}</li>)}
                  </ul>
                </div>
              </Card>
            ),
          },
          {
            key: 'cost',
            label: <span>造价构成</span>,
            children: (
              <Card size="small">
                <Table
                  dataSource={cost.items}
                  rowKey="item"
                  size="small"
                  pagination={false}
                  columns={[
                    { title: '项目', dataIndex: 'item', key: 'item' },
                    {
                      title: '工程量', dataIndex: 'volume', key: 'volume', width: 110,
                      render: (v: number, r) => (
                        <span style={{ fontFamily: 'var(--mono)' }}>
                          {v.toLocaleString()} {r.unit}
                        </span>
                      ),
                    },
                    {
                      title: '单价', dataIndex: 'unitPrice', key: 'unitPrice', width: 120,
                      render: (v: number) => (
                        <span style={{ fontFamily: 'var(--mono)' }}>
                          {v.toLocaleString()} 元
                        </span>
                      ),
                    },
                    {
                      title: '金额', dataIndex: 'cost', key: 'cost', width: 140,
                      render: (v: number) => (
                        <span style={{ fontFamily: 'var(--mono)', fontWeight: 550 }}>
                          {(v / 10000).toFixed(1)} 万元
                        </span>
                      ),
                    },
                    {
                      title: '占比', key: 'pct', width: 150,
                      render: (_: unknown, r) => {
                        const pct = r.cost / cost.totalYuan * 100
                        return (
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <Progress
                              percent={pct} size="small" showInfo={false}
                              style={{ width: 70, margin: 0 }}
                            />
                            <span style={{ fontFamily: 'var(--mono)', fontSize: 10.5 }}>
                              {pct.toFixed(1)}%
                            </span>
                          </div>
                        )
                      },
                    },
                  ]}
                  summary={() => (
                    <Table.Summary.Row style={{ background: '#f0f7ff' }}>
                      <Table.Summary.Cell index={0} colSpan={3}>
                        <b>合计</b>
                      </Table.Summary.Cell>
                      <Table.Summary.Cell index={3}>
                        <b style={{ fontFamily: 'var(--mono)' }}>
                          {cost.totalWan.toFixed(1)} 万元
                        </b>
                      </Table.Summary.Cell>
                      <Table.Summary.Cell index={4} />
                    </Table.Summary.Row>
                  )}
                />
              </Card>
            ),
          },
        ]}
      />

      {/* 局限性 */}
      <Card
        size="small"
        title={<span><WarningOutlined /> 适用范围说明</span>}
        style={{ marginTop: 16 }}
      >
        <ul style={{
          margin: 0, paddingLeft: 18,
          fontSize: 11.5, color: 'var(--c-text-2)', lineHeight: 2,
        }}>
          {limitations.map((l, i) => <li key={i}>{l}</li>)}
        </ul>
      </Card>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════
// 字段中文名
// ══════════════════════════════════════════════════════════════

const LABEL_MAP: Record<string, string> = {
  area: '基础面积 (m²)',
  length: '长度 (m)',
  width: '宽度 (m)',
  thickness: '厚度 (m)',
  embedmentDepth: '埋深 (m)',
  selfWeight: '自重 (kN)',
  basePressureMax: '最大基底压力 (kPa)',
  basePressureMin: '最小基底压力 (kPa)',
  bearingCapacity: '地基承载力 (kPa)',
  settlement: '沉降 (mm)',
  pileDiameter: '桩径 (m)',
  pileLength: '桩长 (m)',
  pileCount: '桩数',
  pileSpacing: '桩间距 (m)',
  singleCapacity: '单桩承载力 (kN)',
  singleSideResistance: '单桩侧阻 (kN)',
  singleTipResistance: '单桩端阻 (kN)',
  groupEfficiency: '群桩效率 η',
  groupCapacity: '群桩承载力 (kN)',
  maxPileReaction: '最大桩反力 (kN)',
  minPileReaction: '最小桩反力 (kN)',
  outerDiameter: '沉井外径 (m)',
  wallThickness: '壁厚 (m)',
  embeddedDepth: '入土深度 (m)',
  capacity: '承载力 (kN)',
}

export default SubstructurePanel
