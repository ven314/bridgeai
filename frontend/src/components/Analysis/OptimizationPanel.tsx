import React, { useState, useEffect } from 'react'
import {
  Card, Row, Col, Statistic, Descriptions, Button, Alert, List, Divider,
  Typography, Tabs, Table,
} from 'antd'
import {
  ReloadOutlined, CheckCircleOutlined, BulbOutlined, ThunderboltOutlined,
} from '@ant-design/icons'
import { optimizeApi } from '@/services/api'
import ParetoChart from '@/components/Analysis/ParetoChart'
import type { BridgeDesignParams, OptimizationData } from '@/types/bridge'
import type { ParetoData, ReliabilityOptimizationResult } from '@/types/reliability'

const { Text } = Typography

interface Props {
  params: BridgeDesignParams
}

// ══════════════════════════════════════════════════════════════
// 遗传算法优化（原有，确定性约束）
// ══════════════════════════════════════════════════════════════

const GaPanel: React.FC<{ params: BridgeDesignParams }> = ({ params }) => {
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<OptimizationData | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await optimizeApi.runOptimization(params)
      setResult(data)
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      setError(err?.response?.data?.detail || err?.message || '优化失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    run()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params])

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 12, color: 'var(--c-text-2)' }}>
          多目标优化：
          <b style={{ color: 'var(--c-text)' }}>
            {params.designRequirements?.optimizationGoals?.join('、') || '造价、安全储备'}
          </b>
          <span style={{ color: 'var(--c-text-3)', marginLeft: 8 }}>
            （约束为确定性安全系数）
          </span>
        </span>
        <Button type="primary" icon={<ReloadOutlined />} loading={loading} onClick={run}>
          重新优化
        </Button>
      </div>

      {loading && (
        <div className="analysis-loader" style={{ padding: '60px 0' }}>
          <div className="analysis-loader-bar" />
          <div className="analysis-loader-text">遗传算法优化中（50代迭代）…</div>
          <div className="analysis-loader-sub">GENETIC ALGORITHM · POP 30</div>
        </div>
      )}

      {error && <Alert type="error" message="优化失败" description={error} showIcon />}

      {result && !loading && (
        <>
          <Row gutter={16} style={{ marginBottom: 20 }}>
            <Col span={6}>
              <Card size="small" style={{ textAlign: 'center' }} className="stat-accent-primary">
                <Statistic
                  title="综合造价"
                  value={result.objectives.costWan}
                  suffix="万元"
                  precision={1}
                  valueStyle={{ color: 'var(--c-primary)', fontSize: 20, fontFamily: 'var(--mono)' }}
                />
              </Card>
            </Col>
            <Col span={6}>
              <Card
                size="small"
                style={{ textAlign: 'center' }}
                className={result.objectives.safetyReserve >= 1.2 ? 'stat-accent-success' : 'stat-accent-danger'}
              >
                <Statistic
                  title="安全储备"
                  value={result.objectives.safetyReserve}
                  precision={2}
                  valueStyle={{
                    color: result.objectives.safetyReserve >= 1.2 ? 'var(--c-success)' : 'var(--c-danger)',
                    fontSize: 20,
                    fontFamily: 'var(--mono)',
                  }}
                />
              </Card>
            </Col>
            <Col span={6}>
              <Card size="small" style={{ textAlign: 'center' }}>
                <Statistic
                  title="结构自重"
                  value={result.objectives.weight}
                  suffix="kN"
                  precision={0}
                  valueStyle={{ fontSize: 24 }}
                />
              </Card>
            </Col>
            <Col span={6}>
              <Card size="small" style={{ textAlign: 'center' }}>
                <Statistic
                  title="混凝土用量"
                  value={result.objectives.concreteVol}
                  suffix="m³"
                  precision={1}
                  valueStyle={{ fontSize: 24 }}
                />
              </Card>
            </Col>
          </Row>

          <Alert
            type={result.constraintsOk ? 'success' : 'warning'}
            message={
              result.constraintsOk
                ? '所有约束条件满足（几何构造、配筋率、梁高跨径比）'
                : '部分约束未满足，请检查设计变量'
            }
            showIcon
            style={{ marginBottom: 16 }}
          />

          <Card title="优化后设计变量" size="small" style={{ marginBottom: 16 }}>
            <Descriptions column={3} size="small">
              <Descriptions.Item label="梁高">
                <b style={{ color: 'var(--c-primary)', fontFamily: 'var(--mono)' }}>
                  {result.variables.girderHeight.toFixed(3)} m
                </b>
              </Descriptions.Item>
              <Descriptions.Item label="顶板厚度">
                {result.variables.topFlangThickness.toFixed(3)} m
              </Descriptions.Item>
              <Descriptions.Item label="底板厚度">
                {result.variables.bottomFlangThickness.toFixed(3)} m
              </Descriptions.Item>
              <Descriptions.Item label="腹板厚度">
                {result.variables.webThickness.toFixed(3)} m
              </Descriptions.Item>
              <Descriptions.Item label="配筋率">
                <b style={{ color: 'var(--c-primary)', fontFamily: 'var(--mono)' }}>
                  {(result.variables.rebarRatio * 100).toFixed(2)}%
                </b>
              </Descriptions.Item>
              <Descriptions.Item label="预应力面积">
                {result.variables.prestressArea.toFixed(0)} mm²
              </Descriptions.Item>
            </Descriptions>
            <Divider style={{ margin: '12px 0' }} />
            <Text type="secondary">
              遗传算法迭代 {result.iterations} 代 · 种群规模 30
            </Text>
          </Card>

          <Card title={<><BulbOutlined /> 优化改进说明</>} size="small">
            <List
              dataSource={result.improvements}
              renderItem={(item) => (
                <List.Item>
                  <CheckCircleOutlined style={{ color: 'var(--c-success)', marginRight: 8, fontSize: 12 }} />
                  {item}
                </List.Item>
              )}
            />
          </Card>
        </>
      )}
    </div>
  )
}

