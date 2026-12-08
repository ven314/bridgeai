import React from 'react'
import ReactECharts from 'echarts-for-react'
import {
  Card, Statistic, Row, Col, Alert, Divider, Table, Tag, Tooltip,
  InputNumber, Select, Space,
} from 'antd'
import { InfoCircleOutlined, EditOutlined } from '@ant-design/icons'
import type { StaticAnalysisData } from '@/types/bridge'

interface Props {
  results: StaticAnalysisData
  /** 手动调整横向分布参数时回调（触发重新计算） */
  onTransverseChange?: (patch: {
    girdersCount?: number | null
    girderSpacing?: number | null
    transverseMethod?: string
    transverseEtaMoment?: number | null
    transverseEtaShear?: number | null
  }) => void
}

const effectColumns = [
  { title: '位置', dataIndex: 'location', key: 'location', width: 110 },
  {
    title: '弯矩 M (kN·m)',
    dataIndex: 'moment',
    key: 'moment',
    render: (v: number) => (
      <span
        style={{
          fontFamily: 'var(--mono)',
          fontWeight: v > 0 ? 550 : 400,
          color: v > 0 ? 'var(--c-text)' : 'var(--c-text-3)',
        }}
      >
        {v.toFixed(1)}
      </span>
    ),
  },
  {
    title: '剪力 V (kN)',
    dataIndex: 'shear',
    key: 'shear',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(1)}</span>,
  },
  {
    title: '轴力 N (kN)',
    dataIndex: 'axial',
    key: 'axial',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(1)}</span>,
  },
]

