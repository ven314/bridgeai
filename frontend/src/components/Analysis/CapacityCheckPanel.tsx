import React, { useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import { Card, Table, Tag, Progress, Typography, Row, Col, Alert, Divider } from 'antd'
import { CheckCircleOutlined, CloseCircleOutlined } from '@ant-design/icons'
import SectionRebarDiagram from '@/components/Visualization/SectionRebarDiagram'
import type { CapacityCheckData } from '@/types/bridge'

const { Text } = Typography

interface Props {
  results: CapacityCheckData
  /** 梁型与截面尺寸（用于绘制配筋示意图） */
  girderType?: string
  girderHeight?: number
  deckWidth?: number
  /** 主梁片数 */
  girderCount?: number
}

const StatusTag: React.FC<{ passed: boolean }> = ({ passed }) => (
  passed
    ? <Tag icon={<CheckCircleOutlined />} color="success">满足</Tag>
    : <Tag icon={<CloseCircleOutlined />} color="error">不满足</Tag>
)

const columns = (unit1: string, unit2: string) => [
  { title: '位置', dataIndex: 'location', key: 'location', width: 110 },
  {
    title: `需求值 (${unit1})`,
    dataIndex: 'demand',
    key: 'demand',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(2)}</span>,
    width: 130,
  },
  {
    title: `承载力/限值 (${unit2})`,
    dataIndex: 'capacity',
    key: 'capacity',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(2)}</span>,
    width: 140,
  },
  {
    title: '利用率',
    dataIndex: 'ratio',
    key: 'ratio',
    render: (ratio: number) => (
      <Progress
        percent={Math.min(ratio * 100, 100)}
        status={ratio > 1 ? 'exception' : ratio > 0.85 ? 'normal' : 'success'}
        format={() => `${(ratio * 100).toFixed(1)}%`}
        strokeColor={
          ratio > 1
            ? 'var(--c-danger)'
            : ratio > 0.85
              ? 'var(--c-warning)'
              : { '0%': '#1e9e50', '100%': '#13b3a2' }
        }
      />
    ),
    width: 170,
  },
  {
    title: '结果',
    dataIndex: 'passed',
    key: 'passed',
    render: (passed: boolean) => <StatusTag passed={passed} />,
    width: 84,
  },
  {
    title: '说明',
    dataIndex: 'message',
    key: 'message',
    ellipsis: true,
  },
]

