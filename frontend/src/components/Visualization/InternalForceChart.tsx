import React, { useMemo } from 'react'
import ReactECharts from 'echarts-for-react'
import * as echarts from 'echarts'
import type { BridgeDesignParams } from '@/types/bridge'
import { parseSpanLayout } from '@/utils/validation'

interface Props {
  params: BridgeDesignParams
  height?: number
}

/**
 * 内力图：计算简支梁/连续梁的弯矩和剪力包络图
 * 使用简化均布荷载计算
 */
const InternalForceChart: React.FC<Props> = ({ params, height = 380 }) => {
  const { spans, points, moment, shear } = useMemo(() => {
    const b = params.basicParams
    // 跨径布置
    let spans: number[]
    if (b.spanType === 'custom' && b.customSpans) {
      spans = parseSpanLayout(b.customSpans)
    } else if (b.spanType === 'multi' && (b.spanCount ?? 1) > 1) {
      const total = b.totalLength ?? 50
      spans = Array.from({ length: b.spanCount ?? 1 }, () => total / (b.spanCount ?? 1))
    } else {
      spans = [b.totalLength ?? 50]
    }

    const totalL = spans.reduce((a, s) => a + s, 0)
    const n = 120
    const points: number[] = []
    const moment: number[] = []
    const shear: number[] = []

    // 简化：每跨按简支梁计算弯矩和剪力
    const q = 100 + 10.5 // 恒载 + 活载 (kN/m)

    for (let i = 0; i <= n; i++) {
      const x = (totalL * i) / n
      points.push(Number(x.toFixed(2)))

      // 确定在哪一跨
      let spanStart = 0
      let spanIdx = 0
      let acc = 0
      for (let j = 0; j < spans.length; j++) {
        acc += spans[j]
        if (x <= acc) {
          spanStart = acc - spans[j]
          spanIdx = j
          break
        }
        if (j === spans.length - 1) {
          spanStart = acc - spans[j]
          spanIdx = j
        }
      }

      const L = spans[spanIdx]
      const localX = x - spanStart
      // 简支梁均布荷载：M = qx(L-x)/2，V = q(L/2 - x)
      const M = (q * localX * (L - localX)) / 2
      const V = q * (L / 2 - localX)
      moment.push(Number(M.toFixed(1)))
      shear.push(Number(V.toFixed(1)))
    }

    return { spans, points, moment, shear }
  }, [params])

  const xMax = points[points.length - 1]

  // 浅色主题通用配置
  const darkAxis = {
    axisLine: { lineStyle: { color: '#d5dade' } },
    axisLabel: { color: '#5a6470', fontSize: 10, fontFamily: 'JetBrains Mono, monospace' },
    splitLine: { lineStyle: { color: '#e8ebef', type: 'dashed' as const } },
    nameTextStyle: { color: '#8692a0', fontSize: 10 },
  }

  // 极值标注：主视图只标最大值，剪力图同时标最小值
  const compact = (v: number) => (Math.abs(v) >= 10000 ? `${(v / 10000).toFixed(1)}万` : `${Math.round(v)}`)
  const peakMark = (withMin: boolean) => ({
    symbolSize: 34,
    itemStyle: { color: 'rgba(46, 107, 230, 0.9)', borderColor: '#ffffff', borderWidth: 1.5 },
    label: { color: '#fff', fontSize: 9, fontFamily: 'JetBrains Mono, monospace', formatter: (p: { value: number }) => compact(p.value) },
    data: withMin
      ? [{ type: 'max' as const, name: '最大' }, { type: 'min' as const, name: '最小', itemStyle: { color: 'rgba(139, 148, 158, 0.9)' } }]
      : [{ type: 'max' as const, name: '最大' }],
  })

  const momentOption = {
    backgroundColor: 'transparent',
    title: {
      text: '弯矩包络图  M (kN·m)',
      left: 0,
      textStyle: { fontSize: 12, fontWeight: 600, color: '#18202b' },
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#ffffff',
      borderColor: '#e2e6eb',
      textStyle: { color: '#18202b', fontSize: 11 },
      axisPointer: { lineStyle: { color: 'rgba(46, 107, 230, 0.4)' } },
      formatter: (p: Array<{ dataIndex: number }>) => {
        const idx = p[0].dataIndex
        return `位置 ${points[idx]} m<br/>弯矩 ${moment[idx]} kN·m`
      },
    },
    grid: { left: 58, right: 20, top: 44, bottom: 34 },
    xAxis: {
      type: 'category',
      data: points,
      name: '位置 (m)',
      nameLocation: 'middle',
      nameGap: 24,
      axisLine: darkAxis.axisLine,
      axisLabel: { ...darkAxis.axisLabel, formatter: (v: number) => v % 10 === 0 ? v : '' },
      nameTextStyle: darkAxis.nameTextStyle,
    },
    yAxis: {
      type: 'value',
      name: 'kN·m',
      scale: true,
      axisLine: darkAxis.axisLine,
      axisLabel: darkAxis.axisLabel,
      splitLine: darkAxis.splitLine,
      nameTextStyle: darkAxis.nameTextStyle,
    },
    series: [
      {
        type: 'line',
        data: moment,
        smooth: true,
        showSymbol: false,
        areaStyle: {
          origin: 'start' as const,
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(46, 107, 230, 0.28)' },
            { offset: 0.85, color: 'rgba(46, 107, 230, 0.04)' },
            { offset: 1, color: 'rgba(46, 107, 230, 0)' },
          ]),
        },
        lineStyle: {
          color: '#2e6be6',
          width: 2,
          shadowColor: 'rgba(46, 107, 230, 0.22)',
          shadowBlur: 8,
          shadowOffsetY: 3,
        },
        markPoint: peakMark(false),
      },
    ],
  }

  const shearOption = {
    backgroundColor: 'transparent',
    title: {
      text: '剪力包络图  V (kN)',
      left: 0,
      textStyle: { fontSize: 12, fontWeight: 600, color: '#18202b' },
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#ffffff',
      borderColor: '#e2e6eb',
      textStyle: { color: '#18202b', fontSize: 11 },
      axisPointer: { lineStyle: { color: 'rgba(46, 107, 230, 0.4)' } },
      formatter: (p: Array<{ dataIndex: number }>) => {
        const idx = p[0].dataIndex
        return `位置 ${points[idx]} m<br/>剪力 ${shear[idx]} kN`
      },
    },
    grid: { left: 58, right: 20, top: 44, bottom: 34 },
    xAxis: {
      type: 'category',
      data: points,
      name: '位置 (m)',
      nameLocation: 'middle',
      nameGap: 24,
      axisLine: darkAxis.axisLine,
      axisLabel: { ...darkAxis.axisLabel, formatter: (v: number) => v % 10 === 0 ? v : '' },
      nameTextStyle: darkAxis.nameTextStyle,
    },
    yAxis: {
      type: 'value',
      name: 'kN',
      scale: true,
      axisLine: darkAxis.axisLine,
      axisLabel: darkAxis.axisLabel,
      splitLine: darkAxis.splitLine,
      nameTextStyle: darkAxis.nameTextStyle,
    },
    series: [
      {
        type: 'line',
        data: shear,
        smooth: false,
        showSymbol: false,
        areaStyle: {
          origin: 'start' as const,
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(139, 148, 158, 0.22)' },
            { offset: 0.9, color: 'rgba(139, 148, 158, 0.03)' },
            { offset: 1, color: 'rgba(139, 148, 158, 0)' },
          ]),
        },
        lineStyle: { color: '#8b95a1', width: 1.8 },
        markPoint: peakMark(true),
      },
    ],
  }

  return (
    <div style={{ width: '100%' }}>
      <div style={{ marginBottom: 16, display: 'flex', gap: 24, justifyContent: 'center', flexWrap: 'wrap' }}>
        <span style={{ fontSize: 11, color: 'var(--c-text-3)' }}>
          跨径布置　<b style={{ color: 'var(--c-text-2)', fontFamily: 'var(--mono)' }}>{spans.join(' + ')} m</b>
        </span>
        <span style={{ fontSize: 11, color: 'var(--c-text-3)' }}>
          总长　<b style={{ color: 'var(--c-text-2)', fontFamily: 'var(--mono)' }}>{xMax.toFixed(1)} m</b>
        </span>
      </div>
      <ReactECharts option={momentOption} style={{ height: height / 2, width: '100%' }} notMerge />
      <ReactECharts option={shearOption} style={{ height: height / 2, width: '100%' }} notMerge />
    </div>
  )
}

export default InternalForceChart
