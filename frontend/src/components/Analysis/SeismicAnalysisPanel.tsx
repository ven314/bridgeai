import React from 'react'
import { Card, Tag, Alert, Row, Col, Table, Statistic, Descriptions } from 'antd'
import { CheckCircleOutlined, CloseCircleOutlined } from '@ant-design/icons'
import type { SeismicAnalysisData, MotionResult } from '@/types/bridge'

interface Props {
  results: SeismicAnalysisData
}

const modeColumns = [
  { title: '阶次', dataIndex: 'mode', key: 'mode', width: 60 },
  {
    title: '频率 (Hz)',
    dataIndex: 'frequency',
    key: 'frequency',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(3)}</span>,
  },
  {
    title: '周期 (s)',
    dataIndex: 'period',
    key: 'period',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(3)}</span>,
  },
  {
    title: '质量参与系数',
    dataIndex: 'participationRatio',
    key: 'participationRatio',
    render: (v: number) => `${(v * 100).toFixed(1)}%`,
  },
  { title: '振型描述', dataIndex: 'description', key: 'description' },
]

const motionColumns = [
  { title: '地震波', dataIndex: 'name', key: 'name', width: 110 },
  {
    title: 'PGA (g)',
    dataIndex: 'pga',
    key: 'pga',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(3)}</span>,
  },
  {
    title: '缩放系数',
    dataIndex: 'scaleFactor',
    key: 'scaleFactor',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(3)}</span>,
  },
  {
    title: '位移 (mm)',
    dataIndex: 'sd',
    key: 'sd',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(2)}</span>,
  },
  {
    title: '地震力 (kN)',
    dataIndex: 'force',
    key: 'force',
    render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(0)}</span>,
  },
  {
    title: 'T1 匹配',
    dataIndex: 't1Deviation',
    key: 't1Deviation',
    render: (v: number) => (
      <span style={{ color: v <= 0.02 ? 'var(--c-success)' : 'var(--c-warning)' }}>
        {(v * 100).toFixed(1)}%
      </span>
    ),
  },
  {
    title: '频谱偏差',
    dataIndex: 'spectrumDeviation',
    key: 'spectrumDeviation',
    render: (v: number) => `${(v * 100).toFixed(0)}%`,
  },
]

