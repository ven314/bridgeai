import React, { useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import { Card, Table, Tag, Progress, Row, Col, Alert } from 'antd'
import { CheckCircleOutlined, CloseCircleOutlined, InfoCircleOutlined } from '@ant-design/icons'
import type { ReliabilityData, ReliabilityLimitState, ReliabilitySensitivity } from '@/types/reliability'

interface Props {
  results: ReliabilityData
}

/** 把失效概率变成人能读懂的表达 */
function pfToText(pf: number): string {
  if (pf <= 0) return '＜1e-16（可忽略）'
  if (pf < 1e-6) return `${pf.toExponential(1)}（约 ${Math.round(1 / pf).toLocaleString()} 年一遇）`
  if (pf < 1e-3) return `${pf.toExponential(2)}（约 ${Math.round(1 / pf).toLocaleString()} 年一遇）`
  return `${(pf * 100).toFixed(3)}%（约 ${Math.round(1 / pf)} 年一遇）`
}

const rankColor = (beta: number, target: number) => {
  if (beta >= target + 1.0) return 'var(--c-success)'
  if (beta >= target) return 'var(--c-success)'
  if (beta >= target - 0.5) return 'var(--c-warning)'
  return 'var(--c-danger)'
}

const ReliabilityPanel: React.FC<Props> = ({ results }) => {
  const { limitStates, summary, variables, method } = results

  // ── β 量程尺 ──
  //
  // 把各极限状态的 β 值标在同一根尺上，让「离目标多近」一眼可见。
  //
  // 关键处理：不同极限状态的 β 量级可能差 10 倍
  // （实测抗弯 4.25，抗剪 39.20）。若用统一线性刻度，
  // 低 β 的点会全部挤在左端，失去分辨力。
  // 因此：β > 8 的视为「远超要求」，单独标记为高值，
  // 刻度上限取 min(max(β_控制, 6), 10)，超出的点用箭头+数值标注。
  const betaGaugeOption = useMemo(() => {
    if (!limitStates?.length) return null

    const betas = limitStates.map(ls => ls.beta)
    const targets = Array.from(new Set(limitStates.map(ls => ls.betaTarget)))

    // 控制指标以「接近目标」的为主，故刻度上限按非极端值确定
    const moderate = betas.filter(b => b <= 8)
    const axisMax = Math.max(
      Math.ceil(Math.max(...(moderate.length ? moderate : betas), ...targets, 5)),
      6,
    )

    // 超出刻度的点夹到轴端，但标签保留真实值
    const clamp = (b: number) => Math.min(b, axisMax)

    return {
      grid: { left: 96, right: 74, top: 34, bottom: 46 },
      tooltip: {
        trigger: 'item',
        formatter: (p: { data: { name: string; beta: number; pf: number; target: number; clamped: boolean } }) => {
          const d = p.data
          return (
            `<b>${d.name}</b><br/>` +
            `β = ${d.beta.toFixed(3)}<br/>` +
            `目标 β = ${d.target}<br/>` +
            `P_f = ${d.pf <= 0 ? '<1e-16' : d.pf.toExponential(2)}` +
            (d.clamped ? '<br/><span style="color:#c05621">超出刻度范围，箭头指示</span>' : '')
          )
        },
      },
      xAxis: {
        type: 'value',
        name: '可靠指标 β',
        nameLocation: 'middle',
        nameGap: 26,
        min: 0,
        max: axisMax,
        axisLabel: { fontSize: 10, color: '#5b6b7c' },
        splitLine: { lineStyle: { color: '#f0f3f7' } },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
      },
      yAxis: {
        type: 'category',
        data: limitStates.map(ls => ls.name),
        axisLabel: { fontSize: 10.5, color: '#5b6b7c' },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'scatter',
          symbolSize: 16,
          data: limitStates.map(ls => ({
            name: ls.name,
            value: [clamp(ls.beta), ls.name],
            beta: ls.beta,
            pf: ls.pf,
            target: ls.betaTarget,
            clamped: ls.beta > axisMax,
            itemStyle: {
              color: ls.passed
                ? (ls.beta >= ls.betaTarget + 1.0 ? '#2f855a' : '#48bb78')
                : '#e53e3e',
              borderColor: '#fff',
              borderWidth: 2,
              shadowBlur: 6,
              shadowColor: ls.passed
                ? 'rgba(72,187,120,0.4)'
                : 'rgba(229,62,62,0.4)',
            },
          })),
          label: {
            show: true,
            position: 'right',
            formatter: (p: { data: { beta: number; clamped: boolean } }) => (
              p.data.clamped
                ? `${p.data.beta.toFixed(1)} →`
                : p.data.beta.toFixed(2)
            ),
            fontSize: 10,
            color: '#2d3748',
            fontFamily: 'monospace',
            fontWeight: 600,
          },
          markLine: {
            silent: true,
            symbol: ['none', 'none'],
            lineStyle: { type: 'dashed', color: '#c05621', width: 1.3 },
            label: {
              formatter: (p: { value: number }) => `目标 ${p.value}`,
              fontSize: 9,
              color: '#c05621',
              position: 'end',
            },
            data: targets.map(t => ({ xAxis: t })),
          },
        },
      ],
    }
  }, [limitStates])

  // ── 灵敏度条形图 ──
  const sensBarOption = useMemo(() => {
    const ctrl = limitStates?.find(ls => ls.name === summary?.controllingCase) ?? limitStates?.[0]
    const sens = ctrl?.sensitivity ?? []
    if (!sens.length) return null

    return {
      grid: { left: 110, right: 70, top: 20, bottom: 30 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (ps: Array<{ name: string; value: number; dataIndex: number }>) => {
          const it = sens[ps[0]?.dataIndex ?? 0]
          return (
            `<b>${it.label}</b><br/>` +
            `灵敏度 α = ${it.alpha > 0 ? '+' : ''}${it.alpha.toFixed(4)}<br/>` +
            `|α| = ${Math.abs(it.alpha).toFixed(4)}<br/>` +
            `<span style="color:#718096">${it.alpha > 0 ? '增大会降低可靠度' : '增大会提高可靠度'}</span>`
          )
        },
      },
      xAxis: {
        type: 'value',
        min: -1,
        max: 1,
        axisLabel: { fontSize: 9, color: '#8fa3b8' },
        splitLine: { lineStyle: { color: '#f0f3f7' } },
      },
      yAxis: {
        type: 'category',
        data: sens.map(s => s.label),
        axisLabel: { fontSize: 10.5, color: '#5b6b7c' },
        axisLine: { lineStyle: { color: '#c9d1dc' } },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'bar',
          data: sens.map(s => ({
            value: s.alpha,
            itemStyle: {
              borderRadius: s.alpha > 0 ? [0, 3, 3, 0] : [3, 0, 0, 3],
              color: s.alpha > 0
                ? { type: 'linear', x: 0, y: 0, x2: 1, y2: 0,
                    colorStops: [
                      { offset: 0, color: '#fc8181' },
                      { offset: 1, color: '#e53e3e' },
                    ] }
                : { type: 'linear', x: 0, y: 0, x2: 1, y2: 0,
                    colorStops: [
                      { offset: 0, color: '#4299e1' },
                      { offset: 1, color: '#2b6cb0' },
                    ] },
            },
          })),
          barWidth: '54%',
          label: {
            show: true,
            position: (p: { value: number }) => p.value > 0 ? 'right' : 'left',
            formatter: (p: { value: number }) =>
              `${p.value > 0 ? '+' : ''}${p.value.toFixed(3)}`,
            fontSize: 9.5,
            color: '#5b6b7c',
            fontFamily: 'monospace',
          },
        },
      ],
    }
  }, [limitStates, summary])

  const sensColumns = [
    {
      title: '参数',
      dataIndex: 'label',
      key: 'label',
      width: 140,
    },
    {
      title: '灵敏度 α',
      dataIndex: 'alpha',
      key: 'alpha',
      render: (v: number) => (
        <span
          style={{
            fontFamily: 'var(--mono)',
            color: v > 0 ? 'var(--c-danger)' : 'var(--c-primary)',
            fontWeight: 550,
          }}
        >
          {v > 0 ? '+' : ''}{v.toFixed(3)}
        </span>
      ),
    },
    {
      title: '影响程度',
      key: 'bar',
      render: (_: unknown, row: ReliabilitySensitivity) => (
        <Progress
          percent={Math.round(row.absAlpha * 100)}
          showInfo={false}
          size="small"
          strokeColor={row.absAlpha > 0.4 ? 'var(--c-danger)' : 'var(--c-primary)'}
        />
      ),
    },
  ]

  return (
    <div>
      <Alert
        type={summary.allPassed ? 'success' : 'warning'}
        showIcon
        style={{ marginBottom: 18 }}
        message={
          summary.allPassed
            ? `可靠度满足目标要求（最小 β = ${summary.minBeta.toFixed(2)}）`
            : `可靠度不足（最小 β = ${summary.minBeta.toFixed(2)}，控制工况：${summary.controllingCase}）`
        }
        description={
          <div style={{ fontSize: 12, lineHeight: 1.9 }}>
            采用 <b>{method}</b> 计算。可靠度分析给出<b>失效概率</b>而非确定性安全系数，
            并识别最需要控制的设计参数。
            <div style={{ color: 'var(--c-text-3)', marginTop: 4 }}>
              随机变量已计入材料强度离散、尺寸施工偏差、荷载变异性与计算模式不定性。
              目标可靠指标依据 JTG 2120-2020（安全等级 {summary.safetyGrade} 级）。
            </div>
          </div>
        }
      />

      {/* ── 可视化：β 量程尺 + 灵敏度 ── */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={14}>
          <Card size="small" title="可靠指标分布">
            {betaGaugeOption ? (
              <>
                <ReactECharts
                  option={betaGaugeOption}
                  style={{ height: Math.max(200, limitStates.length * 44 + 70) }}
                  notMerge
                  key={`beta-${summary.minBeta}`}
                />
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 4 }}>
                  橙色虚线为目标可靠指标。圆点越靠右越安全，
                  红色表示未达到目标。
                </div>
              </>
            ) : null}
          </Card>
        </Col>
        <Col span={10}>
          <Card
            size="small"
            title={`参数灵敏度（${summary.controllingCase}）`}
          >
            {sensBarOption ? (
              <>
                <ReactECharts
                  option={sensBarOption}
                  style={{ height: Math.max(200, (limitStates[0]?.sensitivity?.length ?? 5) * 34 + 50) }}
                  notMerge
                  key={`sens-${summary.minBeta}`}
                />
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 4 }}>
                  <span style={{ color: '#c53030' }}>红色</span>：增大该参数降低可靠度（如荷载）；
                  <span style={{ color: '#2b6cb0' }}> 蓝色</span>：增大有利（如材料强度）。
                </div>
              </>
            ) : null}
          </Card>
        </Col>
      </Row>

      {/* 各极限状态 */}
      {limitStates.map((ls: ReliabilityLimitState) => {
        const color = rankColor(ls.beta, ls.betaTarget)
        // β ≤ 0 表示均值点（确定性设计）已在失效域内
        const infeasible = ls.beta <= 0
        return (
          <Card
            key={ls.key}
            size="small"
            style={{
              marginBottom: 14,
              borderColor: infeasible ? 'var(--c-danger)' : undefined,
            }}
            title={
              <span>
                {ls.name}
                <Tag
                  color={ls.kind === 'ultimate' ? 'blue' : 'default'}
                  style={{ marginLeft: 8, fontWeight: 400 }}
                >
                  {ls.kind === 'ultimate' ? '承载能力' : '正常使用'}
                </Tag>
                {infeasible && (
                  <Tag color="error" style={{ marginLeft: 6 }}>
                    确定性设计已超限
                  </Tag>
                )}
              </span>
            }
            extra={
              ls.passed
                ? <Tag icon={<CheckCircleOutlined />} color="success">满足</Tag>
                : <Tag icon={<CloseCircleOutlined />} color="error">不足</Tag>
            }
          >
            {infeasible && (
              <Alert
                type="error"
                showIcon
                style={{ marginBottom: 10 }}
                message="该极限状态的确定性设计与规范要求不符"
                description={
                  <span style={{ fontSize: 11.5 }}>
                    β ≤ 0 表示按均值参数计算时功能函数已为负，
                    即当前截面或配筋本身不满足该项验算。
                    此时失效概率与可靠指标失去统计意义，
                    应先调整设计参数使其满足规范，再看可靠度指标。
                  </span>
                }
              />
            )}
            <Row gutter={14} style={{ marginBottom: 10 }}>
              <Col span={6}>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 2 }}>
                  可靠指标 β
                </div>
                <div style={{ fontFamily: 'var(--mono)', fontSize: 24, fontWeight: 600, color }}>
                  {ls.beta.toFixed(2)}
                </div>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)' }}>
                  目标 {ls.betaTarget}
                </div>
              </Col>
              <Col span={6}>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 2 }}>
                  失效概率 Pf
                </div>
                <div style={{ fontFamily: 'var(--mono)', fontSize: 15, fontWeight: 550 }}>
                  {ls.pf > 0 ? ls.pf.toExponential(2) : '＜1e-16'}
                </div>
                <div style={{ fontSize: 10, color: 'var(--c-text-3)', marginTop: 2 }}>
                  {pfToText(ls.pf)}
                </div>
              </Col>
              <Col span={6}>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 2 }}>
                  安全裕度
                </div>
                <div
                  style={{
                    fontFamily: 'var(--mono)',
                    fontSize: 20,
                    fontWeight: 600,
                    color: ls.margin >= 0 ? 'var(--c-success)' : 'var(--c-danger)',
                  }}
                >
                  {ls.margin >= 0 ? '+' : ''}{ls.margin.toFixed(2)}
                </div>
              </Col>
              <Col span={6}>
                <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginBottom: 2 }}>
                  计算状态
                </div>
                <div style={{ fontSize: 13 }}>
                  {ls.converged
                    ? <Tag color="green">已收敛</Tag>
                    : <Tag color="orange">迭代 {ls.iterations} 次</Tag>}
                </div>
                {!ls.verification.consistent && (
                  <div style={{ fontSize: 10, color: 'var(--c-warning)', marginTop: 2 }}>
                    设计点复核偏差较大
                  </div>
                )}
              </Col>
            </Row>

            {/* 灵敏度 */}
            <div
              style={{
                fontSize: 11,
                color: 'var(--c-text-3)',
                margin: '10px 0 6px',
                fontWeight: 500,
              }}
            >
              参数灵敏度（|α| 越大越关键，负号表示参数增大有利）
            </div>
            <Table<ReliabilitySensitivity>
              dataSource={ls.sensitivity.slice(0, 5)}
              columns={sensColumns}
              pagination={false}
              size="small"
              rowKey="name"
            />
          </Card>
        )
      })}

      {/* 随机变量表 */}
      {variables && variables.length > 0 && (
        <Card size="small" title="随机变量模型" style={{ marginBottom: 14 }}>
          <Table
            dataSource={variables}
            pagination={false}
            size="small"
            rowKey="name"
            columns={[
              { title: '参数', dataIndex: 'label', key: 'label' },
              {
                title: '均值',
                dataIndex: 'mean',
                key: 'mean',
                render: (v: number, r) => (
                  <span style={{ fontFamily: 'var(--mono)' }}>
                    {v.toFixed(2)} {r.unit}
                  </span>
                ),
              },
              {
                title: '变异系数',
                dataIndex: 'cov',
                key: 'cov',
                render: (v: number) => (
                  <span style={{ fontFamily: 'var(--mono)' }}>{(v * 100).toFixed(1)}%</span>
                ),
              },
              {
                title: '分布类型',
                dataIndex: 'dist',
                key: 'dist',
                render: (v: string) =>
                  ({ normal: '正态', lognormal: '对数正态', gumbel: '极值 I 型' }[v] ?? v),
              },
            ]}
          />
        </Card>
      )}

      <Alert
        type="info"
        showIcon
        icon={<InfoCircleOutlined />}
        message="如何理解这些结果"
        description={
          <div style={{ fontSize: 11.5, lineHeight: 2 }}>
            <div>
              <b>β 与 Pf</b>：β 是可靠指标，Pf = Φ(−β) 是失效概率。β 每增加 1，失效概率约降为原来的 1/10。
            </div>
            <div>
              <b>目标值</b>：GB 50153 与 JTG 2120 规定承载能力极限状态下
              一级安全等级延性破坏 β≥4.2、二级 3.7、三级 3.2。
            </div>
            <div>
              <b>灵敏度 α</b>：功能函数对各变量最敏感方向的投影。
              |α| 接近 1 表示该参数几乎独自控制失效；负值表示该参数增大会提高可靠度。
            </div>
            <div style={{ color: 'var(--c-text-3)', marginTop: 4 }}>
              注：本分析基于解析极限状态函数，用于概念设计阶段的相对比较，
              不能替代基于真实材料试验与荷载实测的详细可靠度评估。
            </div>
          </div>
        }
      />
    </div>
  )
}

export default ReliabilityPanel
