import React, { useState } from 'react'
import {
  Form, Input, InputNumber, Select, Radio, Checkbox,
  Button, Row, Col, Typography, Alert, Divider, Tooltip
} from 'antd'
import { InfoCircleOutlined, ThunderboltOutlined } from '@ant-design/icons'
import {
  BRIDGE_TYPE_OPTIONS, GIRDER_TYPE_OPTIONS,
  PIER_TYPE_OPTIONS, ABUTMENT_TYPE_OPTIONS, FOUNDATION_TYPE_OPTIONS
} from '@/constants/options'
import { BridgeBasicParams } from '@/types/bridge'
import './FormStyles.css'

const { Title } = Typography

interface Props {
  initialValues?: BridgeBasicParams
  onNext: (data: { basicParams: BridgeBasicParams }) => void
  onPrev: () => void
}

const BasicParamsForm: React.FC<Props> = ({ initialValues, onNext, onPrev }) => {
  const [form] = Form.useForm<BridgeBasicParams>()
  const [spanType, setSpanType] = useState(initialValues?.spanType ?? 'single')
  const [girderHeightMode, setGirderHeightMode] = useState(initialValues?.girderHeightMode ?? 'auto')
  const [aiRecommend, setAiRecommend] = useState(initialValues?.aiRecommend ?? false)

  // 跳过时的合理默认值（保证后续计算可用）
  const defaultVals: Partial<BridgeBasicParams> = {
    spanType: 'single',
    totalLength: 50,
    bridgeType: ['SIMPLY_SUPPORTED'],
    girderType: 'T_BEAM',
    pierType: 'COLUMN',
    abutmentType: 'GRAVITY',
    foundationType: 'PILE',
    girderHeightMode: 'auto',
    girderHeight: 3.13,
    deckWidth: 12,
    laneCount: 2,
    sidewalkWidth: 0,
    ...initialValues,
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      onNext({ basicParams: values })
    } catch {
      // validation feedback handled by antd
    }
  }

  const handleSkip = () => {
    onNext({ basicParams: defaultVals as BridgeBasicParams })
  }

  // 根据跨径自动建议梁高
  const handleSpanChange = (val: number | null) => {
    if (!val || girderHeightMode !== 'auto') return
    // 连续梁 L/15 ~ L/22，简支梁 L/12 ~ L/18，取中间值
    const suggested = Math.round((val / 16) * 100) / 100
    form.setFieldValue('girderHeight', suggested)
  }

  return (
    <div className="form-container">
      <Title level={4} className="form-title">桥梁基本参数</Title>

      <Form
        form={form}
        layout="vertical"
        initialValues={{ spanType: 'single', girderHeightMode: 'auto', ...initialValues }}
        className="bridge-form"
      >
        {/* ── 跨径参数 ── */}
        <Divider orientation="left"><span className="divider-label">跨径参数</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="spanType" label="跨径布置" rules={[{ required: true }]}>
              <Radio.Group onChange={e => setSpanType(e.target.value)} size="large">
                <Radio.Button value="single">单跨</Radio.Button>
                <Radio.Button value="multi">多跨连续</Radio.Button>
                <Radio.Button value="custom">自定义</Radio.Button>
              </Radio.Group>
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item
              name="totalLength"
              label={spanType === 'single' ? '跨径 (m)' : '桥梁总长 (m)'}
              rules={[{ required: true, message: '请输入跨径/总长' }]}
            >
              <InputNumber min={5} max={5000} step={1} style={{ width: '100%' }} size="large"
                placeholder={spanType === 'single' ? '如 50' : '如 110'} onChange={handleSpanChange} />
            </Form.Item>
          </Col>

          {spanType === 'multi' && (
            <Col span={8}>
              <Form.Item name="spanCount" label="跨数" rules={[{ required: true, message: '请输入跨数' }]}>
                <InputNumber min={2} max={20} style={{ width: '100%' }} size="large" />
              </Form.Item>
            </Col>
          )}
          {spanType === 'custom' && (
            <Col span={16}>
              <Form.Item
                name="customSpans"
                label={<>自定义跨径布置 <Tooltip title="用加号分隔各跨跨径，如 30+50+30"><InfoCircleOutlined /></Tooltip></>}
                rules={[{ required: true, message: '请输入跨径布置，如 30+50+30' }]}
              >
                <Input placeholder="30+50+30" size="large" suffix="m" />
              </Form.Item>
            </Col>
          )}
        </Row>

        {/* ── 桥型选择 ── */}
        <Divider orientation="left"><span className="divider-label">上部结构桥型</span></Divider>
        <Row gutter={24}>
          <Col span={24}>
            <Form.Item name="aiRecommend" valuePropName="checked">
              <Checkbox onChange={e => setAiRecommend(e.target.checked)}>
                <ThunderboltOutlined style={{ color: 'var(--c-text-3)' }} /> 由系统推荐桥型（根据跨径、荷载等参数自动匹配）
              </Checkbox>
            </Form.Item>
          </Col>
          {!aiRecommend && (
            <Col span={24}>
              <Form.Item name="bridgeType" label="桥型选择（可多选）" rules={[{ required: true, message: '请至少选择一种桥型' }]}>
                <Checkbox.Group options={BRIDGE_TYPE_OPTIONS} className="bridge-type-checkboxes" />
              </Form.Item>
            </Col>
          )}
          <Col span={12}>
            <Form.Item name="girderType" label="梁型">
              <Select options={GIRDER_TYPE_OPTIONS} placeholder="选择梁型" size="large" allowClear />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item name="boxCells" label="箱室数（箱梁适用）">
              <InputNumber min={1} max={5} style={{ width: '100%' }} size="large" placeholder="如 1" />
            </Form.Item>
          </Col>
        </Row>

        {/* ── 下部结构 ── */}
        <Divider orientation="left"><span className="divider-label">下部结构</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="pierType" label="桥墩类型">
              <Select options={PIER_TYPE_OPTIONS} placeholder="选择桥墩类型" size="large" allowClear />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="abutmentType" label="桥台类型">
              <Select options={ABUTMENT_TYPE_OPTIONS} placeholder="选择桥台类型" size="large" allowClear />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="foundationType" label="基础类型">
              <Select options={FOUNDATION_TYPE_OPTIONS} placeholder="选择基础类型" size="large" allowClear />
            </Form.Item>
          </Col>
        </Row>

        {/* ── 截面尺寸 ── */}
        <Divider orientation="left"><span className="divider-label">截面尺寸</span></Divider>
        <Row gutter={24}>
          <Col span={12}>
            <Form.Item name="girderHeightMode" label="梁高">
              <Radio.Group onChange={e => setGirderHeightMode(e.target.value)} size="large">
                <Radio.Button value="auto">自动计算</Radio.Button>
                <Radio.Button value="manual">手动输入</Radio.Button>
              </Radio.Group>
            </Form.Item>
          </Col>
          {girderHeightMode === 'manual' && (
            <Col span={12}>
              <Form.Item name="girderHeight" label="梁高 (m)" rules={[{ required: true, message: '请输入梁高' }]}>
                <InputNumber min={0.1} max={20} step={0.1} style={{ width: '100%' }} size="large" />
              </Form.Item>
            </Col>
          )}
          {girderHeightMode === 'auto' && (
            <Col span={12}>
              <Form.Item name="girderHeight" label="建议梁高 (m)（参考值，可修改）">
                <InputNumber min={0.1} max={20} step={0.1} style={{ width: '100%' }} size="large" />
              </Form.Item>
            </Col>
          )}

          <Col span={8}>
            <Form.Item name="deckWidth" label="桥面宽度 (m)" rules={[{ required: true, message: '请输入桥面宽度' }]}>
              <InputNumber min={3} max={60} step={0.5} style={{ width: '100%' }} size="large" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="laneCount" label="车道数" rules={[{ required: true, message: '请输入车道数' }]}>
              <InputNumber min={1} max={12} style={{ width: '100%' }} size="large" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="sidewalkWidth" label="单侧人行道宽 (m)">
              <InputNumber min={0} max={5} step={0.5} style={{ width: '100%' }} size="large" placeholder="无则留空" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="cantileverLength" label="悬臂长度 (m)（箱梁）">
              <InputNumber min={0} max={5} step={0.1} style={{ width: '100%' }} size="large" />
            </Form.Item>
          </Col>
        </Row>

        <Alert
          className="form-hint-alert"
          message="参数提示"
          description="梁高/跨径建议范围：简支梁 1/12~1/18，连续梁 1/15~1/22。桥面宽度应满足车道宽≥3.5m/道的要求。"
          type="info"
          showIcon
        />
      </Form>

      <div className="form-actions">
        <Button size="large" onClick={onPrev}>← 上一步</Button>
        <Button size="large" onClick={handleSkip}>跳过此步</Button>
        <Button type="primary" size="large" onClick={handleSubmit}>下一步：材料参数 →</Button>
      </div>
    </div>
  )
}

export default BasicParamsForm