const SeismicAnalysisPanel: React.FC<Props> = ({ results }) => {
  const { responseSpectrum: rs, timeHistory: th, dynamicCharacteristics: dc, passed } = results

  // 与反应谱法对比
  const thVsRs =
    th && rs && rs.maxDisplacement > 0
      ? th.maxDisplacement / rs.maxDisplacement
      : null

  return (
    <div>
      <Alert
        message={passed ? '抗震分析满足要求' : '抗震响应超限'}
        description={
          passed
            ? '桥梁在设防地震作用下响应满足规范限值'
            : '建议进行减隔震设计或加强结构'
        }
        type={passed ? 'success' : 'error'}
        showIcon
        style={{ marginBottom: 20 }}
      />

      {/* 反应谱分析 */}
      {rs && (
        <Card
          title="反应谱分析（JTG/T 2231-01-2020 §5.2）"
          size="small"
          style={{ marginBottom: 16 }}
          extra={
            rs.passed
              ? <Tag icon={<CheckCircleOutlined />} color="success">满足</Tag>
              : <Tag icon={<CloseCircleOutlined />} color="error">超限</Tag>
          }
        >
          <Row gutter={12}>
            <Col span={6}>
              <Statistic
                title="最大位移"
                value={rs.maxDisplacement}
                suffix="mm"
                valueStyle={{
                  color: rs.passed ? 'var(--c-success)' : 'var(--c-danger)',
                  fontFamily: 'var(--mono)',
                  fontSize: 18,
                }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="地震力"
                value={rs.maxForce}
                suffix="kN"
                precision={0}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="地震弯矩"
                value={rs.maxMoment}
                suffix="kN·m"
                precision={0}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="地震影响系数"
                value={rs.seismicCoeff ?? 0}
                precision={4}
                valueStyle={{ color: 'var(--c-primary)', fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
          </Row>
          {rs.message && (
            <Alert message={rs.message} type={rs.passed ? 'info' : 'warning'} style={{ marginTop: 12 }} />
          )}
        </Card>
      )}

      {/* 时程分析 */}
      {th && (
        <Card
          title={
            <span>
              时程分析
              <span style={{ fontSize: 11, color: 'var(--c-text-3)', fontWeight: 400, marginLeft: 8 }}>
                多组地震波 · Newmark-β 逐步积分
              </span>
            </span>
          }
          size="small"
          style={{ marginBottom: 16 }}
          extra={
            th.passed
              ? <Tag icon={<CheckCircleOutlined />} color="success">满足</Tag>
              : <Tag icon={<CloseCircleOutlined />} color="error">超限</Tag>
          }
        >
          <Row gutter={12} style={{ marginBottom: 12 }}>
            <Col span={6}>
              <Statistic
                title="包络位移"
                value={th.maxDisplacement}
                suffix="mm"
                valueStyle={{
                  color: th.passed ? 'var(--c-success)' : 'var(--c-danger)',
                  fontFamily: 'var(--mono)',
                  fontSize: 18,
                }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="位移限值"
                value={th.displacementLimit}
                suffix="mm"
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="地震力"
                value={th.maxForce}
                suffix="kN"
                precision={0}
                valueStyle={{ fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
            <Col span={6}>
              <Statistic
                title="采用波数"
                value={th.motionsUsed}
                suffix="组"
                valueStyle={{ color: 'var(--c-primary)', fontFamily: 'var(--mono)', fontSize: 18 }}
              />
            </Col>
          </Row>

          {/* 各波明细 */}
          {th.motions && th.motions.length > 0 && (
            <Table<MotionResult>
              dataSource={th.motions}
              columns={motionColumns}
              pagination={false}
              size="small"
              rowKey="key"
              style={{ marginBottom: 12 }}
            />
          )}

          {/* 与反应谱法对比 */}
          {thVsRs !== null && (
            <Descriptions size="small" column={3} style={{ marginBottom: 8 }}>
              <Descriptions.Item label="与反应谱法比值">
                <span
                  style={{
                    fontFamily: 'var(--mono)',
                    fontWeight: 600,
                    color:
                      thVsRs >= 0.8 && thVsRs <= 1.25
                        ? 'var(--c-success)'
                        : 'var(--c-warning)',
                  }}
                >
                  {thVsRs.toFixed(2)}
                </span>
                <span style={{ fontSize: 11, color: 'var(--c-text-3)', marginLeft: 6 }}>
                  （0.8~1.25 为合理区间）
                </span>
              </Descriptions.Item>
              {th.maxT1Deviation !== undefined && (
                <Descriptions.Item label="T1 处谱匹配偏差">
                  <span style={{ fontFamily: 'var(--mono)' }}>
                    {(th.maxT1Deviation * 100).toFixed(1)}%
                  </span>
                </Descriptions.Item>
              )}
              {th.maxSpectrumDeviation !== undefined && (
                <Descriptions.Item label="频谱形状偏差">
                  <span style={{ fontFamily: 'var(--mono)' }}>
                    {(th.maxSpectrumDeviation * 100).toFixed(0)}%
                  </span>
                </Descriptions.Item>
              )}
            </Descriptions>
          )}

          {th.message && (
            <Alert message={th.message} type={th.passed ? 'info' : 'warning'} />
          )}

          <div style={{ fontSize: 11, color: 'var(--c-text-3)', marginTop: 10, lineHeight: 1.7 }}>
            说明：各组地震波按结构基本周期 T1 处的谱值缩放至设计谱，因此一阶位移响应
            高度一致（符合 JTG/T 2231-2020 §5.3 要求）；高阶模态响应因各波频率成分
            不同而存在差异。频谱形状偏差反映波形与设计谱的整体接近程度，是分析质量的
            客观指标。
          </div>
        </Card>
      )}

      {/* 动力特性 */}
      {dc && (
        <Card title="结构动力特性" size="small">
          <Table
            dataSource={dc.modes}
            columns={modeColumns}
            pagination={false}
            size="small"
            rowKey="mode"
          />
          {dc.message && (
            <Alert message={dc.message} type="info" showIcon style={{ marginTop: 12 }} />
          )}
        </Card>
      )}
    </div>
  )
}

export default SeismicAnalysisPanel