// ══════════════════════════════════════════════════════════════
// 可靠度约束优化（概率方法）
// ══════════════════════════════════════════════════════════════

const ReliabilityOptPanel: React.FC<{ params: BridgeDesignParams }> = ({ params }) => {
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<ReliabilityOptimizationResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await optimizeApi.runReliabilityOptimization(params)
      setResult(data)
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      setError(err?.response?.data?.detail || err?.message || '优化失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    run()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params])

  const candidateColumns = [
    {
      title: '梁高 (m)', dataIndex: 'girderHeight', key: 'girderHeight',
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(3)}</span>,
    },
    {
      title: '配筋率', dataIndex: 'rebarRatio', key: 'rebarRatio',
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{(v * 100).toFixed(2)}%</span>,
    },
    {
      title: 'β', dataIndex: 'minBeta', key: 'minBeta',
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(2)}</span>,
    },
    {
      title: '造价 (万元)', dataIndex: 'cost', key: 'cost',
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(1)}</span>,
    },
  ]

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 12, color: 'var(--c-text-2)' }}>
          约束：
          <b style={{ color: 'var(--c-text)' }}>
            可靠指标 β ≥ {result?.betaTarget ?? 4.2}
          </b>
          <span style={{ color: 'var(--c-text-3)', marginLeft: 8 }}>
            （概率方法，对应明确失效概率）
          </span>
        </span>
        <Button type="primary" icon={<ReloadOutlined />} loading={loading} onClick={run}>
          重新优化
        </Button>
      </div>

      {loading && (
        <div className="analysis-loader" style={{ padding: '60px 0' }}>
          <div className="analysis-loader-bar" />
          <div className="analysis-loader-text">可靠度约束优化中…</div>
          <div className="analysis-loader-sub">RELIABILITY-BASED DESIGN OPTIMIZATION</div>
        </div>
      )}

      {error && <Alert type="error" message="优化失败" description={error} showIcon />}

      {result && !loading && !result.feasible && (
        <Alert
          type="warning"
          showIcon
          message="未找到可行解"
          description={result.message || '在给定截面与配筋范围内无法满足目标可靠度'}
        />
      )}

      {result && !loading && result.feasible && result.optimal && (
        <>
          <Alert
            type="success"
            showIcon
            style={{ marginBottom: 16 }}
            message={`已找到满足 β ≥ ${result.betaTarget} 的最低造价设计`}
            description={<span style={{ fontSize: 12 }}>{result.improvement}</span>}
          />

          <Row gutter={14} style={{ marginBottom: 18 }}>
            <Col span={6}>
              <Card size="small" className="stat-accent-primary">
                <Statistic
                  title="最优梁高"
                  value={result.optimal.girderHeight}
                  suffix="m"
                  precision={3}
                  valueStyle={{ color: 'var(--c-primary)', fontFamily: 'var(--mono)', fontSize: 20 }}
                />
              </Card>
            </Col>
            <Col span={6}>
              <Card size="small">
                <Statistic
                  title="配筋率"
                  value={result.optimal.rebarRatio * 100}
                  suffix="%"
                  precision={2}
                  valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
                />
              </Card>
            </Col>
            <Col span={6}>
              <Card size="small" className="stat-accent-success">
                <Statistic
                  title="可靠指标 β"
                  value={result.optimal.minBeta}
                  precision={2}
                  valueStyle={{ color: 'var(--c-success)', fontFamily: 'var(--mono)', fontSize: 20 }}
                />
                <div style={{ fontSize: 10, color: 'var(--c-text-3)', marginTop: 2 }}>
                  目标 {result.betaTarget}
                </div>
              </Card>
            </Col>
            <Col span={6}>
              <Card size="small">
                <Statistic
                  title="造价"
                  value={result.optimal.cost}
                  suffix="万元"
                  precision={1}
                  valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
                />
              </Card>
            </Col>
          </Row>

          {/* 各极限状态的 β */}
          <Card size="small" title="各极限状态可靠指标" style={{ marginBottom: 16 }}>
            <Descriptions column={4} size="small">
              <Descriptions.Item label="抗弯（正截面）">
                <span style={{ fontFamily: 'var(--mono)', fontWeight: 550 }}>
                  {result.optimal.betaFlexure.toFixed(2)}
                </span>
              </Descriptions.Item>
              <Descriptions.Item label="抗剪（斜截面）">
                <span style={{ fontFamily: 'var(--mono)' }}>{result.optimal.betaShear.toFixed(2)}</span>
              </Descriptions.Item>
              <Descriptions.Item label="裂缝宽度">
                <span style={{ fontFamily: 'var(--mono)' }}>{result.optimal.betaCrack.toFixed(2)}</span>
              </Descriptions.Item>
              <Descriptions.Item label="挠度">
                <span style={{ fontFamily: 'var(--mono)' }}>{result.optimal.betaDeflection.toFixed(2)}</span>
              </Descriptions.Item>
            </Descriptions>
          </Card>

          {/* 与初始设计对比 */}
          {result.initial && (
            <Card size="small" title="与初始设计对比" style={{ marginBottom: 16 }}>
              <Row gutter={14}>
                <Col span={12}>
                  <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 6 }}>
                    初始设计（经验值）
                  </div>
                  <div style={{ fontFamily: 'var(--mono)', fontSize: 13, lineHeight: 1.9 }}>
                    <div>梁高 {result.initial.girderHeight.toFixed(3)} m</div>
                    <div>配筋率 {(result.initial.rebarRatio * 100).toFixed(2)}%</div>
                    <div>
                      β = {result.initial.minBeta?.toFixed(2) ?? '-'}
                      <span style={{ color: 'var(--c-text-3)', marginLeft: 6 }}>
                        （目标 {result.betaTarget}）
                      </span>
                    </div>
                    <div>造价 {result.initial.cost?.toFixed(1) ?? '-'} 万元</div>
                  </div>
                </Col>
                <Col span={12}>
                  <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 6 }}>
                    优化后
                  </div>
                  <div style={{ fontFamily: 'var(--mono)', fontSize: 13, lineHeight: 1.9 }}>
                    <div>梁高 {result.optimal.girderHeight.toFixed(3)} m</div>
                    <div>配筋率 {(result.optimal.rebarRatio * 100).toFixed(2)}%</div>
                    <div style={{ color: 'var(--c-success)' }}>
                      β = {result.optimal.minBeta.toFixed(2)}
                    </div>
                    <div style={{ color: 'var(--c-primary)', fontWeight: 600 }}>
                      造价 {result.optimal.cost.toFixed(1)} 万元
                    </div>
                  </div>
                </Col>
              </Row>
              {result.saving && (
                <>
                  <Divider style={{ margin: '12px 0' }} />
                  <div style={{ fontSize: 12 }}>
                    造价变化：
                    <b
                      style={{
                        fontFamily: 'var(--mono)',
                        color: result.saving.costDelta >= 0 ? 'var(--c-success)' : 'var(--c-danger)',
                        marginLeft: 4,
                      }}
                    >
                      {result.saving.costDelta >= 0 ? '节省' : '增加'}{' '}
                      {Math.abs(result.saving.costDelta).toFixed(1)} 万元
                      （{result.saving.percent >= 0 ? '+' : ''}{result.saving.percent.toFixed(1)}%）
                    </b>
                  </div>
                </>
              )}
            </Card>
          )}

          {/* 候选方案 */}
          {result.candidates && result.candidates.length > 0 && (
            <Card size="small" title="各梁高下的候选方案">
              <Table
                dataSource={result.candidates}
                columns={candidateColumns}
                pagination={false}
                size="small"
                rowKey="girderHeight"
              />
            </Card>
          )}
        </>
      )}
    </div>
  )
}

