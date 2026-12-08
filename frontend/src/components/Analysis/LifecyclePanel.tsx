import React, { useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import { Card, Table, Row, Col, Alert, Statistic, Descriptions, Progress } from 'antd'
import { InfoCircleOutlined } from '@ant-design/icons'
import type { LifecycleData, LifecycleCostItem } from '@/types/reliability'

interface Props {
  results: LifecycleData
}

const periodLabel = (p: string, years: number) =>
  p === 'once' ? '一次性' : p === 'annual' ? '每年' : `每 ${years} 年`

const LifecyclePanel: React.FC<Props> = ({ results }) => {
  const { items, summary, basis, note, warning } = results

  // ── 费用构成图 ──
  //
  // 问题：各类费用量级差异巨大（初始造价 306 万，定期检查 0.9 万，差 340 倍）。
  // 用线性瀑布图时小额费用完全看不见，失去可视化意义。
  //
  // 解决：改用「横向条形 + 对数刻度」。
  // 对数刻度能让 0.3 万和 306 万同时清晰可见，
  // 而横条形便于阅读较长的费用名称。
  const waterfallOption = useMemo(() => {
    if (!items?.length) return null

    const valid = items.filter(it => it.presentValue > 0.001)
    if (!valid.length) return null

    // 按现值降序，便于阅读
    const sorted = [...valid].sort((a, b) => b.presentValue - a.presentValue)

    const colorOf = (name: string, i: number) => {
      if (name.includes('失效')) {
        return { type: 'linear', x: 0, y: 0, x2: 1, y2: 0,
          colorStops: [
            { offset: 0, color: '#c53030' },
            { offset: 1, color: '#fc8181' },
          ] }
      }
      if (i === 0) {
        return { type: 'linear', x: 0, y: 0, x2: 1, y2: 0,
          colorStops: [
            { offset: 0, color: '#2b6cb0' },
            { offset: 1, color: '#63b3ed' },
          ] }
      }
      return { type: 'linear', x: 0, y: 0, x2: 1, y2: 0,
        colorStops: [
          { offset: 0, color: '#2f855a' },
          { offset: 1, color: '#68d391' },
        ] }
    }

    return {
      grid: { left: 130, right: 130, top: 24, bottom: 40 },
      tooltip: {
        trigger: 'item',
        formatter: (p: { dataIndex: number }) => {
          const it = sorted[p.dataIndex]
          if (!it) return ''
          return (
            `<b>${it.name}</b><br/>` +
            `现值 ${it.presentValue.toFixed(2)} 万元<br/>` +
            `占比 ${it.share.toFixed(1)}%<br/>` +
            `单次 ${it.amount.toFixed(2)} 万元 × ${it.count} 次`
          )
        },
      },
      xAxis: {
        type: 'log',
        name: '现值（万元，对数刻度）',
        nameLocation: 'middle',
        nameGap: 26,
        nameTextStyle: { fontSize: 10, color: '#8fa3b8' },
        axisLabel: {
          fontSize: 9,
          color: '#8fa3b8',
          formatter: (v: number) => {
            if (v >= 1) return v.toFixed(0)
            if (v >= 0.1) return v.toFixed(1)
            return v.toFixed(2)
          },
        },
        splitLine: { lineStyle: { color: '#f0f3f7' } },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
      },
      yAxis: {
        type: 'category',
        data: sorted.map(it => it.name.replace('期望值', '')),
        axisLabel: { fontSize: 10.5, color: '#5b6b7c' },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'bar',
          data: sorted.map((it, i) => ({
            value: it.presentValue,
            itemStyle: { borderRadius: [0, 3, 3, 0], color: colorOf(it.name, i) },
          })),
          barWidth: '54%',
          label: {
            show: true,
            position: 'right',
            formatter: (p: { dataIndex: number }) => {
              const it = sorted[p.dataIndex]
              return `${it.presentValue.toFixed(it.presentValue >= 10 ? 0 : 2)} (${it.share.toFixed(1)}%)`
            },
            fontSize: 9.5,
            color: '#5b6b7c',
            fontFamily: 'monospace',
          },
        },
      ],
    }
  }, [items])

  // ── 费用构成饼图 ──
  //
  // 饼图只显示占比 > 1% 的项，其余归入「其他」，
  // 否则小额费用在饼图上变成看不见的细线。
  const pieOption = useMemo(() => {
    const valid = (items ?? []).filter(it => it.presentValue > 0.01)
    if (!valid.length) return null

    const major = valid.filter(it => it.share >= 1.0)
    const minor = valid.filter(it => it.share < 1.0)
    const minorSum = minor.reduce((s, it) => s + it.presentValue, 0)

    const data = [
      ...major.map(it => ({
        name: it.name.replace('期望值', ''),
        value: it.presentValue,
        share: it.share,
      })),
      ...(minorSum > 0.01
        ? [{
            name: `其他 ${minor.length} 项`,
            value: minorSum,
            share: minorSum / summary.totalPV * 100,
          }]
        : []),
    ]

    return {
      tooltip: {
        trigger: 'item',
        formatter: (p: { name: string; value: number; percent: number }) =>
          `<b>${p.name}</b><br/>${p.value.toFixed(1)} 万元（${p.percent.toFixed(1)}%）`,
      },
      legend: {
        orient: 'vertical',
        right: 4,
        top: 'center',
        textStyle: { fontSize: 9.5 },
        itemWidth: 9,
        itemHeight: 9,
        formatter: (name: string) => name.length > 10 ? name.slice(0, 9) + '…' : name,
      },
      series: [
        {
          type: 'pie',
          radius: ['44%', '70%'],
          center: ['36%', '50%'],
          avoidLabelOverlap: true,
          itemStyle: { borderColor: '#fff', borderWidth: 2 },
          label: { show: false },
          emphasis: {
            label: {
              show: true,
              fontSize: 11,
              fontWeight: 'bold',
              formatter: (p: { name: string; percent: number }) =>
                `${p.name}\n${p.percent.toFixed(1)}%`,
            },
          },
          data: data.map((d, i) => ({
            ...d,
            itemStyle: {
              color: ['#2b6cb0', '#ed8936', '#68d391', '#2f855a',
                      '#4299e1', '#c53030', '#718096'][i % 7],
            },
          })),
        },
      ],
    }
  }, [items, summary])

  const columns = [
    { title: '费用项', dataIndex: 'name', key: 'name', width: 130 },
    {
      title: '发生周期',
      dataIndex: 'period',
      key: 'period',
      width: 90,
      render: (_: string, r: LifecycleCostItem) => periodLabel(r.period, r.intervalYears),
    },
    {
      title: '单次金额（万元）',
      dataIndex: 'amount',
      key: 'amount',
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(1)}</span>,
    },
    {
      title: '次数',
      dataIndex: 'count',
      key: 'count',
      width: 70,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v}</span>,
    },
    {
      title: '现值（万元）',
      dataIndex: 'presentValue',
      key: 'presentValue',
      render: (v: number) => (
        <span style={{ fontFamily: 'var(--mono)', fontWeight: 550 }}>{v.toFixed(1)}</span>
      ),
    },
    {
      title: '占比',
      dataIndex: 'share',
      key: 'share',
      width: 130,
      render: (v: number) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <Progress
            percent={Math.min(100, v)}
            showInfo={false}
            size="small"
            style={{ flex: 1, margin: 0 }}
            strokeColor={v > 50 ? 'var(--c-primary)' : 'var(--c-text-3)'}
          />
          <span style={{ fontFamily: 'var(--mono)', fontSize: 11, width: 42, textAlign: 'right' }}>
            {v.toFixed(1)}%
          </span>
        </div>
      ),
    },
    {
      title: '说明',
      dataIndex: 'note',
      key: 'note',
      ellipsis: true,
      render: (v: string) => <span style={{ fontSize: 11, color: 'var(--c-text-3)' }}>{v}</span>,
    },
  ]

  return (
    <div>
      {warning && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 18 }}
          message="当前设计不可行，全寿命成本结果仅供参考"
          description={<span style={{ fontSize: 12, lineHeight: 1.9 }}>{warning}</span>}
        />
      )}

      <Alert
        type="info"
        showIcon
        icon={<InfoCircleOutlined />}
        style={{ marginBottom: 18 }}
        message="全生命周期成本（现值法）"
        description={
          <div style={{ fontSize: 12, lineHeight: 1.9 }}>
            把未来 {summary.designLife} 年内的建设、检查、养护、大修、拆除费用，
            以及<b>失效损失期望</b>，统一折算到当前时点，
            按社会折现率 <b>{(summary.discountRate * 100).toFixed(0)}%</b> 计算。
            <div style={{ color: 'var(--c-text-3)', marginTop: 4 }}>
              这是与只看「初始造价」的本质区别：安全水平在这里变成了可以用钱衡量的决策变量。
            </div>
          </div>
        }
      />

      {/* ── 可视化：瀑布图 + 饼图 ── */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={15}>
          <Card size="small" title="各项费用现值（对数刻度）">
            {waterfallOption ? (
              <>
                <ReactECharts
                  option={waterfallOption}
                  style={{ height: 320 }}
                  notMerge
                  key={`wf-${summary.totalPV}`}
                />
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 4 }}>
                  各类费用量级差异可达数百倍（初始造价 306 万 vs 定期检查 0.9 万），
                  故用<b>对数刻度</b>让小额费用同样可见。
                  <span style={{ color: '#2b6cb0' }}>蓝色</span>为初始建设，
                  <span style={{ color: '#2f855a' }}>绿色</span>为养护类，
                  <span style={{ color: '#c53030' }}>红色</span>为失效损失。
                </div>
              </>
            ) : null}
          </Card>
        </Col>
        <Col span={9}>
          <Card size="small" title="费用构成占比">
            {pieOption ? (
              <ReactECharts
                option={pieOption}
                style={{ height: 300 }}
                notMerge
                key={`pie-${summary.totalPV}`}
              />
            ) : null}
          </Card>
        </Col>
      </Row>

      {/* 关键指标 */}
      <Row gutter={14} style={{ marginBottom: 18 }}>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title="初始造价"
              value={summary.initialCost}
              suffix="万元"
              precision={0}
              valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" className="stat-accent-primary">
            <Statistic
              title="全生命周期总现值"
              value={summary.totalPV}
              suffix="万元"
              precision={0}
              valueStyle={{
                color: 'var(--c-primary)',
                fontFamily: 'var(--mono)',
                fontSize: 20,
              }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title="全寿命成本系数"
              value={summary.lifeCycleFactor}
              precision={2}
              suffix="倍"
              valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
            />
            <div style={{ fontSize: 10, color: 'var(--c-text-3)', marginTop: 2 }}>
              总现值 ÷ 初始造价
            </div>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic
              title="年等额成本"
              value={summary.annualAnnuity}
              suffix="万元/年"
              precision={0}
              valueStyle={{ fontFamily: 'var(--mono)', fontSize: 20 }}
            />
            <div style={{ fontSize: 10, color: 'var(--c-text-3)', marginTop: 2 }}>
              折算到每年的等价支出
            </div>
          </Card>
        </Col>
      </Row>

      {/* 明细 */}
      <Card size="small" title="费用构成明细" style={{ marginBottom: 16 }}>
        <Table<LifecycleCostItem>
          dataSource={items}
          columns={columns}
          pagination={false}
          size="small"
          rowKey="key"
          summary={() => (
            <Table.Summary.Row>
              <Table.Summary.Cell index={0} colSpan={4}>
                <b>合计</b>
              </Table.Summary.Cell>
              <Table.Summary.Cell index={4}>
                <b style={{ fontFamily: 'var(--mono)' }}>{summary.totalPV.toFixed(1)}</b>
              </Table.Summary.Cell>
              <Table.Summary.Cell index={5}>
                <b>100%</b>
              </Table.Summary.Cell>
              <Table.Summary.Cell index={6} />
            </Table.Summary.Row>
          )}
        />
      </Card>

      {/* 计算依据 */}
      {basis && (
        <Card size="small" title="计算依据" style={{ marginBottom: 16 }}>
          <Descriptions size="small" column={3}>
            <Descriptions.Item label="桥面面积">
              <span style={{ fontFamily: 'var(--mono)' }}>{basis.deckArea.toLocaleString()} m²</span>
            </Descriptions.Item>
            {basis.unitCost !== undefined && (
              <Descriptions.Item label="单位造价">
                <span style={{ fontFamily: 'var(--mono)' }}>{basis.unitCost} 万元/m²</span>
              </Descriptions.Item>
            )}
            <Descriptions.Item label="可靠指标">
              <span style={{ fontFamily: 'var(--mono)' }}>β = {basis.minBeta.toFixed(2)}</span>
            </Descriptions.Item>
            <Descriptions.Item label="年失效概率">
              <span style={{ fontFamily: 'var(--mono)' }}>
                {basis.annualFailureProb.toExponential(2)}
              </span>
            </Descriptions.Item>
            {summary.perM2Total !== null && summary.perM2Total !== undefined && (
              <Descriptions.Item label="单位面积总现值">
                <span style={{ fontFamily: 'var(--mono)' }}>{summary.perM2Total} 元/m²</span>
              </Descriptions.Item>
            )}
            <Descriptions.Item label="养护占比">
              <span style={{ fontFamily: 'var(--mono)' }}>{summary.maintenanceRatio.toFixed(1)}%</span>
            </Descriptions.Item>
          </Descriptions>
          {basis.materialOnlyCost !== undefined && (
            <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 8 }}>
              注：主梁材料费约 {basis.materialOnlyCost.toFixed(0)} 万元，
              仅含混凝土与钢筋；初始造价已按单位面积综合造价口径估算，
              覆盖上下部结构、基础与附属工程。
            </div>
          )}
          <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 8 }}>
            注：安全水平与造价通过「失效损失期望」联动。造价基准采用单位面积综合造价，
            覆盖上下部结构与附属工程；主梁材料费仅作参考。
          </div>
        </Card>
      )}

      <Alert
        type="warning"
        showIcon
        message="使用说明"
        description={
          <div style={{ fontSize: 11.5, lineHeight: 2 }}>
            <div>{note}</div>
            <div style={{ marginTop: 6 }}>
              <b>失效损失期望</b> = 年失效概率 × 失效后果（约为初始造价的 12 倍，含重建、赔偿与交通中断），
              该项把安全水平转化为经济量。若该项占比很小，说明可靠度已足够高，
              继续加大投入的边际收益有限。
            </div>
            <div style={{ marginTop: 6, color: 'var(--c-text-3)' }}>
              养护与检查费率依据《公路桥梁养护管理工作制度》常见水平设定，
              具体项目应按当地养护定额调整。
            </div>
          </div>
        }
      />
    </div>
  )
}

export default LifecyclePanel
