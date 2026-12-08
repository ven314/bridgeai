import React, { useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import { Card, Table, Tag, Alert, Row, Col, Statistic } from 'antd'
import type { ParetoData } from '@/types/reliability'

interface Props {
  data: ParetoData
}

const ParetoChart: React.FC<Props> = ({ data }) => {
  const { points, marginalCost, recommended, referenceLines, conclusion } = data

  const feasible = useMemo(
    () => points.filter(p => p.feasible && typeof p.cost === 'number'),
    [points],
  )

  // 调试：确认进入图表的数据点数（浏览器控制台可查）
  React.useEffect(() => {
    // eslint-disable-next-line no-console
    console.debug('[ParetoChart] 有效点', feasible.length, feasible.map(p => p.betaTarget))
  }, [feasible])

  const option = useMemo(() => {

    return {
      grid: { left: 68, right: 40, top: 48, bottom: 60 },
      tooltip: {
        trigger: 'item',
        // 数据为 [β, cost]，按索引回查设计参数
        formatter: (params: { data: [number, number]; dataIndex: number }) => {
          const [beta, cost] = params.data
          const p = feasible[params.dataIndex]
          return (
            `<b>目标 β = ${beta.toFixed(2)}</b><br/>` +
            `造价 ${cost.toFixed(1)} 万元<br/>` +
            `梁高 ${(p?.girderHeight ?? 0).toFixed(3)} m<br/>` +
            `配筋率 ${((p?.rebarRatio ?? 0) * 100).toFixed(2)}%`
          )
        },
      },
      xAxis: {
        type: 'value',
        name: '目标可靠指标 β',
        nameLocation: 'middle',
        nameGap: 30,
        // 不手动指定 min/max：交给 ECharts 按数据范围自动缩放
        // （曾用 Math.floor/ceil 手动计算，因边界值取整误差导致
        //   后半段数据点被裁掉，图上只剩前 3 个点）
        min: 'dataMin',
        max: 'dataMax',
        splitLine: { lineStyle: { type: 'dashed', color: '#eef1f5' } },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
        axisLabel: { color: '#5b6b7c' },
      },
      yAxis: {
        type: 'value',
        name: '最低可行造价（万元）',
        nameLocation: 'middle',
        nameGap: 48,
        min: 'dataMin',
        max: 'dataMax',
        splitLine: { lineStyle: { type: 'dashed', color: '#eef1f5' } },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
        axisLabel: { color: '#5b6b7c' },
      },
      series: [
        {
          name: '帕累托前沿',
          type: 'line',
          smooth: true,
          symbol: 'circle',
          symbolSize: 10,
          lineStyle: { width: 3, color: '#2b6cb0' },
          itemStyle: { color: '#2b6cb0', borderColor: '#fff', borderWidth: 2 },
          emphasis: { focus: 'series' },
          // 去掉 areaStyle：渐变面积的坐标计算在部分场景会异常，
          // 导致折线被裁到前几个点（实测 7 点只画 4 点）。
          // 纯折线 + 数据点标记已足够表达帕累托前沿的形状。
          data: feasible.map(p => [p.betaTarget, p.cost]),
          markLine: {
            silent: true,
            symbol: ['none', 'none'],
            lineStyle: { type: 'dashed', color: '#c05621', width: 1.2, opacity: 0.75 },
            label: {
              position: 'insideEndTop',
              formatter: (p: { name: string }) => p.name,
              color: '#c05621',
              fontSize: 10,
            },
            data: referenceLines.map(r => ({
              xAxis: r.beta,
              name: `规范 β=${r.beta}`,
            })),
          },
          markPoint: recommended
            ? {
                symbol: 'circle',
                symbolSize: 22,
                itemStyle: {
                  color: '#2f855a',
                  borderColor: '#fff',
                  borderWidth: 3,
                  shadowBlur: 8,
                  shadowColor: 'rgba(47,133,90,0.4)',
                },
                label: {
                  show: true,
                  position: 'top',
                  formatter: '推荐',
                  color: '#2f855a',
                  fontSize: 11,
                  fontWeight: 'bold',
                },
                data: [
                  { coord: [recommended.betaTarget, recommended.cost] },
                ],
              }
            : undefined,
        },
      ],
    }
  }, [feasible, referenceLines, recommended])

  const marginalColumns = [
    { title: 'β 区间', dataIndex: 'range', key: 'range', width: 110 },
    {
      title: '造价变化',
      dataIndex: 'deltaCost',
      key: 'deltaCost',
      render: (v: number) => (
        <span style={{ fontFamily: 'var(--mono)', color: v >= 0 ? 'var(--c-danger)' : 'var(--c-success)' }}>
          {v >= 0 ? '+' : ''}{v.toFixed(1)} 万
        </span>
      ),
    },
    {
      title: '边际成本',
      dataIndex: 'costPerBeta',
      key: 'costPerBeta',
      render: (v: number | null) => (
        v === null ? '-' : (
          <span style={{ fontFamily: 'var(--mono)', fontWeight: 550 }}>
            {v.toFixed(1)} 万元/β
          </span>
        )
      ),
    },
    {
      title: '解读',
      dataIndex: 'interpret',
      key: 'interpret',
      render: (v: string) => <span style={{ fontSize: 11, color: 'var(--c-text-3)' }}>{v}</span>,
    },
  ]

  const marginalRows = marginalCost.map((m, i) => {
    const prev = marginalCost[i - 1]
    let interpret = ''
    if (prev && m.costPerBeta && prev.costPerBeta) {
      if (m.costPerBeta > prev.costPerBeta * 1.3) interpret = '边际成本显著上升'
      else if (m.costPerBeta < prev.costPerBeta * 0.7) interpret = '边际成本下降'
      else interpret = '边际成本平稳'
    } else {
      interpret = '起始段'
    }
    return {
      key: `${m.fromBeta}-${m.toBeta}`,
      range: `${m.fromBeta} → ${m.toBeta}`,
      deltaCost: m.deltaCost,
      costPerBeta: m.costPerBeta,
      interpret,
    }
  })

  return (
    <div>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="造价-可靠度帕累托前沿"
        description={
          <span style={{ fontSize: 12, lineHeight: 1.9 }}>
            每个点代表「在给定可靠指标下的最低造价设计」。
            前沿上的任何一点都不能同时做到更便宜又更安全，
            因此这条曲线就是当前桥型与材料条件下的全部最优选择。
            <br />
            规范目标可靠指标已用橙色虚线标出，绿色图钉为规范目标对应的推荐方案。
          </span>
        }
      />

      <Card size="small" style={{ marginBottom: 16 }}>
        <ReactECharts
          option={option}
          style={{ height: 400 }}
          notMerge
          // 去掉 lazyUpdate：配合 notMerge 时，首帧可能只渲染部分数据点
          // （实测 7 个点只画出前 4 个）。改为每次完整重绘。
          // key 用数据长度与首末 β，确保换数据时彻底重建实例。
          key={`pareto-${feasible.length}-${feasible[0]?.betaTarget}-${feasible[feasible.length - 1]?.betaTarget}`}
        />
      </Card>

      {/* 推荐方案 */}
      {recommended && (
        <Row gutter={14} style={{ marginBottom: 16 }}>
          <Col span={6}>
            <Card size="small" className="stat-accent-success">
              <Statistic
                title="推荐方案（规范目标）"
                value={recommended.betaTarget}
                suffix={`β`}
                precision={2}
                valueStyle={{ color: 'var(--c-success)', fontFamily: 'var(--mono)', fontSize: 20 }}
              />
            </Card>
          </Col>
          <Col span={6}>
            <Card size="small">
              <Statistic
                title="造价"
                value={recommended.cost}
                suffix="万元"
                precision={1}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
              />
            </Card>
          </Col>
          <Col span={6}>
            <Card size="small">
              <Statistic
                title="梁高"
                value={recommended.girderHeight ?? 0}
                suffix="m"
                precision={3}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
              />
            </Card>
          </Col>
          <Col span={6}>
            <Card size="small">
              <Statistic
                title="配筋率"
                value={(recommended.rebarRatio ?? 0) * 100}
                suffix="%"
                precision={2}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
              />
            </Card>
          </Col>
        </Row>
      )}

      {/* 边际成本 */}
      <Card size="small" title="边际成本分析" style={{ marginBottom: 16 }}>
        <Table
          dataSource={marginalRows}
          columns={marginalColumns}
          pagination={false}
          size="small"
        />
      </Card>

      {/* 前沿点明细 */}
      <Card size="small" title="前沿点明细" style={{ marginBottom: 16 }}>
        <Table
          dataSource={feasible}
          pagination={false}
          size="small"
          rowKey="betaTarget"
          columns={[
            {
              title: '目标 β', dataIndex: 'betaTarget', key: 'betaTarget',
              render: (v: number) => (
                <span>
                  <span style={{ fontFamily: 'var(--mono)', fontWeight: 550 }}>{v.toFixed(2)}</span>
                  {Math.abs(v - data.referenceBeta) < 0.01 && (
                    <Tag color="green" style={{ marginLeft: 6, fontSize: 10 }}>规范</Tag>
                  )}
                </span>
              ),
            },
            {
              title: '实际 β', dataIndex: 'betaAchieved', key: 'betaAchieved',
              render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(2)}</span>,
            },
            {
              title: '梁高 (m)', dataIndex: 'girderHeight', key: 'girderHeight',
              render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(3)}</span>,
            },
            {
              title: '配筋率', dataIndex: 'rebarRatio', key: 'rebarRatio',
              render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{(v * 100).toFixed(2)}%</span>,
            },
            {
              title: '造价 (万元)', dataIndex: 'cost', key: 'cost',
              render: (v: number) => <span style={{ fontFamily: 'var(--mono)', fontWeight: 550 }}>{v.toFixed(1)}</span>,
            },
          ]}
        />
      </Card>

      {conclusion && (
        <Alert
          type="success"
          showIcon
          message="决策建议"
          description={<span style={{ fontSize: 12, lineHeight: 1.9 }}>{conclusion}</span>}
        />
      )}
    </div>
  )
}

export default ParetoChart
