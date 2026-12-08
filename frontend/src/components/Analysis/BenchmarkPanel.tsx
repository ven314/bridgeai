import React, { useState, useEffect } from 'react'
import {
  Card, Table, Tag, Alert, Row, Col, Statistic, Typography,
  Button, Divider,
} from 'antd'
import {
  CheckCircleFilled, CloseCircleFilled, ReloadOutlined,
  ExperimentOutlined, CalculatorOutlined,
} from '@ant-design/icons'
import { advancedApi } from '@/services/api'

const { Text, Paragraph } = Typography

interface BenchStep {
  step: string
  formula: string
  value: string
}

interface BenchCase {
  code: string
  name: string
  category: string
  description: string
  inputs: Record<string, string | number>
  steps: BenchStep[]
  manualResult: number | null
  softwareResult: number | null
  unit: string
  error: number | null
  tolerance: number
  passed: boolean
  note: string
}

interface BenchData {
  cases: BenchCase[]
  summary: {
    total: number
    passed: number
    allPassed: boolean
    maxError: number
    avgError: number
    byCategory: Record<string, { total: number; passed: number }>
  }
  note: string
}

const BenchmarkPanel: React.FC = () => {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<BenchData | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await advancedApi.getBenchmarks()
      setData(res as unknown as BenchData)
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      setError(err?.response?.data?.detail || err?.message || '加载失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  if (error) {
    return <Alert type="error" showIcon message="加载失败" description={error} />
  }

  if (!data) {
    return (
      <div className="analysis-loader" style={{ padding: '60px 0' }}>
        <div className="analysis-loader-bar" />
        <div className="analysis-loader-text">运行基准算例…</div>
        <div className="analysis-loader-sub">BENCHMARK VERIFICATION</div>
      </div>
    )
  }

  const { cases, summary } = data

  // 表格列
  const columns = [
    {
      title: '编号',
      dataIndex: 'code',
      key: 'code',
      width: 76,
      render: (v: string) => (
        <span style={{ fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--c-text-3)' }}>
          {v}
        </span>
      ),
    },
    {
      title: '算例',
      dataIndex: 'name',
      key: 'name',
      render: (v: string, r: BenchCase) => (
        <div>
          <div style={{ fontSize: 12.5, fontWeight: 500 }}>{v}</div>
          <div style={{ fontSize: 10.5, color: 'var(--c-text-3)' }}>{r.description}</div>
        </div>
      ),
    },
    {
      title: '类别',
      dataIndex: 'category',
      key: 'category',
      width: 96,
      render: (v: string) => {
        const colors: Record<string, string> = {
          '静力分析': 'blue',
          '承载力验算': 'purple',
          '徐变收缩': 'magenta',
          '预应力': 'orange',
        }
        return <Tag color={colors[v] || 'default'} style={{ fontSize: 10 }}>{v}</Tag>
      },
    },
    {
      title: '手算值',
      dataIndex: 'manualResult',
      key: 'manualResult',
      width: 110,
      render: (v: number, r: BenchCase) => (
        <span style={{ fontFamily: 'var(--mono)', fontSize: 11.5 }}>
          {v?.toFixed(4)} {r.unit}
        </span>
      ),
    },
    {
      title: '软件值',
      dataIndex: 'softwareResult',
      key: 'softwareResult',
      width: 110,
      render: (v: number, r: BenchCase) => (
        <span style={{ fontFamily: 'var(--mono)', fontSize: 11.5 }}>
          {v?.toFixed(4)} {r.unit}
        </span>
      ),
    },
    {
      title: '误差',
      dataIndex: 'error',
      key: 'error',
      width: 96,
      render: (v: number, r: BenchCase) => {
        const good = v !== null && v <= r.tolerance
        return (
          <span style={{
            fontFamily: 'var(--mono)',
            fontSize: 11.5,
            color: good ? 'var(--c-success)' : 'var(--c-danger)',
            fontWeight: 550,
          }}>
            {v !== null ? `${v.toFixed(3)}%` : '—'}
          </span>
        )
      },
    },
    {
      title: '判定',
      dataIndex: 'passed',
      key: 'passed',
      width: 70,
      render: (v: boolean) => (
        v
          ? <CheckCircleFilled style={{ color: 'var(--c-success)', fontSize: 15 }} />
          : <CloseCircleFilled style={{ color: 'var(--c-danger)', fontSize: 15 }} />
      ),
    },
  ]

  return (
    <div>
      {/* 总览 */}
      <Alert
        type={summary.allPassed ? 'success' : 'warning'}
        showIcon
        style={{ marginBottom: 16 }}
        message={
          <span style={{ fontSize: 13, fontWeight: 600 }}>
            {summary.allPassed
              ? `全部 ${summary.total} 项基准算例通过验证`
              : `${summary.passed}/${summary.total} 项通过`}
          </span>
        }
        description={
          <span style={{ fontSize: 12, lineHeight: 1.9 }}>
            每个算例都给出<b>完整的手算过程</b>（公式 + 代入值），可逐行复核。
            误差为「软件值」相对「手算值」的偏差。
            平均误差 <b style={{ color: 'var(--c-success)' }}>{summary.avgError.toFixed(4)}%</b>，
            最大误差 <b>{summary.maxError.toFixed(4)}%</b>。
          </span>
        }
      />

      <Row gutter={14} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card size="small" className="stat-accent-success">
            <Statistic
              title="通过算例"
              value={summary.passed}
              suffix={`/ ${summary.total}`}
              valueStyle={{ color: 'var(--c-success)', fontFamily: 'var(--mono)', fontSize: 22 }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title="平均误差"
              value={summary.avgError}
              suffix="%"
              precision={4}
              valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title="最大误差"
              value={summary.maxError}
              suffix="%"
              precision={4}
              valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 6 }}>
              分类覆盖
            </div>
            <div style={{ fontSize: 11, lineHeight: 1.7 }}>
              {Object.entries(summary.byCategory).map(([cat, st]) => (
                <div key={cat}>
                  {cat}：{st.passed}/{st.total}
                </div>
              ))}
            </div>
          </Card>
        </Col>
      </Row>

      {/* 算例表 */}
      <Card
        size="small"
        title={<><ExperimentOutlined /> 基准算例对比</>}
        style={{ marginBottom: 16 }}
        extra={
          <Button size="small" icon={<ReloadOutlined />} loading={loading} onClick={load}>
            重新运行
          </Button>
        }
      >
        <Table
          dataSource={cases}
          columns={columns}
          pagination={false}
          size="small"
          rowKey="code"
          expandable={{
            expandedRowRender: (r: BenchCase) => (
              <div style={{ padding: '8px 12px' }}>
                {/* 输入参数 */}
                <div style={{ marginBottom: 12 }}>
                  <Text style={{ fontSize: 11, color: 'var(--c-text-3)' }}>输入参数：</Text>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 4 }}>
                    {Object.entries(r.inputs).map(([k, v]) => (
                      <span key={k} style={{
                        fontSize: 10.5,
                        padding: '2px 7px',
                        background: 'var(--c-surface-2)',
                        borderRadius: 3,
                        fontFamily: 'var(--mono)',
                      }}>
                        {k} = {v}
                      </span>
                    ))}
                  </div>
                </div>

                {/* 手算过程 */}
                <div style={{
                  background: '#fafbfc',
                  border: '1px solid var(--c-border)',
                  borderRadius: 4,
                  overflow: 'hidden',
                }}>
                  <div style={{
                    padding: '6px 12px',
                    background: '#eef5ff',
                    fontSize: 11,
                    fontWeight: 600,
                    color: '#0d47a1',
                  }}>
                    <CalculatorOutlined /> 手算过程
                  </div>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11.5 }}>
                    <thead>
                      <tr style={{ background: '#f7f9fc' }}>
                        <th style={{ padding: '5px 12px', textAlign: 'left', width: '16%' }}>步骤</th>
                        <th style={{ padding: '5px 12px', textAlign: 'left', width: '34%' }}>公式</th>
                        <th style={{ padding: '5px 12px', textAlign: 'left' }}>代入计算</th>
                      </tr>
                    </thead>
                    <tbody>
                      {r.steps.map((s, i) => (
                        <tr key={i} style={{ borderTop: '1px solid #eef1f5' }}>
                          <td style={{ padding: '5px 12px', color: 'var(--c-text-2)' }}>{s.step}</td>
                          <td style={{
                            padding: '5px 12px',
                            fontFamily: 'var(--mono)',
                            fontSize: 11,
                            color: '#2b6cb0',
                          }}>
                            {s.formula}
                          </td>
                          <td style={{
                            padding: '5px 12px',
                            fontFamily: 'var(--mono)',
                            fontSize: 11,
                          }}>
                            {s.value}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* 结果对比 */}
                <div style={{
                  marginTop: 10,
                  padding: '8px 12px',
                  background: r.passed ? '#f6ffed' : '#fff2f0',
                  border: `1px solid ${r.passed ? '#b7eb8f' : '#ffccc7'}`,
                  borderRadius: 4,
                  fontSize: 12,
                }}>
                  <b>手算 {r.manualResult?.toFixed(4)} {r.unit}</b>
                  {' → '}
                  <b>软件 {r.softwareResult?.toFixed(4)} {r.unit}</b>
                  {'　'}
                  <span style={{
                    color: r.passed ? 'var(--c-success)' : 'var(--c-danger)',
                    fontWeight: 600,
                  }}>
                    误差 {r.error?.toFixed(4)}%（限值 {r.tolerance}%）
                  </span>
                  {r.note && (
                    <div style={{ marginTop: 4, fontSize: 11, color: 'var(--c-text-3)' }}>
                      {r.note}
                    </div>
                  )}
                </div>
              </div>
            ),
          }}
        />
      </Card>

      {/* 说明 */}
      <Card size="small" title="关于基准算例">
        <Paragraph style={{ fontSize: 12, lineHeight: 1.9, color: 'var(--c-text-2)' }}>
          {data.note}
        </Paragraph>
        <Divider style={{ margin: '10px 0' }} />
        <div style={{ fontSize: 11.5, color: 'var(--c-text-3)', lineHeight: 1.9 }}>
          <b>为什么这很重要：</b>
          <div>· 商业软件的计算过程是黑箱，用户只能「相信」结果</div>
          <div>· 本软件的每个算例都公开手算过程，可逐行复核，误差量化呈现</div>
          <div>· 开发过程中，基准算例抓出了多个真实错误（如简支梁活载漏算车道数、
              徐变系数公式分母多除 10），这些都记在算例的调试记录里</div>
          <div style={{ marginTop: 6 }}>
            <b>局限：</b>算例覆盖的是单项计算公式的正确性，
            不覆盖整体结构分析（如复杂超静定体系、空间效应）。
            整体分析的正确性由其他专项验证脚本保证。
          </div>
        </div>
      </Card>
    </div>
  )
}

export default BenchmarkPanel
