import React, { useState, useEffect, useRef, useMemo } from 'react'
import { Slider, Button, Space, Typography, Card, Row, Col, Tag, Spin } from 'antd'
import { PlayCircleOutlined, PauseCircleOutlined, ReloadOutlined } from '@ant-design/icons'
import type { BridgeDesignParams, ConstructionSchedule } from '@/types/bridge'
import { constructionApi } from '@/services/api'
import { parseSpanLayout } from '@/utils/validation'

const { Text } = Typography

// 阶段配色（与设计系统一致）
const PHASE_COLORS: Record<string, string> = {
  foundation: '#8b5cf6',
  substructure: '#6366f1',
  superstructure: '#3b82f6',
  deck: '#10b981',
  finishing: '#f59e0b',
}

interface Props {
  params: BridgeDesignParams
}

/**
 * 施工仿真
 *
 * 进度由后端真实工期驱动：时间轴单位为「施工天数」，
 * 各工序的起止天数来自 /api/construction/schedule。
 * 播放时按每秒 = N 天推进，取代原来的固定百分比动画。
 */
const ConstructionSimulation: React.FC<Props> = ({ params }) => {
  const [schedule, setSchedule] = useState<ConstructionSchedule | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [day, setDay] = useState(0)          // 当前施工天数
  const [playing, setPlaying] = useState(true)
  const [speed, setSpeed] = useState(8)     // 每秒推进天数
  const timerRef = useRef<number | null>(null)

  const spans = useMemo(() => {
    const b = params.basicParams
    if (b.spanType === 'custom' && b.customSpans) {
      const s = parseSpanLayout(b.customSpans)
      if (s.length > 0) return s
    }
    const total = b.totalLength ?? 60
    if (b.spanType === 'multi' && (b.spanCount ?? 1) > 1) {
      return Array.from({ length: b.spanCount ?? 1 }, () => total / (b.spanCount ?? 1))
    }
    return [total]
  }, [params])

  const totalLength = spans.reduce((a, s) => a + s, 0)
  const totalDays = schedule?.totalDays ?? 0

  // 加载真实工期
  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    constructionApi
      .getSchedule(params)
      .then((data) => {
        if (!cancelled) {
          setSchedule(data)
          setDay(0)
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e?.message || '工期数据加载失败')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [params])

  // 播放：按天推进
  useEffect(() => {
    if (!playing || totalDays <= 0) return
    timerRef.current = window.setInterval(() => {
      setDay((d) => {
        const next = d + speed / 20  // 每 50ms 推进 speed/20 天
        return next >= totalDays ? 0 : next
      })
    }, 50)
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current)
    }
  }, [playing, speed, totalDays])

  // 当前所处阶段
  const currentPhase = useMemo(() => {
    if (!schedule) return null
    for (const p of schedule.phases) {
      if (day >= p.startDay && day <= p.endDay) return p
    }
    return schedule.phases[schedule.phases.length - 1] ?? null
  }, [schedule, day])

  const progress = totalDays > 0 ? (day / totalDays) * 100 : 0
  const phaseColor = currentPhase ? PHASE_COLORS[currentPhase.key] ?? 'var(--c-primary)' : 'var(--c-primary)'

  // 主梁施工完成比例（按上部结构阶段计算）
  const girderRatio = useMemo(() => {
    if (!schedule) return 0
    const sup = schedule.phases.find((p) => p.key === 'superstructure')
    if (!sup) return 0
    if (day < sup.startDay) return 0
    if (day > sup.endDay) return 1
    return (day - sup.startDay) / Math.max(sup.duration, 1)
  }, [schedule, day])

  // 下部结构是否完成
  const pierDone = useMemo(() => {
    if (!schedule) return false
    const sub = schedule.phases.find((p) => p.key === 'substructure')
    return sub ? day >= sub.endDay : false
  }, [schedule, day])

  const foundationDone = useMemo(() => {
    if (!schedule) return false
    const f = schedule.phases.find((p) => p.key === 'foundation')
    return f ? day >= f.endDay : false
  }, [schedule, day])

  const deckDone = useMemo(() => {
    if (!schedule) return false
    const d = schedule.phases.find((p) => p.key === 'deck')
    return d ? day >= d.endDay : false
  }, [schedule, day])

  // 梁段可视化
  const segments = useMemo(() => {
    const count = 40
    const segs: { x: number; built: boolean; isPier: boolean }[] = []
    for (let i = 0; i < count; i++) {
      const t = i / count
      const x = t * totalLength
      const built = t <= girderRatio
      let isPier = false
      let acc = 0
      for (let j = 0; j < spans.length - 1; j++) {
        acc += spans[j]
        if (Math.abs(x - acc) < totalLength / count) isPier = true
      }
      segs.push({ x, built, isPier })
    }
    return segs
  }, [girderRatio, totalLength, spans])

  if (loading) {
    return (
      <div style={{ textAlign: 'center', padding: '80px 0' }}>
        <Spin size="large" tip="正在计算施工工期…" />
      </div>
    )
  }

  if (error || !schedule) {
    return (
      <Card size="small">
        <Text type="danger">工期数据加载失败：{error}</Text>
        <div style={{ marginTop: 12 }}>
          <Button onClick={() => window.location.reload()}>重新加载</Button>
        </div>
      </Card>
    )
  }

  return (
    <div>
      {/* 施工方法（由后端根据参数推断） */}
      <Card size="small" style={{ marginBottom: 16 }}>
        <Row gutter={16} align="middle">
          <Col span={6}>
            <Text type="secondary" style={{ fontSize: 12 }}>施工方法</Text>
            <div style={{ fontSize: 15, fontWeight: 600, marginTop: 2 }}>
              {schedule.methodName}
            </div>
          </Col>
          <Col span={6}>
            <Text type="secondary" style={{ fontSize: 12 }}>总工期</Text>
            <div style={{ fontSize: 15, fontWeight: 600, fontFamily: 'var(--mono)', marginTop: 2 }}>
              {schedule.totalDays} 天
              <span style={{ fontSize: 11, color: 'var(--c-text-3)', marginLeft: 6 }}>
                ≈ {(schedule.totalDays / 30).toFixed(1)} 个月
              </span>
            </div>
          </Col>
          <Col span={6}>
            <Text type="secondary" style={{ fontSize: 12 }}>施工节段</Text>
            <div style={{ fontSize: 15, fontWeight: 600, fontFamily: 'var(--mono)', marginTop: 2 }}>
              {schedule.segmentCount} 段
              <span style={{ fontSize: 11, color: 'var(--c-text-3)', marginLeft: 6 }}>
                {schedule.segmentDays} 天/段
              </span>
            </div>
          </Col>
          <Col span={6}>
            <Text type="secondary" style={{ fontSize: 12 }}>桥梁规模</Text>
            <div style={{ fontSize: 15, fontWeight: 600, fontFamily: 'var(--mono)', marginTop: 2 }}>
              {totalLength.toFixed(0)} m / {spans.length} 跨
            </div>
          </Col>
        </Row>
      </Card>

      {/* 进度控制 */}
      <Card size="small" style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
          <Space>
            <Button
              type="primary"
              icon={playing ? <PauseCircleOutlined /> : <PlayCircleOutlined />}
              onClick={() => setPlaying(!playing)}
            >
              {playing ? '暂停' : '播放'}
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => setDay(0)}>
              重置
            </Button>
            <span style={{ fontSize: 11, color: 'var(--c-text-3)' }}>速度</span>
            <Slider
              value={speed}
              onChange={setSpeed}
              min={1}
              max={40}
              step={1}
              style={{ width: 100 }}
              tooltip={{ formatter: (v) => `${v} 天/秒` }}
            />
          </Space>
          <Tag color={phaseColor} style={{ fontSize: 13, padding: '3px 12px', borderColor: phaseColor }}>
            {currentPhase?.name ?? '—'}
          </Tag>
        </div>

        <Slider
          value={day}
          onChange={setDay}
          min={0}
          max={totalDays}
          step={1}
          tooltip={{ formatter: (v) => `第 ${v} 天` }}
        />

        {/* SVG 桥梁施工图 */}
        <div style={{ position: 'relative', width: '100%', height: 300, background: '#eef3f8', borderRadius: 4, overflow: 'hidden' }}>
          <svg width="100%" height="100%" viewBox="0 0 800 300" preserveAspectRatio="xMidYMid meet">
            <defs>
              <linearGradient id="cs-sky" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#dfeaf5" />
                <stop offset="70%" stopColor="#eef3f8" />
                <stop offset="100%" stopColor="#f7f9fb" />
              </linearGradient>
              <linearGradient id="cs-water" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#c9dcee" />
                <stop offset="100%" stopColor="#b6cde2" />
              </linearGradient>
              <linearGradient id="cs-pier" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#8d97a3" />
                <stop offset="45%" stopColor="#a9b2bd" />
                <stop offset="100%" stopColor="#7f8a96" />
              </linearGradient>
              <linearGradient id="cs-cap" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#b3bcc6" />
                <stop offset="100%" stopColor="#8d97a3" />
              </linearGradient>
              <linearGradient id="cs-girder" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#c2cad3" />
                <stop offset="100%" stopColor="#98a2ad" />
              </linearGradient>
              <linearGradient id="cs-deck" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#5a5f66" />
                <stop offset="100%" stopColor="#3f444a" />
              </linearGradient>
              <radialGradient id="cs-moon" cx="50%" cy="50%" r="50%">
                <stop offset="0%" stopColor="rgba(255, 205, 100, 0.45)" />
                <stop offset="100%" stopColor="rgba(255, 205, 100, 0)" />
              </radialGradient>
            </defs>

            {/* 背景天空 */}
            <rect x="0" y="0" width="800" height="300" fill="url(#cs-sky)" />

            {/* 远山剪影 */}
            <path d="M0 232 L90 196 L170 224 L260 190 L350 226 L440 200 L540 228 L630 198 L720 222 L800 204 L800 300 L0 300 Z"
              fill="#ccd8e4" opacity="0.85" />
            <path d="M0 244 L110 218 L220 240 L330 214 L450 242 L560 220 L680 244 L800 224 L800 300 L0 300 Z"
              fill="#bccadb" opacity="0.9" />

            {/* 太阳光晕 */}
            <circle cx="676" cy="58" r="34" fill="url(#cs-moon)" />
            <circle cx="676" cy="58" r="9" fill="#f6b73c" opacity="0.9" />

            {/* 水面 */}
            <rect x="0" y="230" width="800" height="70" fill="url(#cs-water)" />
            {[0, 1, 2, 3].map(i => (
              <line key={i} x1={140 + i * 130} y1={244 + (i % 2) * 12} x2={210 + i * 130} y2={244 + (i % 2) * 12}
                stroke="#9db7cf" strokeWidth={1.4} opacity={0.7} />
            ))}

            {/* 桥墩 */}
            {pierDone && spans.slice(0, -1).map((_span, i) => {
              const acc = spans.slice(0, i + 1).reduce((a, s) => a + s, 0)
              const px = (acc / totalLength) * 800
              return (
                <g key={`pier-${i}`}>
                  {/* 水中倒影 */}
                  <rect x={px - 8} y={230} width={16} height={26} fill="#a9bdd1" opacity="0.6" />
                  <rect x={px - 12} y={130} width={24} height={100} fill="url(#cs-pier)" />
                  <rect x={px - 20} y={120} width={40} height={12} rx={2} fill="url(#cs-cap)" />
                </g>
              )
            })}

            {/* 桥台 */}
            {foundationDone && (
              <>
                <rect x={0} y={130} width={20} height={100} fill="url(#cs-pier)" />
                <rect x={780} y={130} width={20} height={100} fill="url(#cs-pier)" />
              </>
            )}

            {/* 主梁段 */}
            {segments.map((seg, i) => {
              if (!seg.built) return null
              const px = (seg.x / totalLength) * 800
              const w = Math.max(6, 800 / segments.length)
              return (
                <rect
                  key={`seg-${i}`}
                  x={px}
                  y={100}
                  width={w}
                  height={30}
                  fill={seg.isPier ? '#8d97a3' : 'url(#cs-girder)'}
                  stroke="#6f7b87"
                  strokeWidth={1}
                />
              )
            })}

            {/* 悬臂施工：挂篮 */}
            {schedule.method === 'cantilever' && girderRatio > 0.05 && girderRatio < 0.98 && (
              <>
                <rect x={392} y={62} width={10} height={68} fill="#f0a12f" rx={1} />
                <circle cx={397} cy={58} r={3} fill="#ffd08a" opacity="0.9" />
                <text x={397} y={46} textAnchor="middle" fontSize="11" fill="#b97c10">
                  挂篮
                </text>
              </>
            )}

            {/* 顶推：千斤顶 */}
            {schedule.method === 'incremental' && girderRatio > 0.05 && girderRatio < 0.98 && (
              <>
                <rect x={758} y={110} width={16} height={20} fill="#d64545" rx={2} />
                <text x={766} y={142} textAnchor="middle" fontSize="10" fill="#c0392b">
                  顶推
                </text>
              </>
            )}

            {/* 支架现浇：脚手架 */}
            {schedule.method === 'cast_in_situ' && pierDone && girderRatio < 0.98 && (
              <>
                {[100, 200, 300, 400, 500, 600, 700].map((x) => (
                  <g key={`sc-${x}`} opacity="0.9">
                    <line x1={x} y1={130} x2={x} y2={230} stroke="#9aa7b4" strokeWidth={2} />
                    <line x1={x - 14} y1={162} x2={x + 14} y2={162} stroke="#9aa7b4" strokeWidth={1.5} />
                    <line x1={x - 14} y1={198} x2={x + 14} y2={198} stroke="#9aa7b4" strokeWidth={1.5} />
                  </g>
                ))}
              </>
            )}

            {/* 预制拼装：吊装 */}
            {schedule.method === 'precast' && girderRatio > 0.05 && girderRatio < 0.98 && (
              <text x={400} y={58} textAnchor="middle" fontSize="12" fill="#7c5cd6">
                吊装预制梁段
              </text>
            )}

            {/* 桥面系 */}
            {deckDone && <rect x={0} y={88} width={800} height={12} fill="url(#cs-deck)" />}

            {/* 完成 */}
            {day >= totalDays && totalDays > 0 && (
              <text x={400} y={40} textAnchor="middle" fontSize="16" fill="#1e9e50">
                施工完成 · 共 {totalDays} 天
              </text>
            )}
          </svg>
        </div>

        <Row justify="space-between" style={{ marginTop: 10 }}>
          <Text type="secondary" style={{ fontSize: 12 }}>
            第 <b style={{ fontFamily: 'var(--mono)', color: 'var(--c-text)' }}>{Math.round(day)}</b> / {totalDays} 天
          </Text>
          <Text strong style={{ fontFamily: 'var(--mono)' }}>
            {progress.toFixed(1)}%
          </Text>
        </Row>
      </Card>

      {/* 工序明细 */}
      <Card size="small" title="施工工序" style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', width: '100%', height: 32, borderRadius: 3, overflow: 'hidden', marginBottom: 12 }}>
          {schedule.phases.map((p) => {
            const width = ((p.endDay - p.startDay) / totalDays) * 100
            const active = currentPhase?.key === p.key
            return (
              <div
                key={p.key}
                title={`${p.name}：第 ${p.startDay}~${p.endDay} 天（${p.duration} 天）`}
                style={{
                  width: `${width}%`,
                  background: PHASE_COLORS[p.key] ?? 'var(--c-primary)',
                  opacity: active ? 1 : 0.45,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 10,
                  color: '#ffffff',
                  fontWeight: 600,
                  transition: 'opacity 0.2s',
                  borderRight: '1px solid var(--c-surface)',
                  overflow: 'hidden',
                  whiteSpace: 'nowrap',
                }}
              >
                {width > 8 ? p.name : ''}
              </div>
            )
          })}
        </div>

        {schedule.phases.map((p) => {
          const active = currentPhase?.key === p.key
          return (
            <Row
              key={p.key}
              align="middle"
              style={{
                padding: '7px 8px',
                borderRadius: 3,
                background: active ? 'var(--c-primary-bg)' : 'transparent',
                marginBottom: 2,
              }}
            >
              <Col span={3}>
                <div
                  style={{
                    width: 8,
                    height: 8,
                    borderRadius: 2,
                    background: PHASE_COLORS[p.key] ?? 'var(--c-primary)',
                    display: 'inline-block',
                    marginRight: 6,
                  }}
                />
                <span style={{ fontSize: 12, fontWeight: active ? 600 : 450, color: active ? 'var(--c-text)' : 'var(--c-text-2)' }}>
                  {p.name}
                </span>
              </Col>
              <Col span={5}>
                <span style={{ fontSize: 11, fontFamily: 'var(--mono)', color: 'var(--c-text-3)' }}>
                  第 {p.startDay}~{p.endDay} 天
                </span>
              </Col>
              <Col span={3}>
                <span style={{ fontSize: 11, fontFamily: 'var(--mono)', color: 'var(--c-text-3)' }}>
                  {p.duration} 天
                </span>
              </Col>
              <Col span={13}>
                <span style={{ fontSize: 11, color: 'var(--c-text-3)' }}>{p.description}</span>
              </Col>
            </Row>
          )
        })}
      </Card>

      {/* 施工提示 */}
      {schedule.notes.length > 0 && (
        <Card size="small" title="施工要点">
          {schedule.notes.map((n, i) => (
            <div
              key={i}
              style={{
                fontSize: 12,
                color: 'var(--c-text-2)',
                padding: '4px 0',
                borderBottom: i < schedule.notes.length - 1 ? '1px solid var(--c-border)' : 'none',
              }}
            >
              {n}
            </div>
          ))}
        </Card>
      )}
    </div>
  )
}

export default ConstructionSimulation
