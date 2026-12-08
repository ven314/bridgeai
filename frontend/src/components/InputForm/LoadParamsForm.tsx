import React, { useState } from 'react'
import {
  Form, InputNumber, Select, Radio, Checkbox,
  Button, Row, Col, Typography, Divider, Alert, Tooltip
} from 'antd'
import { InfoCircleOutlined } from '@ant-design/icons'
import {
  LOAD_GRADE_OPTIONS, TERRAIN_CATEGORY_OPTIONS,
  SEISMIC_INTENSITY_OPTIONS, SITE_CATEGORY_OPTIONS,
  SEISMIC_GROUP_OPTIONS, WATERWAY_GRADE_OPTIONS
} from '@/constants/options'
import { LoadParams } from '@/types/bridge'
import './FormStyles.css'

const { Title } = Typography

interface Props {
  initialValues?: LoadParams
  onNext: (data: { loadParams: LoadParams }) => void
  onPrev: () => void
}

const LoadParamsForm: React.FC<Props> = ({ initialValues, onNext, onPrev }) => {
  const [form] = Form.useForm<LoadParams>()
  const [enableDynamicWind, setEnableDynamicWind] = useState(initialValues?.enableDynamicWind ?? false)
  const [enableWaterPressure, setEnableWaterPressure] = useState(initialValues?.enableWaterPressure ?? false)
  const [enableIcePressure, setEnableIcePressure] = useState(initialValues?.enableIcePressure ?? false)
  const [enableShipCollision, setEnableShipCollision] = useState(initialValues?.enableShipCollision ?? false)

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      onNext({ loadParams: values })
    } catch {
      // antd shows errors
    }
  }

  const handleSkip = () => {
    onNext({ loadParams: defaultVals as LoadParams })
  }

  const defaultVals: Partial<LoadParams> = {
    vehicleLoadGrade: 'HIGHWAY_I',
    laneReductionMode: 'auto',
    sidewalkLoad: 3.0,
    temperatureGradientMode: 'auto',
    basicWindSpeed: 27.5,
    terrainCategory: 'B',
    enableStaticWind: true,
    enableDynamicWind: false,
    seismicIntensity: '7',
    siteCategory: 'II',
    seismicGroup: 'FIRST',
    enableResponseSpectrum: true,
    enableTimeHistory: false,
    enableWaterPressure: false,
    enableIcePressure: false,
    enableShipCollision: false,
    enableBearingFriction: true,
    ...initialValues,
  }

  return (
    <div className="form-container">
      <Title level={4} className="form-title">荷载参数</Title>

      <Form form={form} layout="vertical" initialValues={defaultVals} className="bridge-form">

        {/* ── 汽车荷载 ── */}
        <Divider orientation="left"><span className="divider-label">汽车荷载</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="vehicleLoadGrade" label="荷载等级" rules={[{ required: true }]}>
              <Select options={LOAD_GRADE_OPTIONS} size="large" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="laneReductionMode" label="横向分布系数计算">
              <Radio.Group size="large">
                <Radio.Button value="auto">自动按规范</Radio.Button>
                <Radio.Button value="manual">手动输入</Radio.Button>
              </Radio.Group>
            </Form.Item>
          </Col>
          <Form.Item noStyle shouldUpdate={(p, c) => p.laneReductionMode !== c.laneReductionMode}>
            {({ getFieldValue }) =>
              getFieldValue('laneReductionMode') === 'manual' ? (
                <Col span={8}>
                  <Form.Item name="laneReductionFactor" label="车道折减系数" rules={[{ required: true }]}>
                    <InputNumber min={0.1} max={1.0} step={0.01} style={{ width: '100%' }} size="large" />
                  </Form.Item>
                </Col>
              ) : null
            }
          </Form.Item>
        </Row>

        {/* ── 人群荷载 ── */}
        <Divider orientation="left"><span className="divider-label">人群荷载</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="sidewalkLoad" label="人行道荷载 (kN/m²)" rules={[{ required: true }]}>
              <InputNumber min={0} max={10} step={0.5} style={{ width: '100%' }} size="large" />
            </Form.Item>
          </Col>
        </Row>

        {/* ── 温度效应 ── */}
        <Divider orientation="left"><span className="divider-label">温度效应</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="maxTemperature" label="最高有效温度 (°C)">
              <InputNumber min={-20} max={80} style={{ width: '100%' }} size="large" placeholder="如 40" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="minTemperature" label="最低有效温度 (°C)">
              <InputNumber min={-50} max={30} style={{ width: '100%' }} size="large" placeholder="如 -10" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="temperatureGradientMode" label="温度梯度">
              <Radio.Group size="large">
                <Radio.Button value="auto">按规范自动</Radio.Button>
                <Radio.Button value="custom">自定义</Radio.Button>
              </Radio.Group>
            </Form.Item>
          </Col>
        </Row>

        {/* ── 风荷载 ── */}
        <Divider orientation="left"><span className="divider-label">风荷载</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item
              name="basicWindSpeed"
              label={<>基本风速 (m/s) <Tooltip title="可查阅《公路桥梁抗风设计规范》附录A"><InfoCircleOutlined /></Tooltip></>}
              rules={[{ required: true, message: '请输入基本风速' }]}
            >
              <InputNumber min={10} max={80} style={{ width: '100%' }} size="large" placeholder="如 27.5" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="terrainCategory" label="地貌类别" rules={[{ required: true }]}>
              <Select options={TERRAIN_CATEGORY_OPTIONS} size="large" />
            </Form.Item>
          </Col>
          <Col span={24}>
            <Form.Item label="风分析选项">
              <Row gutter={16}>
                <Col>
                  <Form.Item name="enableStaticWind" valuePropName="checked" noStyle>
                    <Checkbox defaultChecked disabled>静力抗风分析（必须）</Checkbox>
                  </Form.Item>
                </Col>
                <Col>
                  <Form.Item name="enableDynamicWind" valuePropName="checked" noStyle>
                    <Checkbox onChange={e => setEnableDynamicWind(e.target.checked)}>
                      动力抗风分析（颤振/涡振/抖振）
                    </Checkbox>
                  </Form.Item>
                </Col>
              </Row>
              {enableDynamicWind && (
                <Alert
                  style={{ marginTop: 8 }}
                  message="大跨径桥梁（斜拉桥/悬索桥）建议启用动力抗风分析，确保桥梁气动稳定性。"
                  type="warning"
                  showIcon
                />
              )}
            </Form.Item>
          </Col>
        </Row>

        {/* ── 地震作用 ── */}
        <Divider orientation="left"><span className="divider-label">地震作用</span></Divider>
        <Row gutter={24}>
          <Col span={8}>
            <Form.Item name="seismicIntensity" label="抗震设防烈度" rules={[{ required: true }]}>
              <Select options={SEISMIC_INTENSITY_OPTIONS} size="large" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="siteCategory" label="场地类别" rules={[{ required: true }]}>
              <Select options={SITE_CATEGORY_OPTIONS} size="large" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="seismicGroup" label="设计地震分组" rules={[{ required: true }]}>
              <Select options={SEISMIC_GROUP_OPTIONS} size="large" />
            </Form.Item>
          </Col>
          <Col span={24}>
            <Form.Item label="抗震分析方法">
              <Row gutter={16}>
                <Col>
                  <Form.Item name="enableResponseSpectrum" valuePropName="checked" noStyle>
                    <Checkbox defaultChecked disabled>反应谱法（必须）</Checkbox>
                  </Form.Item>
                </Col>
                <Col>
                  <Form.Item name="enableTimeHistory" valuePropName="checked" noStyle>
                    <Checkbox>时程分析法（重要桥梁）</Checkbox>
                  </Form.Item>
                </Col>
              </Row>
            </Form.Item>
          </Col>
        </Row>

        {/* ── 其他荷载 ── */}
        <Divider orientation="left"><span className="divider-label">其他荷载</span></Divider>
        <Row gutter={24}>
          <Col span={24}>
            <Form.Item label="启用附加荷载">
              <Row gutter={32}>
                <Col>
                  <Checkbox onChange={e => setEnableWaterPressure(e.target.checked)}>流水压力</Checkbox>
                </Col>
                <Col>
                  <Checkbox onChange={e => setEnableIcePressure(e.target.checked)}>冰压力</Checkbox>
                </Col>
                <Col>
                  <Checkbox onChange={e => setEnableShipCollision(e.target.checked)}>船撞力</Checkbox>
                </Col>
                <Col>
                  <Form.Item name="enableBearingFriction" valuePropName="checked" noStyle>
                    <Checkbox defaultChecked>支座摩阻力（自动计算）</Checkbox>
                  </Form.Item>
                </Col>
              </Row>
            </Form.Item>
          </Col>

          {enableWaterPressure && (
            <Col span={8}>
              <Form.Item name="waterVelocity" label="设计流速 (m/s)" rules={[{ required: true }]}>
                <InputNumber min={0} max={20} step={0.1} style={{ width: '100%' }} size="large" />
              </Form.Item>
            </Col>
          )}
          {enableIcePressure && (
            <Col span={8}>
              <Form.Item name="iceThickness" label="冰层厚度 (cm)" rules={[{ required: true }]}>
                <InputNumber min={0} max={200} style={{ width: '100%' }} size="large" />
              </Form.Item>
            </Col>
          )}
          {enableShipCollision && (
            <Col span={8}>
              <Form.Item name="waterwayGrade" label="航道等级" rules={[{ required: true }]}>
                <Select options={WATERWAY_GRADE_OPTIONS} size="large" />
              </Form.Item>
            </Col>
          )}
        </Row>

      </Form>

      <div className="form-actions">
        <Button size="large" onClick={onPrev}>← 上一步</Button>
        <Button size="large" onClick={handleSkip}>跳过此步</Button>
        <Button type="primary" size="large" onClick={handleSubmit}>下一步：设计要求 →</Button>
      </div>
    </div>
  )
}

export default LoadParamsForm
