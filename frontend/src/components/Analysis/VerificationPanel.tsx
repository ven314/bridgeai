import React, { useState, useEffect } from 'react'
import {
  Card, Row, Col, Statistic, Tag, Collapse, Alert, Typography,
  Timeline, Divider, Space, Spin, Table, Empty,
} from 'antd'
import {
  SafetyCertificateOutlined, ExperimentOutlined, WarningOutlined,
  CheckCircleOutlined, CodeOutlined,
} from '@ant-design/icons'
import { verificationApi } from '@/services/api'

const { Text, Paragraph } = Typography
const { Panel } = Collapse

// ══════════════════════════════════════════════════════════════
// 类型
// ══════════════════════════════════════════════════════════════

interface ScriptInfo {
  file: string
  checks: number
  desc: string
  method: string
  accuracy: string
}

interface ModuleInfo {
  module: string
  name: string
  checks: number
  scripts: ScriptInfo[]
}

interface Limitation {
  title: string
  severity: string
  detail: string
}

interface StatusData {
  summary: {
    modules: number
    scripts: number
    checks: number
    runCommand: string
    quickCommand: string
  }
  modules: ModuleInfo[]
  limitations: Limitation[]
  philosophy: string
  note: string
}

// ══════════════════════════════════════════════════════════════
// 严重度样式
// ══════════════════════════════════════════════════════════════

const SEVERITY_MAP: Record<string, { color: string; label: string }> = {
  high: { color: 'red', label: '重要' },
  medium: { color: 'orange', label: '中等' },
  low: { color: 'blue', label: '轻微' },
  info: { color: 'default', label: '说明' },
}

// ══════════════════════════════════════════════════════════════
// 主面板
// ══════════════════════════════════════════════════════════════