const CapacityCheckPanel: React.FC<Props> = ({
  results,
  girderType = 'T_BEAM',
  girderHeight = 2500,
  deckWidth = 12000,
  girderCount = 5,
}) => {
  const { summary } = results
  const passRate = (summary.passedChecks / summary.totalChecks) * 100

  // 单梁有效宽度
  const singleWidth = deckWidth / Math.max(girderCount, 1)

  // ── 四项验算的利用率对比条 ──
  const ratioBarOption = useMemo(() => {
    const items = [
      { name: '抗弯', ratio: results.flexure?.[0]?.ratio ?? 0 },
      { name: '抗剪', ratio: results.shear?.[0]?.ratio ?? 0 },
      { name: '裂缝', ratio: results.crack?.[0]?.ratio ?? 0 },
      { name: '挠度', ratio: results.deflection?.[0]?.ratio ?? 0 },
    ]

    return {
      grid: { left: 56, right: 70, top: 22, bottom: 26 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (ps: Array<{ name: string; value: number }>) =>
          `${ps[0]?.name}<br/>利用率 <b>${(ps[0]?.value * 100).toFixed(1)}%</b>`,
      },
      xAxis: {
        type: 'value',
        max: Math.max(1.2, ...items.map(i => i.ratio * 1.1)),
        axisLabel: {
          fontSize: 9,
          color: '#8fa3b8',
          formatter: (v: number) => `${(v * 100).toFixed(0)}%`,
        },
        splitLine: { lineStyle: { color: '#f0f3f7' } },
      },
      yAxis: {
        type: 'category',
        data: items.map(i => i.name),
        axisLabel: { fontSize: 11, color: '#5b6b7c' },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'bar',
          data: items.map(i => ({
            value: i.ratio,
            itemStyle: {
              borderRadius: [0, 3, 3, 0],
              color: i.ratio > 1
                ? '#e53e3e'
                : i.ratio > 0.85
                  ? '#dd9b1f'
                  : { type: 'linear', x: 0, y: 0, x2: 1, y2: 0,
                      colorStops: [
                        { offset: 0, color: '#1e9e50' },
                        { offset: 1, color: '#13b3a2' },
                      ] },
            },
          })),
          barWidth: '52%',
          label: {
            show: true,
            position: 'right',
            formatter: (p: { value: number }) => `${(p.value * 100).toFixed(1)}%`,
            fontSize: 10,
            color: '#5b6b7c',
            fontFamily: 'monospace',
          },
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { type: 'dashed', color: '#e53e3e', width: 1.3 },
            label: { formatter: '限值 100%', fontSize: 9, color: '#e53e3e' },
            data: [{ xAxis: 1.0 }],
          },
        },
      ],
    }
  }, [results])

  // ── 抗弯能力对比（需求 vs 抗力）──
  const momentBarOption = useMemo(() => {
    const flex = results.flexure?.[0]
    const shear = results.shear?.[0]
    if (!flex && !shear) return null

    return {
      grid: { left: 64, right: 24, top: 30, bottom: 36 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { top: 0, textStyle: { fontSize: 10.5 }, itemGap: 16 },
      xAxis: {
        type: 'category',
        data: ['正截面抗弯 (kN·m)', '斜截面抗剪 (kN)'],
        axisLabel: { fontSize: 10, color: '#5b6b7c' },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
      },
      yAxis: {
        type: 'value',
        axisLabel: { fontSize: 9, color: '#8fa3b8' },
        splitLine: { lineStyle: { color: '#f0f3f7' } },
      },
      series: [
        {
          name: '需求值',
          type: 'bar',
          data: [flex?.demand ?? 0, shear?.demand ?? 0],
          barWidth: '32%',
          itemStyle: { color: '#c05621', borderRadius: [3, 3, 0, 0] },
          label: {
            show: true, position: 'top', fontSize: 9.5,
            formatter: (p: { value: number }) => p.value.toFixed(0),
            color: '#c05621',
          },
        },
        {
          name: '抗力/限值',
          type: 'bar',
          data: [flex?.capacity ?? 0, shear?.capacity ?? 0],
          barWidth: '32%',
          itemStyle: { color: '#2b6cb0', borderRadius: [3, 3, 0, 0] },
          label: {
            show: true, position: 'top', fontSize: 9.5,
            formatter: (p: { value: number }) => p.value.toFixed(0),
            color: '#2b6cb0',
          },
        },
      ],
    }
  }, [results])

  return (
    <div>
      {/* 总体结果 */}
      <Alert
        message={
          results.passed
            ? `承载力验算全部通过（${summary.totalChecks}/${summary.totalChecks}）`
            : `承载力验算部分不满足（通过 ${summary.passedChecks}/${summary.totalChecks}）`
        }
        description={
          summary.designMoment !== undefined
            ? `本页采用荷载组合后的设计值：设计弯矩 ${summary.designMoment.toFixed(1)} kN·m` +
              (summary.designShear !== undefined
                ? `，设计剪力 ${summary.designShear.toFixed(1)} kN`
                : '') +
              '。该值大于静力分析页显示的标准值，属正常的组合放大，非数据错误。'
            : undefined
        }
        type={results.passed ? 'success' : 'error'}
        showIcon
        style={{ marginBottom: 16 }}
      />

      {/* ── 可视化区：截面配筋 + 利用率 + 能力对比 ── */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        {/* 截面配筋图 */}
        <Col span={8}>
          <Card
            size="small"
            title="截面配筋示意"
            extra={
              <Tag color="blue" style={{ fontSize: 10 }}>
                单梁 {singleWidth.toFixed(0)} mm 宽
              </Tag>
            }
          >
            <div style={{ display: 'flex', justifyContent: 'center' }}>
              <SectionRebarDiagram
                girderType={girderType}
                height={girderHeight}
                width={singleWidth}
                rebarArea={summary.rebarArea}
                svgWidth={340}
                svgHeight={400}
              />
            </div>
            <div style={{
              marginTop: 8, padding: '8px 10px',
              background: 'var(--c-surface-2)', borderRadius: 4,
              fontSize: 11, lineHeight: 1.75, color: 'var(--c-text-2)',
            }}>
              <div>
                配筋率 <b style={{ fontFamily: 'var(--mono)', color: 'var(--c-primary)' }}>
                  {summary.rebarRatio?.toFixed(3)}%
                </b>
                　·　单片梁承担 {girderCount} 片中的 1 片
              </div>
              <div style={{ fontSize: 10, color: 'var(--c-text-3)', marginTop: 2 }}>
                图中钢筋按实际根数与直径绘制，非示意
              </div>
            </div>
          </Card>
        </Col>

        {/* 利用率对比 */}
        <Col span={8}>
          <Card size="small" title="四项验算利用率">
            <ReactECharts
              option={ratioBarOption}
              style={{ height: 240 }}
              notMerge
              key={`ratio-${summary.maxRatio}`}
            />
            <div style={{
              fontSize: 11, color: 'var(--c-text-3)',
              marginTop: 4, lineHeight: 1.75,
            }}>
              红色虚线为 100% 限值。利用率越接近 100%，
              说明设计越「刚好」——再小则浪费，再大则不满足。
            </div>
          </Card>
        </Col>

        {/* 能力对比 */}
        <Col span={8}>
          <Card size="small" title="需求 vs 抗力">
            {momentBarOption ? (
              <>
                <ReactECharts
                  option={momentBarOption}
                  style={{ height: 240 }}
                  notMerge
                  key={`cap-${summary.maxRatio}`}
                />
                <div style={{
                  fontSize: 11, color: 'var(--c-text-3)',
                  marginTop: 4, lineHeight: 1.75,
                }}>
                  抗力柱高于需求柱即为满足。两者高度差就是安全余量。
                </div>
              </>
            ) : (
              <div style={{ padding: '60px 0', textAlign: 'center', color: 'var(--c-text-3)' }}>
                无数据
              </div>
            )}
          </Card>
        </Col>
      </Row>

      {/* 关键指标 */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card size="small" style={{ textAlign: 'center' }}
                className={results.passed ? 'stat-accent-success' : 'stat-accent-danger'}>
            <div style={{
              fontSize: 24, fontWeight: 600, fontFamily: 'var(--mono)',
              color: results.passed ? 'var(--c-success)' : 'var(--c-danger)',
            }}>
              {summary.passedChecks}/{summary.totalChecks}
            </div>
            <Text type="secondary">验算通过项</Text>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" style={{ textAlign: 'center' }} className="stat-accent-primary">
            <div style={{
              fontSize: 24, fontWeight: 600, fontFamily: 'var(--mono)',
              color: 'var(--c-primary)',
            }}>
              {(summary.maxRatio * 100).toFixed(1)}%
            </div>
            <Text type="secondary">最大利用率</Text>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" style={{ textAlign: 'center' }}>
            <div style={{ fontSize: 20, fontWeight: 600, fontFamily: 'var(--mono)' }}>
              {summary.rebarArea?.toFixed(0)}
            </div>
            <Text type="secondary">配筋面积 (mm²)</Text>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" style={{ textAlign: 'center' }}>
            <Text type="secondary">整体合格率</Text>
            <Progress percent={passRate} status={results.passed ? 'success' : 'exception'} />
          </Card>
        </Col>
      </Row>

      {/* 正截面抗弯 */}
      <Divider orientation="left">正截面抗弯承载力验算</Divider>
      <Table
        dataSource={results.flexure}
        columns={columns('kN·m', 'kN·m')}
        pagination={false}
        size="small"
        rowKey="location"
        rowClassName={(r) => r.passed ? '' : 'row-fail'}
      />

      {/* 斜截面抗剪 */}
      <Divider orientation="left">斜截面抗剪承载力验算</Divider>
      <Table
        dataSource={results.shear}
        columns={columns('kN', 'kN')}
        pagination={false}
        size="small"
        rowKey="location"
        rowClassName={(r) => r.passed ? '' : 'row-fail'}
      />

      {/* 裂缝宽度 */}
      <Divider orientation="left">裂缝宽度验算</Divider>
      <Table
        dataSource={results.crack}
        columns={columns('mm', 'mm')}
        pagination={false}
        size="small"
        rowKey="location"
        rowClassName={(r) => r.passed ? '' : 'row-fail'}
      />

      {/* 挠度 */}
      <Divider orientation="left">挠度验算</Divider>
      <Table
        dataSource={results.deflection}
        columns={columns('mm', 'mm')}
        pagination={false}
        size="small"
        rowKey="location"
        rowClassName={(r) => r.passed ? '' : 'row-fail'}
      />

      <style>{`
        .row-fail td { background: var(--c-danger-bg) !important; }
      `}</style>
    </div>
  )
}

export default CapacityCheckPanel
