import React, { useState } from 'react'
import ReactECharts from 'echarts-for-react'
import {
  Card, Row, Col, Table, Tag, Alert, Button, Space,
  Slider, InputNumber, Divider, Select,
} from 'antd'
import {
  SwapOutlined, TrophyOutlined, PlusOutlined, DeleteOutlined,
} from '@ant-design/icons'
import { advancedApi } from '@/services/api'
import type { BridgeDesignParams } from '@/types/bridge'

// ══════════════════════════════════════════════════════════════
// 类型
// ══════════════════════════════════════════════════════════════

interface SchemeResult {
  index: number
  name: string
  span: number
  width: number
  area: number
  bridgeType: string
  girderType: string
  girderHeight: number
  laneCount: number
  designMoment?: number
  designShear?: number
  deadLoad?: number
  sectionArea?: number
  girderCount?: number
  capacityPassed?: boolean
  maxRatio?: number
  rebarArea?: number
  rebarRatio?: number
  windPassed?: boolean
  seismicPassed?: boolean
  maxDisplacement?: number
  minBeta?: number
  reliabilityPassed?: boolean
  controllingCase?: string
  limitStates?: Array<{ name: string; beta: number; passed: boolean }>
  initialCost?: number
  totalPV?: number
  lifeCycleFactor?: number
  annualAnnuity?: number
  perM2Initial?: number
  feasible?: boolean
  constructionMethod?: string
  maxStageMoment?: number
  controlStage?: string
  stageCount?: number
  stageRatio?: number
  heightRatio?: number
  allPassed?: boolean
  scores?: Record<string, number>
  totalScore?: number
  rank?: number
  penalty?: string
}

interface CompareData {
  schemes: SchemeResult[]
  ranking: Array<{ rank: number; name: string; score: number }>
  best: Record<string, string>
  recommend: {
    recommended: string
    score: number
    summary: string
    dimensionNotes: string[]
    failedSchemes: string[]
  }
  weights: Record<string, number>
  weightLabels: Record<string, string>
  note: string
}

// 方案模板
interface SchemeDraft {
  name: string
  totalLength: number
  bridgeType: string
  girderType: string
  girderHeight: number
  laneCount: number
  deckWidth: number
}

const DEFAULT_SCHEMES: SchemeDraft[] = [
  { name: '方案A', totalLength: 30, bridgeType: 'SIMPLY_SUPPORTED', girderType: 'T_BEAM', girderHeight: 2.4, laneCount: 2, deckWidth: 12 },
  { name: '方案B', totalLength: 40, bridgeType: 'CONTINUOUS', girderType: 'BOX_SINGLE', girderHeight: 2.8, laneCount: 2, deckWidth: 12 },
  { name: '方案C', totalLength: 25, bridgeType: 'SIMPLY_SUPPORTED', girderType: 'T_BEAM', girderHeight: 2.0, laneCount: 2, deckWidth: 12 },
]

const BRIDGE_TYPES = [
  { value: 'SIMPLY_SUPPORTED', label: '简支梁桥' },
  { value: 'CONTINUOUS', label: '连续梁桥' },
  { value: 'RIGID_FRAME', label: '刚构桥' },
  { value: 'CABLE_STAYED', label: '斜拉桥' },
]

const GIRDER_TYPES = [
  { value: 'T_BEAM', label: 'T 梁' },
  { value: 'I_BEAM', label: '工字梁' },
  { value: 'BOX_SINGLE', label: '单箱单室' },
  { value: 'BOX_DOUBLE', label: '单箱双室' },
]

// ══════════════════════════════════════════════════════════════
// 主面板
// ══════════════════════════════════════════════════════════════

interface Props {
  baseParams: BridgeDesignParams
}

