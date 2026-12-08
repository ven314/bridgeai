import React, { useState } from 'react'
import {
  Form, Select, Radio, Checkbox, InputNumber, Switch,
  Button, Row, Col, Typography, Divider
} from 'antd'
import {
  DESIGN_CODE_OPTIONS, DESIGN_LIFE_OPTIONS, SAFETY_GRADE_OPTIONS,
  CONSTRUCTION_METHOD_OPTIONS, ENVIRONMENT_CATEGORY_OPTIONS,
  WATERWAY_GRADE_OPTIONS
} from '@/constants/options'
import { DesignRequirements } from '@/types/bridge'
import './FormStyles.css'

const { Title } = Typography

interface Props {
  initialValues?: DesignRequirements
  onNext: (data: { designRequirements: DesignRequirements }) => void
  onPrev: () => void
}

const DesignRequirementsForm: React.FC<Props> = ({ initialValues, onNext, onPrev }) => {
  const [form] = Form.useForm<DesignRequirements>()
  const [hasNavigation, setHasNavigation] = useState(initialValues?.hasNavigation ?? false)
  const [aiRecommendConstruction, setAiRecommendConstruction] = useState(
    initialValues?.aiRecommendConstruction ?? false
  )

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      onNext({ designRequirements: values })
    } catch {
      // antd shows errors
    }
  }

  const handleSkip = () => {
    onNext({ designRequirements: defaultVals as DesignRequirements })
  }

  const defaultVals: Partial<DesignRequirements> = {
    designCodes: ['JTG_D60', 'JTG_3362', 'JTG_3360', 'JTG_2231'],
    designLife: 100,
    safetyGrade: 1,
    optimizationGoals: ['cost'],
    temporarySupportCondition: 'full',
    environmentCategory: 'I',
    hasNavigation: false,
    useMaterialPriceMode: 'default',
    ...initialValues,
  }

  return (
    <div className="form-container">
      <Title level={4} className="form-title">设计要求与约束</Title>

      <Form form={form} layout="vertical" initialValues={defaultVals} className="bridge-form">

        {/* ── 设计规范 ── */}
        <Divider orientation="left"><span className="divider-label">设计规范</span></Divider>
        <Row gutter={24}>
          <Col span={24}>
            <Form.Item name="designCodes" label="适用规范（可多选）" rules={[{ required: true, message: '请至少选择一项规范' }]}>
              <Checkbox.Group options={DESIGN_CODE_OPTIONS} />
            </Form.Item>
          </Col>
        </Row>

        {/* ── 设计目标 ── */}
        <Divider orientation="left"><span className="divider-label">设计目标</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="designLife" label="设计使用年限" rules={[{ required: true }]}>
              <Radio.Group options={DESIGN_LIFE_OPTIONS} size="large" optionType="button" buttonStyle="solid" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="safetyGrade" label="安全等级" rules={[{ required: true }]}>
              <Radio.Group options={SAFETY_GRADE_OPTIONS} size="large" optionType="button" buttonStyle="solid" />
            </Form.Item>
          </Col>
          <Col span={24}>
            <Form.Item name="optimizationGoals" label="优化目标（可多选）">
              <Checkbox.Group
                options={[
                  { label: '最小化造价', value: 'cost' },
                  { label: '最小化自重', value: 'weight' },
                  { label: '施工便捷性最优', value: 'construction' },
                  { label: '最大化安全储备', value: 'safety' },
                  { label: '美观性优先', value: 'aesthetics' },
                ]}
              />
            </Form.Item>
          </Col>
        </Row>

        {/* ── 施工条件 ── */}
        <Divider orientation="left"><span className="divider-label">施工条件</span></Divider>
        <Row gutter={24}>
          <Col span={24}>
            <Form.Item name="aiRecommendConstruction" valuePropName="checked">
              <Checkbox onChange={e => setAiRecommendConstruction(e.target.checked)}>
                由系统推荐施工方案
              </Checkbox>
            </Form.Item>
          </Col>
          {!aiRecommendConstruction && (
            <Col span={24}>
              <Form.Item name="constructionMethods" label="施工方法（可多选）">
                <Checkbox.Group options={CONSTRUCTION_METHOD_OPTIONS} />
              </Form.Item>
            </Col>
          )}
          <Col span={12}>
            <Form.Item name="temporarySupportCondition" label="临时支撑条件" rules={[{ required: true }]}>
              <Radio.Group size="large">
                <Radio.Button value="full">可搭设满堂支架</Radio.Button>
                <Radio.Button value="partial">仅可部分支架</Radio.Button>
                <Radio.Button value="none">不能搭设支架</Radio.Button>
              </Radio.Group>
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="constructionDuration" label="施工周期要求 (月)">
              <InputNumber min={1} max={120} style={{ width: '100%' }} size="large" placeholder="无限制则留空" />
            </Form.Item>
          </Col>
        </Row>

        {/* ── 环境条件 ── */}
        <Divider orientation="left"><span className="divider-label">环境条件</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="environmentCategory" label="环境类别" rules={[{ required: true }]}>
              <Select options={ENVIRONMENT_CATEGORY_OPTIONS} size="large" />
            </Form.Item>
          </Col>
          <Col span={16}>
            <Form.Item label="通航要求">
              <Switch
                checkedChildren="有通航要求"
                unCheckedChildren="无通航要求"
                onChange={setHasNavigation}
                checked={hasNavigation}
              />
            </Form.Item>
          </Col>
          {hasNavigation && (
            <>
              <Col span={8}>
                <Form.Item name="waterwayGrade" label="航道等级" rules={[{ required: true }]}>
                  <Select options={WATERWAY_GRADE_OPTIONS} size="large" />
                </Form.Item>
              </Col>
              <Col span={8}>
                <Form.Item name="navigationWidth" label="通航净宽 (m)" rules={[{ required: true }]}>
                  <InputNumber min={10} max={500} style={{ width: '100%' }} size="large" />
                </Form.Item>
              </Col>
              <Col span={8}>
                <Form.Item name="navigationHeight" label="通航净高 (m)" rules={[{ required: true }]}>
                  <InputNumber min={3} max={80} style={{ width: '100%' }} size="large" />
                </Form.Item>
              </Col>
            </>
          )}
        </Row>

        {/* ── 经济约束 ── */}
        <Divider orientation="left"><span className="divider-label">经济约束</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="budgetLimit" label="预算上限 (万元)（选填）">
              <InputNumber min={0} style={{ width: '100%' }} size="large" placeholder="不限则留空" formatter={v => `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',')} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item name="useMaterialPriceMode" label="材料价格">
              <Radio.Group size="large">
                <Radio.Button value="default">使用系统默认价格</Radio.Button>
                <Radio.Button value="custom">自定义地区材价</Radio.Button>
              </Radio.Group>
            </Form.Item>
          </Col>
        </Row>

      </Form>

      <div className="form-actions">
        <Button size="large" onClick={onPrev}>← 上一步</Button>
        <Button size="large" onClick={handleSkip}>跳过此步</Button>
        <Button type="primary" size="large" onClick={handleSubmit}>下一步：参数确认 →</Button>
      </div>
    </div>
  )
}

export default DesignRequirementsForm