const VerificationPanel: React.FC = () => {
  const [loading, setLoading] = useState(true)
  const [data, setData] = useState<StatusData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    (async () => {
      try {
        const r = await verificationApi.getStatus() as StatusData
        setData(r)
      } catch (e: unknown) {
        const err = e as { message?: string }
        setError(err?.message || '加载失败')
      } finally {
        setLoading(false)
      }
    })()
  }, [])

  if (loading) {
    return (
      <div style={{ padding: '80px 0', textAlign: 'center' }}>
        <Spin tip="加载验证信息…" size="large">
          <div style={{ height: 60 }} />
        </Spin>
      </div>
    )
  }

  if (error || !data) {
    return <Empty description={error || '无数据'} />
  }

  const { summary, modules, limitations, philosophy } = data

  return (
    <div>
      {/* 总览 */}
      <Row gutter={12} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card size="small" className="stat-accent-primary">
            <Statistic
              title={<span style={{ fontSize: 11.5 }}>验证脚本</span>}
              value={summary.scripts}
              prefix={<ExperimentOutlined />}
              valueStyle={{ fontSize: 26, fontWeight: 600 }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title={<span style={{ fontSize: 11.5 }}>检查项</span>}
              value={summary.checks}
              prefix={<CheckCircleOutlined />}
              valueStyle={{
                fontSize: 26, fontWeight: 600,
                color: 'var(--c-success, #38a169)',
              }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title={<span style={{ fontSize: 11.5 }}>覆盖模块</span>}
              value={summary.modules}
              prefix={<SafetyCertificateOutlined />}
              valueStyle={{ fontSize: 26, fontWeight: 600 }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title={<span style={{ fontSize: 11.5 }}>已知局限</span>}
              value={limitations.length}
              prefix={<WarningOutlined />}
              valueStyle={{
                fontSize: 26, fontWeight: 600,
                color: 'var(--c-warning, #dd6b20)',
              }}
            />
          </Card>
        </Col>
      </Row>

      {/* 理念说明 */}
      <Alert
        type="info"
        showIcon
        icon={<SafetyCertificateOutlined />}
        message="验证理念"
        description={
          <div style={{ fontSize: 11.5, lineHeight: 1.9 }}>
            <div>{philosophy}</div>
            <Divider style={{ margin: '8px 0' }} />
            <div style={{ color: 'var(--c-text-3)' }}>
              <CodeOutlined /> 完整回归：
              <code style={{
                marginLeft: 6, padding: '1px 6px',
                background: 'var(--c-surface-3)', borderRadius: 3,
                fontFamily: 'var(--mono)', fontSize: 11,
              }}>
                {summary.runCommand}
              </code>
              <span style={{ marginLeft: 12 }}>快速自检（4 秒）：</span>
              <code style={{
                padding: '1px 6px',
                background: 'var(--c-surface-3)', borderRadius: 3,
                fontFamily: 'var(--mono)', fontSize: 11,
              }}>
                {summary.quickCommand}
              </code>
            </div>
          </div>
        }
        style={{ marginBottom: 16 }}
      />

      {/* 各模块验证 */}
      <Card
        size="small"
        title={<span><ExperimentOutlined /> 各模块验证方法与精度</span>}
        style={{ marginBottom: 16 }}
      >
        <Collapse
          ghost
          defaultActiveKey={modules.map(m => m.module)}
          expandIconPosition="end"
        >
          {modules.map(m => (
            <Panel
              key={m.module}
              header={
                <div style={{
                  display: 'flex', justifyContent: 'space-between',
                  alignItems: 'center', paddingRight: 8,
                }}>
                  <Space size={10}>
                    <Text strong style={{ fontSize: 12.5 }}>{m.name}</Text>
                    <Tag style={{ fontSize: 10 }}>{m.scripts.length} 脚本</Tag>
                    {m.checks > 0 && (
                      <Tag color="blue" style={{ fontSize: 10 }}>
                        {m.checks} 项检查
                      </Tag>
                    )}
                  </Space>
                </div>
              }
            >
              <Table
                dataSource={m.scripts}
                rowKey="file"
                pagination={false}
                size="small"
                columns={[
                  {
                    title: '脚本', dataIndex: 'file', key: 'file', width: 220,
                    render: (v: string) => (
                      <code style={{
                        fontSize: 10.5, fontFamily: 'var(--mono)',
                        color: 'var(--c-primary)',
                      }}>{v}</code>
                    ),
                  },
                  {
                    title: '验证内容', dataIndex: 'desc', key: 'desc', width: 180,
                  },
                  {
                    title: '对照方法', dataIndex: 'method', key: 'method',
                    render: (v: string) => (
                      <span style={{ fontSize: 11.5, color: 'var(--c-text-2)' }}>{v}</span>
                    ),
                  },
                  {
                    title: '精度 / 结果', dataIndex: 'accuracy', key: 'accuracy',
                    width: 140,
                    render: (v: string) => (
                      <span style={{
                        fontSize: 11.5,
                        color: v === '—' ? 'var(--c-text-3)' : 'var(--c-success, #38a169)',
                        fontWeight: v === '—' ? 400 : 500,
                      }}>{v}</span>
                    ),
                  },
                ]}
              />
            </Panel>
          ))}
        </Collapse>
      </Card>

      {/* 已知局限 */}
      <Card
        size="small"
        title={<span><WarningOutlined /> 已知局限（诚实说明）</span>}
      >
        <Timeline
          items={limitations.map(l => {
            const s = SEVERITY_MAP[l.severity] || SEVERITY_MAP.info
            return {
              color: s.color === 'red' ? 'red'
                : s.color === 'orange' ? 'orange'
                : s.color === 'blue' ? 'blue' : 'gray',
              children: (
                <div>
                  <Space size={8} style={{ marginBottom: 4 }}>
                    <Text strong style={{ fontSize: 12.5 }}>{l.title}</Text>
                    <Tag color={s.color} style={{ fontSize: 9.5 }}>
                      {s.label}
                    </Tag>
                  </Space>
                  <Paragraph
                    style={{
                      margin: 0, fontSize: 11.5,
                      color: 'var(--c-text-2)', lineHeight: 1.85,
                    }}
                  >
                    {l.detail}
                  </Paragraph>
                </div>
              ),
            }
          })}
        />

        <div style={{
          marginTop: 14, padding: '10px 12px',
          background: 'var(--c-surface-2, #fafbfc)',
          borderLeft: '3px solid var(--c-warning, #dd6b20)',
          borderRadius: 3, fontSize: 11.5,
          color: 'var(--c-text-2)', lineHeight: 1.85,
        }}>
          <b>为什么要公开局限？</b>
          <div style={{ color: 'var(--c-text-3)', marginTop: 4 }}>
            一个声称"什么都能算对"的软件是不可信的。
            把不能算的、算不准的、适用范围外的明确列出来，
            使用者才知道什么时候该找专业软件复核。
          </div>
        </div>
      </Card>
    </div>
  )
}

export default VerificationPanel