const SchemeComparePanel: React.FC<Props> = ({ baseParams }) => {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<CompareData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [drafts, setDrafts] = useState<SchemeDraft[]>(DEFAULT_SCHEMES)
  const [rebarMargin, setRebarMargin] = useState(1.2)
  const [weights, setWeights] = useState({
    economy: 40, safety: 30, constructability: 20, efficiency: 10,
  })

  const updateDraft = (idx: number, patch: Partial<SchemeDraft>) => {
    setDrafts(prev => prev.map((d, i) => i === idx ? { ...d, ...patch } : d))
  }

  const addScheme = () => {
    if (drafts.length >= 6) return
    setDrafts(prev => [
      ...prev,
      {
        name: `方案${String.fromCharCode(65 + prev.length)}`,
        totalLength: 30, bridgeType: 'SIMPLY_SUPPORTED',
        girderType: 'T_BEAM', girderHeight: 2.4, laneCount: 2, deckWidth: 12,
      },
    ])
  }

  const removeScheme = (idx: number) => {
    if (drafts.length <= 2) return
    setDrafts(prev => prev.filter((_, i) => i !== idx))
  }

  const run = async () => {
    setLoading(true)
    setError(null)
    try {
      const schemes = drafts.map(d => ({
        ...baseParams,
        projectInfo: { ...baseParams.projectInfo, projectName: d.name },
        basicParams: {
          ...baseParams.basicParams,
          totalLength: d.totalLength,
          spanType: 'single' as const,
          bridgeType: [d.bridgeType],
          girderType: d.girderType,
          girderHeight: d.girderHeight,
          girderHeightMode: 'manual' as const,
          laneCount: d.laneCount,
          deckWidth: d.deckWidth,
        },
      }))

      const total = Object.values(weights).reduce((a, b) => a + b, 0)
      const normWeights = total > 0
        ? {
            economy: weights.economy / total,
            safety: weights.safety / total,
            constructability: weights.constructability / total,
            efficiency: weights.efficiency / total,
          }
        : undefined

      const res = await advancedApi.compareSchemes(schemes, normWeights, rebarMargin)
      setData(res as unknown as CompareData)
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      setError(err?.response?.data?.detail || err?.message || '对比失败')
    } finally {
      setLoading(false)
    }
  }

  // ── 雷达图 ──
  const radarOption = data ? {
    tooltip: {},
    legend: {
      data: data.schemes.map(s => s.name),
      top: 0,
      textStyle: { fontSize: 11 },
    },
    radar: {
      indicator: Object.entries(data.weightLabels).map(([, label]) => ({
        name: label,
        max: 100,
      })),
      radius: '62%',
      center: ['50%', '56%'],
      axisName: { fontSize: 11, color: '#5b6b7c' },
      splitLine: { lineStyle: { color: '#eef1f5' } },
      splitArea: { areaStyle: { color: ['#fbfcfe', '#f7f9fc'] } },
    },
    series: [{
      type: 'radar',
      symbolSize: 5,
      data: data.schemes.map((s, i) => ({
        name: s.name,
        value: [
          s.scores?.economy ?? 0,
          s.scores?.safety ?? 0,
          s.scores?.constructability ?? 0,
          s.scores?.efficiency ?? 0,
        ],
        lineStyle: { width: 2 },
        areaStyle: { opacity: 0.12 },
        itemStyle: {
          color: ['#2b6cb0', '#2f855a', '#c05621', '#805ad5', '#b7791f', '#319795'][i % 6],
        },
      })),
    }],
  } : null

  // ── 对比表列 ──
  type Row = Record<string, string | number>
  const columns: Array<Record<string, unknown>> = [
    {
      title: '指标',
      dataIndex: 'label',
      key: 'label',
      width: 150,
      fixed: 'left',
      render: (v: string, r: Row) => (
        <span style={{ fontSize: 11.5 }}>
          {v}
          {r.unit && <span style={{ color: 'var(--c-text-3)' }}> ({r.unit})</span>}
        </span>
      ),
    },
    ...(data?.schemes ?? []).map((s, i) => ({
      title: (
        <div style={{ textAlign: 'center' }}>
          <div style={{ fontSize: 11.5 }}>{s.name}</div>
          {s.rank === 1 && (
            <Tag color="gold" style={{ fontSize: 9, marginTop: 2 }}>
              <TrophyOutlined /> 第一
            </Tag>
          )}
        </div>
      ),
      dataIndex: `s${i}`,
      key: `s${i}`,
      width: 140,
      render: (_: unknown, r: Row) => {
        const val = r[`s${i}`]
        const best = r[`best_${r.label}`]
        const isBest = best !== undefined && String(val) === String(best)
        return (
          <span style={{
            fontFamily: 'var(--mono)',
            fontSize: 11.5,
            color: isBest ? 'var(--c-success)' : 'var(--c-text)',
            fontWeight: isBest ? 600 : 450,
          }}>
            {String(val)}
          </span>
        )
      },
    })),
  ]

  // ── 构造表格数据 ──
  const tableData = React.useMemo(() => {
    if (!data) return []
    const s = data.schemes

    const row = (
      label: string,
      unit: string,
      getter: (x: SchemeResult) => string,
      bestIdx?: number,
    ) => {
      const r: Record<string, string | number> = { key: label, label, unit }
      s.forEach((sc, i) => {
        r[`s${i}`] = getter(sc)
      })
      if (bestIdx !== undefined && bestIdx >= 0) {
        r[`best_${label}`] = getter(s[bestIdx])
      }
      return r
    }

    const minIdx = (fn: (x: SchemeResult) => number) => {
      let best = -1, bestV = Infinity
      s.forEach((x, i) => {
        const v = fn(x)
        if (v < bestV) { bestV = v; best = i }
      })
      return best
    }

    const maxIdx = (fn: (x: SchemeResult) => number) => {
      let best = -1, bestV = -Infinity
      s.forEach((x, i) => {
        const v = fn(x)
        if (v > bestV) { bestV = v; best = i }
      })
      return best
    }

    return [
      {
        key: 'group1', label: '━━ 基本参数 ━━', unit: '',
        ...Object.fromEntries(s.map((_, i) => [`s${i}`, ''])),
      },
      row('跨径', 'm', x => x.span.toFixed(1)),
      row('梁高', 'm', x => x.girderHeight.toFixed(2)),
      row('高跨比', '', x => x.heightRatio?.toFixed(4) ?? '—',
          minIdx(x => x.heightRatio ?? 99)),

      {
        key: 'group2', label: '━━ 经济性 ━━', unit: '',
        ...Object.fromEntries(s.map((_, i) => [`s${i}`, ''])),
      },
      row('初始造价', '万元', x => (x.initialCost ?? 0).toFixed(1),
          minIdx(x => x.initialCost ?? Infinity)),
      row('全寿命总现值', '万元', x => (x.totalPV ?? 0).toFixed(1),
          minIdx(x => x.totalPV ?? Infinity)),
      row('成本系数', '倍', x => x.lifeCycleFactor?.toFixed(3) ?? '—',
          minIdx(x => x.lifeCycleFactor ?? 99)),
      row('综合评分（经济）', '分', x => x.scores?.economy?.toFixed(1) ?? '—',
          maxIdx(x => x.scores?.economy ?? -1)),

      {
        key: 'group3', label: '━━ 安全性 ━━', unit: '',
        ...Object.fromEntries(s.map((_, i) => [`s${i}`, ''])),
      },
      row('最小可靠指标 β', '', x => x.minBeta?.toFixed(2) ?? '—',
          maxIdx(x => x.minBeta ?? -1)),
      row('承载力利用率', '', x => x.maxRatio?.toFixed(3) ?? '—',
          minIdx(x => x.maxRatio ?? 99)),
      row('验算结论', '', x => x.allPassed ? '✓ 全部通过' : '✗ 有未通过项'),
      row('综合评分（安全）', '分', x => x.scores?.safety?.toFixed(1) ?? '—',
          maxIdx(x => x.scores?.safety ?? -1)),

      {
        key: 'group4', label: '━━ 施工性 ━━', unit: '',
        ...Object.fromEntries(s.map((_, i) => [`s${i}`, ''])),
      },
      row('施工方法', '', x => x.constructionMethod ?? '—'),
      row('施工阶段数', '个', x => String(x.stageCount ?? '—')),
      row('施工最大弯矩', 'kN·m', x => (x.maxStageMoment ?? 0).toFixed(0),
          minIdx(x => x.maxStageMoment ?? Infinity)),
      row('施工/成桥比', '倍', x => x.stageRatio?.toFixed(2) ?? '—',
          minIdx(x => x.stageRatio ?? 99)),

      {
        key: 'group5', label: '━━ 综合 ━━', unit: '',
        ...Object.fromEntries(s.map((_, i) => [`s${i}`, ''])),
      },
      row('综合总分', '分', x => x.totalScore?.toFixed(1) ?? '—',
          maxIdx(x => x.totalScore ?? -1)),
    ]
  }, [data])

  return (
    <div>
      {/* 方案配置 */}
      <Card
        size="small"
        title={<><SwapOutlined /> 方案配置</>}
        style={{ marginBottom: 16 }}
        extra={
          <Space>
            <Button
              size="small"
              icon={<PlusOutlined />}
              onClick={addScheme}
              disabled={drafts.length >= 6}
            >
              添加方案
            </Button>
            <Button type="primary" size="small" loading={loading} onClick={run}>
              开始对比
            </Button>
          </Space>
        }
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {drafts.map((d, i) => (
            <div
              key={i}
              style={{
                display: 'flex', gap: 10, alignItems: 'center',
                padding: '8px 10px',
                background: 'var(--c-surface-2)',
                borderRadius: 4,
              }}
            >
              <Tag color={['blue', 'green', 'orange', 'purple', 'gold', 'cyan'][i % 6]}>
                {d.name}
              </Tag>
              <InputNumber
                size="small" min={5} max={500} value={d.totalLength}
                onChange={v => updateDraft(i, { totalLength: v ?? 30 })}
                addonAfter="m" style={{ width: 110 }}
              />
              <Select
                size="small" value={d.bridgeType} style={{ width: 120 }}
                onChange={v => updateDraft(i, { bridgeType: v })}
                options={BRIDGE_TYPES}
              />
              <Select
                size="small" value={d.girderType} style={{ width: 110 }}
                onChange={v => updateDraft(i, { girderType: v })}
                options={GIRDER_TYPES}
              />
              <InputNumber
                size="small" min={0.5} max={15} step={0.1} value={d.girderHeight}
                onChange={v => updateDraft(i, { girderHeight: v ?? 2.4 })}
                addonAfter="m 梁高" style={{ width: 130 }}
              />
              <Button
                size="small" danger icon={<DeleteOutlined />}
                onClick={() => removeScheme(i)}
                disabled={drafts.length <= 2}
              />
            </div>
          ))}
        </div>

        <Divider style={{ margin: '14px 0 12px' }} />

        <Row gutter={20}>
          <Col span={10}>
            <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 4 }}>
              配筋余量系数：{rebarMargin.toFixed(1)} 倍
              <span style={{ marginLeft: 8, color: 'var(--c-text-3)' }}>
                （可靠度对配筋敏感，工程通常留 10~20% 余量）
              </span>
            </div>
            <Slider
              min={1.0} max={2.0} step={0.1}
              value={rebarMargin}
              onChange={setRebarMargin}
              marks={{ 1.0: '1.0', 1.2: '1.2', 1.5: '1.5', 2.0: '2.0' }}
            />
          </Col>
          <Col span={14}>
            <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 6 }}>
              评分权重（自动归一化）
            </div>
            <Space size={16}>
              {Object.entries(weights).map(([k, v]) => (
                <div key={k} style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 10.5, color: 'var(--c-text-3)' }}>
                    {{ economy: '经济性', safety: '安全性', constructability: '施工性', efficiency: '效率' }[k]}
                  </div>
                  <InputNumber
                    size="small" min={0} max={100} value={v}
                    onChange={nv => setWeights(prev => ({ ...prev, [k]: nv ?? 0 }))}
                    style={{ width: 62 }}
                  />
                </div>
              ))}
            </Space>
          </Col>
        </Row>
      </Card>

      {error && <Alert type="error" showIcon message="对比失败" description={error} style={{ marginBottom: 16 }} />}

      {loading && (
        <div className="analysis-loader" style={{ padding: '60px 0' }}>
          <div className="analysis-loader-bar" />
          <div className="analysis-loader-text">正在分析 {drafts.length} 个方案…</div>
          <div className="analysis-loader-sub">MULTI-SCHEME COMPARISON</div>
        </div>
      )}

      {!data && !loading && !error && (
        <Alert
          type="info"
          showIcon
          message="配置方案后点击「开始对比」"
          description={
            <span style={{ fontSize: 12, lineHeight: 1.9 }}>
              一次比较 2~6 个方案，自动完成静力、承载力、抗风、抗震、可靠度、
              全寿命成本、施工阶段的全部分析，给出并列对比与综合推荐。
            </span>
          }
        />
      )}

      {data && !loading && (
        <>
          {/* 推荐结论 */}
          <Alert
            type="success"
            showIcon
            style={{ marginBottom: 16 }}
            message={
              <span style={{ fontSize: 13, fontWeight: 600 }}>
                推荐方案：{data.recommend.recommended}（{data.recommend.score.toFixed(1)} 分）
              </span>
            }
            description={
              <div style={{ fontSize: 12, lineHeight: 1.9 }}>
                <div>{data.recommend.summary}</div>
                {data.recommend.dimensionNotes.map((n, i) => (
                  <div key={i} style={{ marginTop: 4, color: 'var(--c-text-2)' }}>· {n}</div>
                ))}
              </div>
            }
          />

          {/* 排名 */}
          <Row gutter={14} style={{ marginBottom: 16 }}>
            {data.ranking.map((r, i) => {
              const sc = data.schemes.find(s => s.name === r.name)
              return (
                <Col span={24 / Math.min(data.ranking.length, 4)} key={r.name}>
                  <Card
                    size="small"
                    className={i === 0 ? 'stat-accent-success' : undefined}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <div style={{
                        width: 26, height: 26, borderRadius: 13,
                        background: i === 0 ? 'var(--c-success)' : 'var(--c-surface-2)',
                        color: i === 0 ? '#fff' : 'var(--c-text-2)',
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        fontSize: 12, fontWeight: 600,
                      }}>
                        {r.rank}
                      </div>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{
                          fontSize: 12, fontWeight: 500,
                          overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                        }}>
                          {r.name}
                        </div>
                        <div style={{ fontSize: 10, color: 'var(--c-text-3)' }}>
                          {sc?.span}m · {sc?.constructionMethod}
                        </div>
                      </div>
                      <div style={{
                        fontFamily: 'var(--mono)', fontSize: 17, fontWeight: 650,
                        color: i === 0 ? 'var(--c-success)' : 'var(--c-text-2)',
                      }}>
                        {r.score.toFixed(0)}
                      </div>
                    </div>
                    {sc?.penalty && (
                      <div style={{ fontSize: 10, color: 'var(--c-danger)', marginTop: 4 }}>
                        ⚠ {sc.penalty}
                      </div>
                    )}
                  </Card>
                </Col>
              )
            })}
          </Row>

          {/* 雷达图 */}
          <Row gutter={16} style={{ marginBottom: 16 }}>
            <Col span={10}>
              <Card size="small" title="多维评分对比">
                <ReactECharts
                  option={radarOption ?? {}}
                  style={{ height: 320 }}
                  notMerge
                  key={`radar-${data.schemes.length}-${data.recommend.recommended}`}
                />
              </Card>
            </Col>
            <Col span={14}>
              <Card size="small" title="各维度最优方案">
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {Object.entries(data.best).map(([k, v]) => (
                    <div
                      key={k}
                      style={{
                        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                        padding: '8px 12px',
                        background: 'var(--c-surface-2)',
                        borderRadius: 4,
                      }}
                    >
                      <span style={{ fontSize: 12 }}>
                        {data.weightLabels[k]}
                        <span style={{ color: 'var(--c-text-3)', marginLeft: 6, fontSize: 10.5 }}>
                          （权重 {(data.weights[k] * 100).toFixed(0)}%）
                        </span>
                      </span>
                      <span style={{ fontSize: 12, fontWeight: 550, color: 'var(--c-primary)' }}>
                        {v}
                      </span>
                    </div>
                  ))}
                </div>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 12, lineHeight: 1.85 }}>
                  {data.note}
                </div>
              </Card>
            </Col>
          </Row>

          {/* 详细对比表 */}
          <Card size="small" title="详细指标对比" style={{ marginBottom: 16 }}>
            <Table
              dataSource={tableData}
              columns={columns}
              pagination={false}
              size="small"
              scroll={{ x: 'max-content' }}
              onRow={(r) => ({
                style: String(r.label).startsWith('━━')
                  ? { background: '#f7f9fc' }
                  : undefined,
              })}
            />
            <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 10 }}>
              绿色加粗为该行的最优值。
            </div>
          </Card>
        </>
      )}
    </div>
  )
}

export default SchemeComparePanel
