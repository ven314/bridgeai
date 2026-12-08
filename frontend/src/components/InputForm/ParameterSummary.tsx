import React from 'react'
import {
  Button, Row, Col, Typography,
  Descriptions, Tag, Alert, Card
} from 'antd'
import { EditOutlined, RocketOutlined } from '@ant-design/icons'
import { BridgeDesignParams } from '@/types/bridge'
import {
  BRIDGE_TYPES, GIRDER_TYPES, PIER_TYPES, FOUNDATION_TYPES,
  LOAD_GRADES, TERRAIN_CATEGORIES, SITE_CATEGORIES,
  SEISMIC_GROUPS, ENVIRONMENT_CATEGORIES
} from '@/constants/options'
import './FormStyles.css'

const { Title, Text } = Typography

interface Props {
  params: Partial<BridgeDesignParams>
  onEdit: (step: number) => void
  onConfirm: () => void
  onPrev: () => void
}

const labelMap = (map: Record<string, string>, key?: string) =>
  key ? (map[key] ?? key) : '—'

const ParameterSummary: React.FC<Props> = ({ params, onEdit, onConfirm, onPrev }) => {
  const { projectInfo: p, basicParams: b, materialParams: m, loadParams: l, designRequirements: d } = params

  // 粗略造价估算（仅供参考）
  const estimateCost = () => {
    if (!b?.deckWidth || !b?.totalLength) return null
    const area = (b.deckWidth ?? 12) * (b.totalLength ?? 100)
    const unitCost = 2.5 // 万元/m² 粗略
    return Math.round(area * unitCost)
  }
  const cost = estimateCost()

  return (
    <div className="form-container">
      <Title level={4} className="form-title">设计参数汇总确认</Title>

      {/* ── 项目信息 ── */}
      <Card
        size="small"
        title="项目信息"
        className="summary-card"
        extra={<Button type="link" icon={<EditOutlined />} onClick={() => onEdit(0)}>修改</Button>}
      >
        <Descriptions column={3} size="small">
          <Descriptions.Item label="项目名称">{p?.projectName ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="项目位置">{p?.location ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="设计单位">{p?.designCompany ?? '—'}</Descriptions.Item>
        </Descriptions>
      </Card>

      {/* ── 桥梁基本参数 ── */}
      <Card
        size="small"
        title="桥梁基本参数"
        className="summary-card"
        extra={<Button type="link" icon={<EditOutlined />} onClick={() => onEdit(1)}>修改</Button>}
      >
        <Descriptions column={3} size="small">
          <Descriptions.Item label="总长/跨径">{b?.totalLength ? `${b.totalLength} m` : '—'}</Descriptions.Item>
          <Descriptions.Item label="跨径布置">
            {b?.spanType === 'custom' ? b.customSpans : b?.spanType === 'multi' ? `${b.spanCount} 跨` : '单跨'}
          </Descriptions.Item>
          <Descriptions.Item label="桥型">
            {b?.aiRecommend
              ? <Tag color="gold">AI推荐</Tag>
              : b?.bridgeType?.map(t => <Tag key={t} color="blue">{labelMap(BRIDGE_TYPES as unknown as Record<string,string>, t)}</Tag>)}
          </Descriptions.Item>
          <Descriptions.Item label="梁型">{labelMap(GIRDER_TYPES as unknown as Record<string,string>, b?.girderType)}</Descriptions.Item>
          <Descriptions.Item label="桥墩类型">{labelMap(PIER_TYPES as unknown as Record<string,string>, b?.pierType)}</Descriptions.Item>
          <Descriptions.Item label="基础类型">{labelMap(FOUNDATION_TYPES as unknown as Record<string,string>, b?.foundationType)}</Descriptions.Item>
          <Descriptions.Item label="桥面宽度">{b?.deckWidth ? `${b.deckWidth} m` : '—'}</Descriptions.Item>
          <Descriptions.Item label="车道数">{b?.laneCount ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="梁高">{b?.girderHeight ? `${b.girderHeight} m` : '自动'}</Descriptions.Item>
        </Descriptions>
      </Card>

      {/* ── 材料参数 ── */}
      <Card
        size="small"
        title="材料参数"
        className="summary-card"
        extra={<Button type="link" icon={<EditOutlined />} onClick={() => onEdit(2)}>修改</Button>}
      >
        <Descriptions column={3} size="small">
          <Descriptions.Item label="主梁混凝土">{m?.mainGirderConcrete ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="桥墩混凝土">{m?.pierConcrete ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="钢筋等级">{m?.rebarGrade ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="预应力">
            {m?.usePrestress
              ? <Tag color="green">{m.prestressGrade} {m.prestressSpec}</Tag>
              : <Tag>不使用</Tag>}
          </Descriptions.Item>
          <Descriptions.Item label="铺装">{m?.pavementType === 'asphalt' ? '沥青混凝土' : '水泥混凝土'} {m?.pavementThickness}cm</Descriptions.Item>
        </Descriptions>
      </Card>

      {/* ── 荷载参数 ── */}
      <Card
        size="small"
        title="荷载参数"
        className="summary-card"
        extra={<Button type="link" icon={<EditOutlined />} onClick={() => onEdit(3)}>修改</Button>}
      >
        <Descriptions column={3} size="small">
          <Descriptions.Item label="汽车荷载">{labelMap(LOAD_GRADES as unknown as Record<string,string>, l?.vehicleLoadGrade)}</Descriptions.Item>
          <Descriptions.Item label="基本风速">{l?.basicWindSpeed ? `${l.basicWindSpeed} m/s` : '—'}</Descriptions.Item>
          <Descriptions.Item label="地貌类别">{labelMap(TERRAIN_CATEGORIES as unknown as Record<string,string>, l?.terrainCategory)}</Descriptions.Item>
          <Descriptions.Item label="抗震烈度">{l?.seismicIntensity ? `${l.seismicIntensity}度` : '—'}</Descriptions.Item>
          <Descriptions.Item label="场地类别">{labelMap(SITE_CATEGORIES as unknown as Record<string,string>, l?.siteCategory)}</Descriptions.Item>
          <Descriptions.Item label="地震分组">{labelMap(SEISMIC_GROUPS as unknown as Record<string,string>, l?.seismicGroup)}</Descriptions.Item>
          <Descriptions.Item label="动力抗风">
            {l?.enableDynamicWind ? <Tag color="orange">已启用</Tag> : <Tag>未启用</Tag>}
          </Descriptions.Item>
          <Descriptions.Item label="时程分析">
            {l?.enableTimeHistory ? <Tag color="orange">已启用</Tag> : <Tag>未启用</Tag>}
          </Descriptions.Item>
        </Descriptions>
      </Card>

      {/* ── 设计要求 ── */}
      <Card
        size="small"
        title="设计要求"
        className="summary-card"
        extra={<Button type="link" icon={<EditOutlined />} onClick={() => onEdit(4)}>修改</Button>}
      >
        <Descriptions column={3} size="small">
          <Descriptions.Item label="使用年限">{d?.designLife ? `${d.designLife}年` : '—'}</Descriptions.Item>
          <Descriptions.Item label="安全等级">{d?.safetyGrade ? `${d.safetyGrade}级` : '—'}</Descriptions.Item>
          <Descriptions.Item label="环境类别">{labelMap(ENVIRONMENT_CATEGORIES as unknown as Record<string,string>, d?.environmentCategory)}</Descriptions.Item>
          <Descriptions.Item label="通航要求">{d?.hasNavigation ? `${d.waterwayGrade}级航道` : '无'}</Descriptions.Item>
          <Descriptions.Item label="预算上限">{d?.budgetLimit ? `${d.budgetLimit.toLocaleString()} 万元` : '不限'}</Descriptions.Item>
          <Descriptions.Item label="适用规范">
            {d?.designCodes?.length ? `${d.designCodes.length} 项` : '—'}
          </Descriptions.Item>
        </Descriptions>
      </Card>

      {/* ── AI预估提示 ── */}
      {cost && (
        <Alert
          className="summary-estimate"
          message="系统预估"
          description={
            <Row gutter={32}>
              <Col>预估工程造价：<Text strong style={{ color: 'var(--c-primary)', fontFamily: 'var(--mono)' }}>{cost.toLocaleString()} 万元</Text>（仅供参考）</Col>
              <Col>预计计算时间：约 30 秒</Col>
            </Row>
          }
          type="info"
          showIcon
        />
      )}

      <div className="form-actions">
        <Button size="large" onClick={onPrev}>← 上一步</Button>
        <Button
          type="primary"
          size="large"
          icon={<RocketOutlined />}
          onClick={onConfirm}
          className="start-btn"
        >
          开始设计与分析
        </Button>
      </div>
    </div>
  )
}

export default ParameterSummary