// ══════════════════════════════════════════════════════════════
// 帕累托前沿
// ══════════════════════════════════════════════════════════════

const ParetoPanel: React.FC<{ params: BridgeDesignParams }> = ({ params }) => {
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<ParetoData | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await optimizeApi.runPareto(params)
      setResult(data)
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      setError(err?.response?.data?.detail || err?.message || '计算失败')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 12, color: 'var(--c-text-2)' }}>
          计算「目标可靠度 → 最低造价」的完整权衡曲线
          <span style={{ color: 'var(--c-text-3)', marginLeft: 8 }}>
            （约需 30~90 秒）
          </span>
        </span>
        <Button
          type="primary"
          icon={<ThunderboltOutlined />}
          loading={loading}
          onClick={run}
        >
          {result ? '重新计算' : '计算帕累托前沿'}
        </Button>
      </div>

      {loading && (
        <div className="analysis-loader" style={{ padding: '60px 0' }}>
          <div className="analysis-loader-bar" />
          <div className="analysis-loader-text">正在计算帕累托前沿（多目标可靠度分析）…</div>
          <div className="analysis-loader-sub">PARETO FRONTIER · COST vs RELIABILITY</div>
        </div>
      )}

      {error && <Alert type="error" message="计算失败" description={error} showIcon />}

      {!result && !loading && !error && (
        <Alert
          type="info"
          showIcon
          message="尚未计算"
          description="点击右上角按钮开始计算。该分析会对 7 个目标可靠指标分别求解最优设计，耗时较长。"
        />
      )}

      {result && !loading && <ParetoChart data={result} />}
    </div>
  )
}

// ══════════════════════════════════════════════════════════════
// 主面板
// ══════════════════════════════════════════════════════════════

const OptimizationPanel: React.FC<Props> = ({ params }) => {
  const tabs = [
    {
      key: 'ga',
      label: '遗传算法优化',
      children: <GaPanel params={params} />,
    },
    {
      key: 'reliability',
      label: '可靠度优化',
      children: <ReliabilityOptPanel params={params} />,
    },
    {
      key: 'pareto',
      label: '帕累托前沿',
      children: <ParetoPanel params={params} />,
    },
  ]

  return <Tabs defaultActiveKey="ga" items={tabs} size="small" />
}

export default OptimizationPanel
