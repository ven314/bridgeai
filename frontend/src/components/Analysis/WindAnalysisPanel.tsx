import React from 'react'
import { Card, Descriptions, Tag, Alert, Row, Col, Statistic, Progress } from 'antd'
import { CheckCircleOutlined, CloseCircleOutlined } from '@ant-design/icons'
import type { WindAnalysisData } from '@/types/bridge'

interface Props {
  results: WindAnalysisData
}

const WindAnalysisPanel: React.FC<Props> = ({ results }) => {
  const { staticWind, flutter, vortex, buffeting, passed } = results

  return (
    <div>
      {/* 总体结果 */}
      <Alert
        message={passed ? '抗风分析全部满足要求' : '抗风分析存在不满足项，需优化'}
        description={passed ? '桥梁在设计风速下的静力和动力响应均满足规范要求' : '部分抗风指标超限，建议采取气动措施或增大结构刚度'}
        type={passed ? 'success' : 'warning'}
        showIcon
        style={{ marginBottom: 20 }}
      />

      {/* 静力抗风 */}
      <Card
        title="静力抗风分析"
        size="small"
        style={{ marginBottom: 16 }}
        extra={
          staticWind.passed
            ? <Tag icon={<CheckCircleOutlined />} color="success">满足</Tag>
            : <Tag icon={<CloseCircleOutlined />} color="error">不满足</Tag>
        }
      >
        <Row gutter={16}>
          <Col span={6}>
            <Statistic
              title="设计风速"
              value={staticWind.designWindSpeed}
              suffix="m/s"
              valueStyle={{ color: 'var(--c-primary)' }}
            />
          </Col>
          <Col span={6}>
            <Statistic
              title="阻力"
              value={staticWind.dragForce}
              suffix="kN"
              precision={1}
            />
          </Col>
          <Col span={6}>
            <Statistic
              title="升力"
              value={staticWind.liftForce}
              suffix="kN"
              precision={1}
            />
          </Col>
          <Col span={6}>
            <Statistic
              title="弯矩"
              value={staticWind.moment}
              suffix="kN·m"
              precision={1}
            />
          </Col>
        </Row>
        {staticWind.message && (
          <Alert message={staticWind.message} type={staticWind.passed ? 'info' : 'error'} style={{ marginTop: 12 }} />
        )}
      </Card>

      {/* 颤振分析 */}
      {flutter && (
        <Card
          title="颤振稳定性分析"
          size="small"
          style={{ marginBottom: 16 }}
          extra={
            flutter.passed
              ? <Tag icon={<CheckCircleOutlined />} color="success">稳定</Tag>
              : <Tag icon={<CloseCircleOutlined />} color="error">不稳定</Tag>
          }
        >
          <Descriptions column={2} size="small">
            <Descriptions.Item label="颤振临界风速">
              <span style={{ fontSize: 15, fontWeight: 600, fontFamily: 'var(--mono)', color: 'var(--c-success)' }}>
                {flutter.criticalWindSpeed.toFixed(1)} m/s
              </span>
            </Descriptions.Item>
            <Descriptions.Item label="安全系数">
              <span style={{ fontSize: 15, fontWeight: 600, fontFamily: 'var(--mono)', color: flutter.safetyFactor >= 1.2 ? 'var(--c-success)' : 'var(--c-danger)' }}>
                {flutter.safetyFactor.toFixed(2)}
              </span>
              {flutter.safetyFactor >= 1.2 ? '' : ' (要求≥1.2)'}
            </Descriptions.Item>
          </Descriptions>

          <div style={{ marginTop: 12 }}>
            <div style={{ marginBottom: 8, fontSize: 12, color: 'var(--c-text-2)' }}>颤振安全裕度</div>
            <Progress
              percent={Math.min((flutter.safetyFactor / 1.2) * 100, 100)}
              status={flutter.safetyFactor >= 1.2 ? 'success' : 'exception'}
              strokeColor={flutter.safetyFactor >= 1.2 ? 'var(--c-success)' : 'var(--c-danger)'}
            />
          </div>

          {flutter.recommendation && (
            <Alert
              message="优化建议"
              description={flutter.recommendation}
              type="warning"
              showIcon
              style={{ marginTop: 12 }}
            />
          )}
        </Card>
      )}

      {/* 涡激共振 */}
      {vortex && (
        <Card
          title="涡激共振分析"
          size="small"
          style={{ marginBottom: 16 }}
          extra={
            vortex.passed
              ? <Tag icon={<CheckCircleOutlined />} color="success">安全</Tag>
              : <Tag icon={<CloseCircleOutlined />} color="warning">需关注</Tag>
          }
        >
          <Descriptions column={1} size="small">
            <Descriptions.Item label="涡激共振风速">
              {vortex.vortexWindSpeed.map((v, i) => (
                <Tag key={i} color="blue">{v.toFixed(1)} m/s</Tag>
              ))}
            </Descriptions.Item>
            <Descriptions.Item label="预估振幅">
              {vortex.amplitude.map((a, i) => (
                // 涡振振幅通常为毫米量级，用 m 显示会全部压成 0.00，
                // 统一换算为 mm 保留有效数字
                <Tag key={i} color="orange">{(a * 1000).toFixed(2)} mm</Tag>
              ))}
            </Descriptions.Item>
            {vortex.limit !== undefined && (
              <Descriptions.Item label="振幅限值">
                <span style={{ fontFamily: 'var(--mono)' }}>
                  {(vortex.limit * 1000).toFixed(1)} mm
                </span>
              </Descriptions.Item>
            )}
          </Descriptions>
          {vortex.message && <Alert message={vortex.message} type="info" style={{ marginTop: 8 }} />}
        </Card>
      )}

      {/* 抖振 */}
      {buffeting && (
        <Card
          title="抖振分析"
          size="small"
          extra={
            buffeting.passed
              ? <Tag icon={<CheckCircleOutlined />} color="success">满足</Tag>
              : <Tag icon={<CloseCircleOutlined />} color="warning">偏大</Tag>
          }
        >
          <Descriptions column={3} size="small">
            <Descriptions.Item label="均方根位移">
              {/* 抖振响应为毫米量级，统一用 mm 显示 */}
              <span style={{ fontFamily: 'var(--mono)' }}>
                {(buffeting.rmsDisplacement * 1000).toFixed(2)} mm
              </span>
            </Descriptions.Item>
            <Descriptions.Item label="峰值位移">
              <span style={{ fontFamily: 'var(--mono)', fontWeight: 600 }}>
                {(buffeting.peakDisplacement * 1000).toFixed(2)} mm
              </span>
            </Descriptions.Item>
            {buffeting.limit !== undefined && (
              <Descriptions.Item label="限值">
                <span style={{ fontFamily: 'var(--mono)' }}>
                  {(buffeting.limit * 1000).toFixed(1)} mm
                </span>
              </Descriptions.Item>
            )}
          </Descriptions>
          {buffeting.message && <Alert message={buffeting.message} type="info" style={{ marginTop: 8 }} />}
        </Card>
      )}
    </div>
  )
}

export default WindAnalysisPanel