const StaticAnalysisPanel: React.FC<Props> = ({ results, onTransverseChange }) => {
  const { deadLoad, liveLoad, temperature, summary, combination, transverseDistribution } = results
  const td = transverseDistribution

  // 横向分布的编辑状态
  const [editing, setEditing] = React.useState(false)
  const [editGirders, setEditGirders] = React.useState<number | null>(null)
  const [editSpacing, setEditSpacing] = React.useState<number | null>(null)
  const [editMethod, setEditMethod] = React.useState<string>('auto')
  const [editEtaM, setEditEtaM] = React.useState<number | null>(null)
  const [editEtaS, setEditEtaS] = React.useState<number | null>(null)

  // 设计值与标准值分开显示，避免口径混淆
  const designM = summary.designMomentSingle ?? summary.designMoment ?? summary.maxMoment
  const designV = summary.designShearSingle ?? summary.designShear ?? summary.maxShear
  const hasDesign = summary.designMoment !== undefined || summary.designMomentSingle !== undefined

  const combinationColumns = [
    { title: '位置', dataIndex: 'location', key: 'location', width: 110 },
    {
      title: '组合弯矩 M (kN·m)',
      dataIndex: 'moment',
      key: 'moment',
      render: (v: number) => (
        <span style={{ fontFamily: 'var(--mono)', fontWeight: 600 }}>{v.toFixed(1)}</span>
      ),
    },
    {
      title: '组合剪力 V (kN)',
      dataIndex: 'shear',
      key: 'shear',
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(1)}</span>,
    },
  ]

  // ── 荷载效应构成图 ──
  //
  // 把恒/活/温三种效应的弯矩与剪力并列显示，
  // 让人一眼看出哪个荷载主导。
  const loadEffectOption = React.useMemo(() => {
    const pick = (arr?: Array<{ moment: number; shear: number }>) => {
      if (!arr || !arr.length) return { m: 0, v: 0 }
      return {
        m: Math.max(...arr.map(x => Math.abs(x.moment))),
        v: Math.max(...arr.map(x => Math.abs(x.shear))),
      }
    }
    const dead = pick(deadLoad)
    const live = pick(liveLoad)
    const temp = pick(temperature)

    return {
      grid: { left: 68, right: 66, top: 34, bottom: 34 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: {
        top: 0,
        textStyle: { fontSize: 10.5 },
        itemGap: 14,
        data: ['弯矩 (kN·m)', '剪力 (kN)'],
      },
      xAxis: {
        type: 'category',
        data: ['恒载', '活载', '温度'],
        axisLabel: { fontSize: 11, color: '#5b6b7c' },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
        axisTick: { show: false },
      },
      yAxis: [
        {
          type: 'value',
          name: '弯矩',
          nameTextStyle: { fontSize: 9.5, color: '#8fa3b8' },
          axisLabel: { fontSize: 9, color: '#8fa3b8' },
          splitLine: { lineStyle: { color: '#f0f3f7' } },
        },
        {
          type: 'value',
          name: '剪力',
          nameTextStyle: { fontSize: 9.5, color: '#8fa3b8' },
          axisLabel: { fontSize: 9, color: '#8fa3b8' },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: '弯矩 (kN·m)',
          type: 'bar',
          data: [dead.m, live.m, temp.m],
          barWidth: '30%',
          itemStyle: {
            borderRadius: [3, 3, 0, 0],
            color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
              colorStops: [
                { offset: 0, color: '#4299e1' },
                { offset: 1, color: '#2b6cb0' },
              ] },
          },
          label: {
            show: true, position: 'top', fontSize: 9.5,
            formatter: (p: { value: number }) => p.value.toFixed(0),
            color: '#2b6cb0',
          },
        },
        {
          name: '剪力 (kN)',
          type: 'bar',
          yAxisIndex: 1,
          data: [dead.v, live.v, temp.v],
          barWidth: '30%',
          itemStyle: {
            borderRadius: [3, 3, 0, 0],
            color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
              colorStops: [
                { offset: 0, color: '#f6ad55' },
                { offset: 1, color: '#c05621' },
              ] },
          },
          label: {
            show: true, position: 'top', fontSize: 9.5,
            formatter: (p: { value: number }) => p.value.toFixed(0),
            color: '#c05621',
          },
        },
      ],
    }
  }, [deadLoad, liveLoad, temperature])

  // ── 横向分布柱状图 ──
  const transverseBarOption = React.useMemo(() => {
    if (!td || td.girderCount <= 1) return {}
    const coefs = td.coefficients
    const avg = 1 / coefs.length

    return {
      grid: { left: 52, right: 24, top: 30, bottom: 38 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (ps: Array<{ name: string; dataIndex: number }>) => {
          const i = ps[0]?.dataIndex ?? 0
          const c = coefs[i]
          return (
            `<b>${i + 1} 号梁</b><br/>` +
            `η = ${c.toFixed(4)}<br/>` +
            `相对均值 ${(c / avg * 100).toFixed(0)}%`
          )
        },
      },
      xAxis: {
        type: 'category',
        data: coefs.map((_, i) => `${i + 1}`),
        axisLabel: { fontSize: 10, color: '#5b6b7c' },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
        axisTick: { show: false },
        name: '梁号',
        nameLocation: 'middle',
        nameGap: 24,
        nameTextStyle: { fontSize: 10, color: '#8fa3b8' },
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          fontSize: 9, color: '#8fa3b8',
          formatter: (v: number) => v.toFixed(2),
        },
        splitLine: { lineStyle: { color: '#f0f3f7' } },
      },
      series: [
        {
          type: 'bar',
          data: coefs.map(c => ({
            value: c,
            itemStyle: {
              borderRadius: [3, 3, 0, 0],
              color: c === Math.max(...coefs)
                ? { type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
                    colorStops: [
                      { offset: 0, color: '#f6ad55' },
                      { offset: 1, color: '#c05621' },
                    ] }
                : { type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
                    colorStops: [
                      { offset: 0, color: '#90cdf4' },
                      { offset: 1, color: '#4299e1' },
                    ] },
            },
          })),
          barWidth: '56%',
          label: {
            show: true, position: 'top', fontSize: 9,
            formatter: (p: { value: number }) => p.value.toFixed(3),
            color: '#5b6b7c', fontFamily: 'monospace',
          },
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { type: 'dashed', color: '#a0aec0', width: 1.2 },
            label: {
              formatter: `均值 ${avg.toFixed(3)}`,
              fontSize: 9, color: '#718096', position: 'insideEndTop',
            },
            data: [{ yAxis: avg }],
          },
        },
      ],
    }
  }, [td])

  return (
    <div>
      {/* ── 可视化区 ── */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        {/* 荷载效应构成 */}
        <Col span={14}>
          <Card size="small" title="荷载效应构成">
            <ReactECharts
              option={loadEffectOption}
              style={{ height: 250 }}
              notMerge
              key={`le-${summary.maxMoment}`}
            />
            <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 4 }}>
              恒载、活载、温度三种效应分开显示，可见各荷载的贡献比例。
              承载力验算采用组合后的设计值。
            </div>
          </Card>
        </Col>

        {/* 横向分布 */}
        <Col span={10}>
          <Card
            size="small"
            title="荷载横向分布系数"
            extra={
              td && td.girderCount > 1 ? (
                <Tag color="purple" style={{ fontSize: 10 }}>
                  {td.method.replace(/（.*）/, '')}
                </Tag>
              ) : null
            }
          >
            {td && td.girderCount > 1 ? (
              <>
                <ReactECharts
                  option={transverseBarOption}
                  style={{ height: 250 }}
                  notMerge
                  key={`tv-${td.girderCount}-${td.maxCoefficient}`}
                />
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 4 }}>
                  控制梁（η 最大）为第 {td.maxGirderIndex} 片，
                  承担全桥活载的 <b>{(td.maxCoefficient * 100).toFixed(1)}%</b>，
                  是平均值 {(1 / td.girderCount * 100).toFixed(1)}% 的
                  <b style={{ color: 'var(--c-warning)' }}>
                    {' '}{(td.maxCoefficient / (1 / td.girderCount)).toFixed(2)} 倍
                  </b>。
                </div>
              </>
            ) : (
              <div style={{
                padding: '80px 0', textAlign: 'center',
                color: 'var(--c-text-3)', fontSize: 12,
              }}>
                整体截面（箱梁），无横向分配
              </div>
            )}
          </Card>
        </Col>
      </Row>

      {/* 标准值（各单项效应最大） */}
      <div style={{ marginBottom: 8, fontSize: 12, color: 'var(--c-text-3)' }}>
        标准值 · 各单项荷载效应
      </div>
      <Row gutter={12} style={{ marginBottom: 16 }}>
        <Col span={8}>
          <Card size="small" className="stat-accent-primary">
            <Statistic
              title="控制弯矩 Mmax（标准值）"
              value={summary.maxMoment}
              suffix="kN·m"
              precision={1}
              valueStyle={{ color: 'var(--c-text)', fontSize: 17, fontFamily: 'var(--mono)' }}
            />
          </Card>
        </Col>
        <Col span={8}>
          <Card size="small" className="stat-accent-warning">
            <Statistic
              title="控制剪力 Vmax（标准值）"
              value={summary.maxShear}
              suffix="kN"
              precision={1}
              valueStyle={{ color: 'var(--c-text)', fontSize: 17, fontFamily: 'var(--mono)' }}
            />
          </Card>
        </Col>
        <Col span={8}>
          <Card size="small">
            <Statistic
              title={
                <span>
                  等效力臂 M/V
                  <Tooltip title="弯矩与剪力之比，量纲为长度，反映控制截面的荷载分布特征，不是无量纲比值。">
                    <InfoCircleOutlined style={{ marginLeft: 5, color: 'var(--c-text-3)' }} />
                  </Tooltip>
                </span>
              }
              value={summary.maxShear > 0 ? summary.maxMoment / summary.maxShear : 0}
              suffix="m"
              precision={2}
              valueStyle={{ color: 'var(--c-text-2)', fontSize: 17, fontFamily: 'var(--mono)' }}
            />
          </Card>
        </Col>
      </Row>

      {/* 设计值（组合后，承载力验算采用） */}
      {hasDesign && (
        <>
          <div style={{ marginBottom: 8, fontSize: 12, color: 'var(--c-text-3)' }}>
            设计值 · 承载力验算采用（含分项系数与结构重要性系数）
          </div>
          <Row gutter={12} style={{ marginBottom: 20 }}>
            <Col span={12}>
              <Card size="small" style={{ borderColor: 'var(--c-primary)' }}>
                <Statistic
                  title="设计弯矩 Md"
                  value={designM}
                  suffix="kN·m"
                  precision={1}
                  valueStyle={{ color: 'var(--c-primary)', fontSize: 17, fontFamily: 'var(--mono)' }}
                />
              </Card>
            </Col>
            <Col span={12}>
              <Card size="small" style={{ borderColor: 'var(--c-primary)' }}>
                <Statistic
                  title="设计剪力 Vd"
                  value={designV}
                  suffix="kN"
                  precision={1}
                  valueStyle={{ color: 'var(--c-primary)', fontSize: 17, fontFamily: 'var(--mono)' }}
                />
              </Card>
            </Col>
          </Row>
        </>
      )}

      {/* 荷载横向分布 */}
      {transverseDistribution && transverseDistribution.girderCount > 1 && (
        <>
          <Divider orientation="left">
            <Tag color="purple">荷载横向分布</Tag>
          </Divider>
          <Card
            size="small"
            style={{ marginBottom: 16 }}
            title={
              <span>
                荷载横向分配
                {td?.manuallyOverridden && (
                  <Tag color="orange" style={{ marginLeft: 8, fontWeight: 400 }}>
                    手动指定
                  </Tag>
                )}
              </span>
            }
            extra={
              onTransverseChange && (
                <Space size={8}>
                  {editing ? (
                    <>
                      <button
                        type="button"
                        onClick={() => {
                          setEditing(false)
                          onTransverseChange({
                            girdersCount: editGirders,
                            girderSpacing: editSpacing,
                            transverseMethod: editMethod,
                            transverseEtaMoment: editEtaM,
                            transverseEtaShear: editEtaS,
                          })
                        }}
                        style={{
                          fontSize: 11, padding: '3px 10px', cursor: 'pointer',
                          background: 'var(--c-primary)', color: '#fff',
                          border: 'none', borderRadius: 4,
                        }}
                      >
                        应用并重算
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setEditing(false)
                          onTransverseChange({
                            girdersCount: null,
                            girderSpacing: null,
                            transverseMethod: 'auto',
                            transverseEtaMoment: null,
                            transverseEtaShear: null,
                          })
                        }}
                        style={{
                          fontSize: 11, padding: '3px 10px', cursor: 'pointer',
                          background: 'transparent', color: 'var(--c-text-2)',
                          border: '1px solid var(--c-border)', borderRadius: 4,
                        }}
                      >
                        恢复自动
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        setEditGirders(td?.girderCount ?? null)
                        setEditSpacing(td?.spacing ?? null)
                        setEditMethod('auto')
                        setEditEtaM(null)
                        setEditEtaS(null)
                        setEditing(true)
                      }}
                      style={{
                        fontSize: 11, padding: '3px 10px', cursor: 'pointer',
                        background: 'transparent', color: 'var(--c-text-2)',
                        border: '1px solid var(--c-border)', borderRadius: 4,
                      }}
                    >
                      <EditOutlined /> 调整
                    </button>
                  )}
                </Space>
              )
            }
          >
            {editing ? (
              <div>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 10 }}>
                  留空表示由程序自动计算。手动指定后将成为承载力验算的依据。
                </div>
                <Space size={16} wrap style={{ marginBottom: 12 }}>
                  <div>
                    <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 2 }}>
                      主梁片数
                    </div>
                    <InputNumber
                      size="small"
                      min={2}
                      max={20}
                      placeholder="自动"
                      value={editGirders}
                      onChange={v => setEditGirders(v as number | null)}
                      style={{ width: 90 }}
                    />
                  </div>
                  <div>
                    <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 2 }}>
                      梁间距 (m)
                    </div>
                    <InputNumber
                      size="small"
                      min={0.5}
                      max={10}
                      step={0.1}
                      placeholder="自动"
                      value={editSpacing}
                      onChange={v => setEditSpacing(v as number | null)}
                      style={{ width: 100 }}
                    />
                  </div>
                  <div>
                    <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 2 }}>
                      计算方法
                    </div>
                    <Select
                      size="small"
                      value={editMethod}
                      onChange={setEditMethod}
                      style={{ width: 150 }}
                      options={[
                        { value: 'auto', label: '自动（按规范推荐）' },
                        { value: 'lever', label: '杠杆原理法' },
                        { value: 'eccentric', label: '偏心压力法' },
                        { value: 'rigid', label: '刚接板梁法' },
                      ]}
                    />
                  </div>
                  <div>
                    <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 2 }}>
                      跨中 η
                    </div>
                    <InputNumber
                      size="small"
                      min={0}
                      max={1}
                      step={0.01}
                      placeholder={td?.computedEtaMoment?.toFixed(4) ?? '自动'}
                      value={editEtaM}
                      onChange={v => setEditEtaM(v as number | null)}
                      style={{ width: 110 }}
                    />
                  </div>
                  <div>
                    <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 2 }}>
                      支点 η
                    </div>
                    <InputNumber
                      size="small"
                      min={0}
                      max={1}
                      step={0.01}
                      placeholder={td?.computedEtaShear?.toFixed(4) ?? '自动'}
                      value={editEtaS}
                      onChange={v => setEditEtaS(v as number | null)}
                      style={{ width: 110 }}
                    />
                  </div>
                </Space>
              </div>
            ) : null}

            <Row gutter={16} style={{ marginBottom: 12 }}>
              <Col span={6}>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>计算方法</div>
                <div style={{ fontSize: 13, fontWeight: 500 }}>{transverseDistribution.method}</div>
              </Col>
              <Col span={6}>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>梁数与间距</div>
                <div style={{ fontFamily: 'var(--mono)', fontSize: 13 }}>
                  {transverseDistribution.girderCount} 片 / {transverseDistribution.spacing} m
                </div>
              </Col>
              <Col span={6}>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>跨中最大系数 η</div>
                <div style={{
                  fontFamily: 'var(--mono)', fontSize: 15, fontWeight: 600, color: 'var(--c-primary)',
                }}>
                  {transverseDistribution.maxCoefficient.toFixed(4)}
                </div>
                <div style={{ fontSize: 10, color: 'var(--c-text-3)' }}>
                  {transverseDistribution.manuallyOverridden &&
                   transverseDistribution.computedEtaMoment !== undefined ? (
                    <span style={{ color: 'var(--c-warning)' }}>
                      计算值 {transverseDistribution.computedEtaMoment.toFixed(4)}
                    </span>
                  ) : (
                    `第 ${transverseDistribution.maxGirderIndex} 片梁控制`
                  )}
                </div>
              </Col>
              <Col span={6}>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>支点最大系数（{transverseDistribution.supportMethod}）</div>
                <div style={{ fontFamily: 'var(--mono)', fontSize: 15, fontWeight: 600 }}>
                  {transverseDistribution.supportMaxCoefficient.toFixed(4)}
                </div>
                {transverseDistribution.manuallyOverridden &&
                 transverseDistribution.computedEtaShear !== undefined && (
                  <div style={{ fontSize: 10, color: 'var(--c-warning)' }}>
                    计算值 {transverseDistribution.computedEtaShear.toFixed(4)}
                  </div>
                )}
              </Col>
            </Row>

            <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 6 }}>
              各片梁分配系数（跨中）
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
              {transverseDistribution.coefficients.map((c, i) => (
                <div
                  key={i}
                  style={{
                    flex: '1 1 72px',
                    textAlign: 'center',
                    padding: '6px 4px',
                    borderRadius: 4,
                    background: c === transverseDistribution.maxCoefficient
                      ? 'var(--c-primary-bg)' : 'var(--c-surface-2)',
                    border: `1px solid ${c === transverseDistribution.maxCoefficient
                      ? 'var(--c-primary)' : 'var(--c-border)'}`,
                  }}
                >
                  <div style={{ fontSize: 10, color: 'var(--c-text-3)' }}>{i + 1} 号梁</div>
                  <div
                    style={{
                      fontFamily: 'var(--mono)',
                      fontSize: 13,
                      fontWeight: c === transverseDistribution.maxCoefficient ? 650 : 450,
                      color: c === transverseDistribution.maxCoefficient
                        ? 'var(--c-primary)' : 'var(--c-text)',
                    }}
                  >
                    {c.toFixed(4)}
                  </div>
                </div>
              ))}
            </div>

            <Alert
              type="info"
              showIcon
              style={{ fontSize: 11.5 }}
              message={transverseDistribution.note}
              description={
                <span style={{ fontSize: 11 }}>
                  承载力验算按「最不利梁」（η 最大者）进行，单片梁承担的活载为
                  全桥活载的 {transverseDistribution.maxCoefficient.toFixed(3)} 倍；
                  恒载与温度效应按 {transverseDistribution.girderCount} 片梁均分。
                </span>
              }
            />
          </Card>
        </>
      )}

      {/* 恒载 */}
      <Divider orientation="left">
        <Tag>恒载效应 DL</Tag>
      </Divider>
      <Table dataSource={deadLoad} columns={effectColumns} pagination={false} size="small" rowKey="location" />

      {/* 活载 */}
      <Divider orientation="left">
        <Tag>活载效应 LL（含冲击系数）</Tag>
      </Divider>
      <Table dataSource={liveLoad} columns={effectColumns} pagination={false} size="small" rowKey="location" />

      {/* 温度效应 */}
      <Divider orientation="left">
        <Tag>温度效应 TE</Tag>
      </Divider>
      <Table dataSource={temperature} columns={effectColumns} pagination={false} size="small" rowKey="location" />

      {/* 组合结果 */}
      {combination && combination.length > 0 && (
        <>
          <Divider orientation="left">
            <Tag color="blue">荷载组合 · 承载能力极限状态</Tag>
          </Divider>
          <Table
            dataSource={combination}
            columns={combinationColumns}
            pagination={false}
            size="small"
            rowKey="location"
          />
        </>
      )}

      <Alert
        style={{ marginTop: 16 }}
        message="荷载组合说明"
        description={
          <div style={{ fontSize: 12, lineHeight: 1.9 }}>
            <div>
              <b>承载能力极限状态</b>（承载力验算采用）：
              {summary.combinationNote || 'Sd = γ0 × (1.2×SG + 1.4×SQ + 1.4×ST)'}
            </div>
            <div>
              <b>正常使用极限状态</b>（裂缝、挠度验算采用）：S = SG + 0.7×SQ + 1.0×ST
            </div>
            <div style={{ marginTop: 6, color: 'var(--c-text-3)' }}>
              注：上方「标准值」为各单项荷载效应的最大值（未组合），
              「设计值」为组合并乘分项系数后的结果，两者口径不同，数值不可直接比较。
            </div>
          </div>
        }
        type="info"
        showIcon
      />
    </div>
  )
}

export default StaticAnalysisPanel
