import React, { useState } from 'react'
import {
  Form, Select, InputNumber, Radio, Switch,
  Button, Row, Col, Typography, Divider
} from 'antd'
import {
  CONCRETE_GRADE_OPTIONS, REBAR_GRADE_OPTIONS,
  PRESTRESS_STEEL_GRADE_OPTIONS, PRESTRESS_STEEL_SPEC_OPTIONS,
  STRUCTURAL_STEEL_GRADE_OPTIONS
} from '@/constants/options'
import { MaterialParams } from '@/types/bridge'
import './FormStyles.css'

const { Title } = Typography

interface Props {
  initialValues?: MaterialParams
  onNext: (data: { materialParams: MaterialParams }) => void
  onPrev: () => void
}

const MaterialParamsForm: React.FC<Props> = ({ initialValues, onNext, onPrev }) => {
  const [form] = Form.useForm<MaterialParams>()
  const [usePrestress, setUsePrestress] = useState(initialValues?.usePrestress ?? true)
  const [prestressType, setPrestressType] = useState(initialValues?.prestressType ?? 'strand')

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      onNext({ materialParams: values })
    } catch {
      // antd shows field errors
    }
  }

  const handleSkip = () => {
    onNext({ materialParams: defaultVals as MaterialParams })
  }

  const defaultVals: Partial<MaterialParams> = {
    mainGirderConcrete: 'C50',
    pierConcrete: 'C35',
    pavementType: 'asphalt',
    pavementThickness: 10,
    rebarGrade: 'HRB400',
    usePrestress: true,
    prestressType: 'strand',
    prestressGrade: 'STRAND_1860',
    prestressSpec: 'Φs15.2',
    structuralSteelGrade: 'Q345',
    ...initialValues,
  }

  return (
    <div className="form-container">
      <Title level={4} className="form-title">材料参数</Title>

      <Form form={form} layout="vertical" initialValues={defaultVals} className="bridge-form">

        {/* ── 混凝土 ── */}
        <Divider orientation="left"><span className="divider-label">混凝土</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="mainGirderConcrete" label="主梁混凝土强度等级" rules={[{ required: true }]}>
              <Select options={CONCRETE_GRADE_OPTIONS} size="large" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="pierConcrete" label="桥墩混凝土强度等级" rules={[{ required: true }]}>
              <Select options={CONCRETE_GRADE_OPTIONS} size="large" />
            </Form.Item>
          </Col>
        </Row>

        {/* ── 桥面铺装 ── */}
        <Divider orientation="left"><span className="divider-label">桥面铺装</span></Divider>
        <Row gutter={24}>
          <Col span={12}>
            <Form.Item name="pavementType" label="铺装类型" rules={[{ required: true }]}>
              <Radio.Group size="large">
                <Radio.Button value="asphalt">沥青混凝土</Radio.Button>
                <Radio.Button value="concrete">水泥混凝土</Radio.Button>
              </Radio.Group>
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="pavementThickness" label="铺装厚度 (cm)" rules={[{ required: true }]}>
              <InputNumber min={5} max={30} style={{ width: '100%' }} size="large" />
            </Form.Item>
          </Col>
        </Row>

        {/* ── 普通钢筋 ── */}
        <Divider orientation="left"><span className="divider-label">普通钢筋</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="rebarGrade" label="钢筋等级" rules={[{ required: true }]}>
              <Select options={REBAR_GRADE_OPTIONS} size="large" />
            </Form.Item>
          </Col>
        </Row>

        {/* ── 预应力钢材 ── */}
        <Divider orientation="left"><span className="divider-label">预应力钢材</span></Divider>
        <Row gutter={24}>
          <Col span={24}>
            <Form.Item name="usePrestress" label="使用预应力" valuePropName="checked">
              <Switch
                checkedChildren="是"
                unCheckedChildren="否"
                onChange={setUsePrestress}
              />
            </Form.Item>
          </Col>

          {usePrestress && (
            <>
              <Col span={8}>
                <Form.Item name="prestressType" label="预应力类型" rules={[{ required: true }]}>
                  <Radio.Group size="large" onChange={e => setPrestressType(e.target.value)}>
                    <Radio.Button value="strand">钢绞线</Radio.Button>
                    <Radio.Button value="wire">钢丝</Radio.Button>
                    <Radio.Button value="bar">精轧螺纹钢</Radio.Button>
                  </Radio.Group>
                </Form.Item>
              </Col>
              {prestressType === 'strand' && (
                <>
                  <Col span={8}>
                    <Form.Item name="prestressGrade" label="钢绞线强度级别" rules={[{ required: true }]}>
                      <Select options={PRESTRESS_STEEL_GRADE_OPTIONS} size="large" />
                    </Form.Item>
                  </Col>
                  <Col span={8}>
                    <Form.Item name="prestressSpec" label="钢绞线规格" rules={[{ required: true }]}>
                      <Select options={PRESTRESS_STEEL_SPEC_OPTIONS} size="large" />
                    </Form.Item>
                  </Col>
                </>
              )}
            </>
          )}
        </Row>

        {/* ── 结构钢 ── */}
        <Divider orientation="left"><span className="divider-label">结构钢（钢桥适用）</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="structuralSteelGrade" label="结构钢等级">
              <Select options={STRUCTURAL_STEEL_GRADE_OPTIONS} size="large" allowClear placeholder="混凝土桥可不填" />
            </Form.Item>
          </Col>
        </Row>

      </Form>

      <div className="form-actions">
        <Button size="large" onClick={onPrev}>← 上一步</Button>
        <Button size="large" onClick={handleSkip}>跳过此步</Button>
        <Button type="primary" size="large" onClick={handleSubmit}>下一步：荷载参数 →</Button>
      </div>
    </div>
  )
}

export default MaterialParamsForm
