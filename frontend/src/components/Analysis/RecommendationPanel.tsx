import React from 'react'
import { Card, Row, Col, Progress, Tag, Descriptions, Space, Rate } from 'antd'
import {
  DollarOutlined,
  ToolOutlined,
  EyeOutlined,
  CheckOutlined,
  CloseOutlined,
} from '@ant-design/icons'

interface Recommendation {
  bridgeType: string
  score: number
  advantages: string[]
  disadvantages: string[]
  estimatedCost: number
  constructionDifficulty: number
  aesthetics: number
}

interface Props {
  recommendations: Recommendation[]
}

const RecommendationPanel: React.FC<Props> = ({ recommendations }) => {
  if (!recommendations || recommendations.length === 0) {
    return (
      <div
        style={{
          padding: '48px 0',
          textAlign: 'center',
          color: 'var(--c-text-3)',
          fontSize: 12,
          border: '1px dashed var(--c-border)',
          borderRadius: 'var(--r-md)',
        }}
      >
        暂无推荐方案
      </div>
    )
  }

  const topRec = recommendations[0]

  return (
    <div>
      {/* 最佳推荐 */}
      <Card
        title={
          <Space size={8}>
            <span>推荐方案</span>
            <Tag color="blue">评分最高</Tag>
          </Space>
        }
        style={{ marginBottom: 20, borderColor: 'var(--c-primary)' }}
      >
        <Row gutter={24}>
          <Col span={12}>
            <div style={{ fontSize: 18, fontWeight: 600, color: 'var(--c-text)', marginBottom: 16 }}>
              {topRec.bridgeType}
            </div>
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
              <div>
                <div style={{ marginBottom: 6, fontSize: 12, color: 'var(--c-text-2)' }}>综合评分</div>
                <Progress
                  percent={topRec.score}
                  strokeColor={{ '0%': '#2e6be6', '100%': '#13b3a2' }}
                  format={(percent) => `${percent?.toFixed(1)} 分`}
                />
              </div>
              <Descriptions column={1} size="small">
                <Descriptions.Item label={<><DollarOutlined style={{ fontSize: 11 }} /> 预估造价</>}>
                  <span style={{ fontSize: 15, fontWeight: 600, fontFamily: 'var(--mono)', color: 'var(--c-text)' }}>
                    {topRec.estimatedCost.toLocaleString()} 万元
                  </span>
                </Descriptions.Item>
                <Descriptions.Item label={<><ToolOutlined style={{ fontSize: 11 }} /> 施工难度</>}>
                  <Rate disabled defaultValue={topRec.constructionDifficulty} />
                </Descriptions.Item>
                <Descriptions.Item label={<><EyeOutlined style={{ fontSize: 11 }} /> 美观性</>}>
                  <Rate disabled defaultValue={topRec.aesthetics} />
                </Descriptions.Item>
              </Descriptions>
            </Space>
          </Col>
          <Col span={12}>
            <div style={{ marginBottom: 12 }}>
              <span style={{ fontWeight: 600, color: 'var(--c-success)', fontSize: 12 }}>优点</span>
              <ul style={{ marginTop: 8, paddingLeft: 18 }}>
                {topRec.advantages.map((adv, i) => (
                  <li key={i} style={{ color: 'var(--c-text-2)', marginBottom: 4, fontSize: 12 }}>
                    <CheckOutlined style={{ marginRight: 6, color: 'var(--c-success)', fontSize: 10 }} />
                    {adv}
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <span style={{ fontWeight: 600, color: 'var(--c-danger)', fontSize: 12 }}>缺点</span>
              <ul style={{ marginTop: 8, paddingLeft: 18 }}>
                {topRec.disadvantages.map((dis, i) => (
                  <li key={i} style={{ color: 'var(--c-text-2)', marginBottom: 4, fontSize: 12 }}>
                    <CloseOutlined style={{ marginRight: 6, color: 'var(--c-danger)', fontSize: 10 }} />
                    {dis}
                  </li>
                ))}
              </ul>
            </div>
          </Col>
        </Row>
      </Card>

      {/* 其他备选方案 */}
      {recommendations.length > 1 && (
        <>
          <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 12, color: 'var(--c-text-2)' }}>
            其他备选方案
          </div>
          <Row gutter={16}>
            {recommendations.slice(1).map((rec, index) => (
              <Col span={12} key={index} style={{ marginBottom: 16 }}>
                <Card
                  size="small"
                  title={
                    <Space size={8}>
                      {rec.bridgeType}
                      <Tag>第{index + 2}名</Tag>
                    </Space>
                  }
                >
                  <Progress
                    percent={rec.score}
                    size="small"
                    strokeColor={{ '0%': '#2e6be6', '100%': '#13b3a2' }}
                    format={(percent) => `${percent?.toFixed(1)}分`}
                    style={{ marginBottom: 12 }}
                  />
                  <Descriptions column={1} size="small" colon={false}>
                    <Descriptions.Item label="造价">
                      {rec.estimatedCost.toLocaleString()} 万元
                    </Descriptions.Item>
                    <Descriptions.Item label="施工难度">
                      <Rate disabled defaultValue={rec.constructionDifficulty} style={{ fontSize: 14 }} />
                    </Descriptions.Item>
                    <Descriptions.Item label="美观性">
                      <Rate disabled defaultValue={rec.aesthetics} style={{ fontSize: 14 }} />
                    </Descriptions.Item>
                  </Descriptions>
                  <div style={{ marginTop: 12, fontSize: 11, lineHeight: 1.7 }}>
                    <div style={{ color: 'var(--c-text-2)', marginBottom: 2 }}>
                      <span style={{ color: 'var(--c-success)' }}>优点</span>　{rec.advantages.slice(0, 2).join('、')}
                    </div>
                    <div style={{ color: 'var(--c-text-2)' }}>
                      <span style={{ color: 'var(--c-danger)' }}>缺点</span>　{rec.disadvantages.slice(0, 2).join('、')}
                    </div>
                  </div>
                </Card>
              </Col>
            ))}
          </Row>
        </>
      )}
    </div>
  )
}

export default RecommendationPanel
