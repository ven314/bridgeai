import React from 'react'
import { Form, Input, Button, Row, Col, Typography } from 'antd'
import { UserOutlined, EnvironmentOutlined, BankOutlined } from '@ant-design/icons'
import { ProjectInfo } from '@/types/bridge'
import './FormStyles.css'

const { Title } = Typography

interface Props {
  initialValues?: ProjectInfo
  onNext: (data: { projectInfo: ProjectInfo }) => void
}

const ProjectInfoForm: React.FC<Props> = ({ initialValues, onNext }) => {
  const [form] = Form.useForm<ProjectInfo>()

  const handleSubmit = () => {
    const values = form.getFieldsValue()
    // 全部选填，空值用占位符，不再阻断流程
    onNext({
      projectInfo: {
        projectName: values.projectName?.trim() || '未命名桥梁项目',
        location: values.location?.trim() || '待定',
        designCompany: values.designCompany?.trim() || '',
      },
    })
  }

  const handleSkip = () => {
    onNext({
      projectInfo: {
        projectName: '未命名桥梁项目',
        location: '待定',
        designCompany: '',
      },
    })
  }

  return (
    <div className="form-container">
      <Title level={4} className="form-title">项目基本信息</Title>
      <Form
        form={form}
        layout="vertical"
        initialValues={initialValues}
        className="bridge-form"
      >
        <Row gutter={24}>
          <Col span={24}>
            <Form.Item
              name="projectName"
              label={<>项目名称 <span style={{ color: 'var(--c-text-3)', fontWeight: 400, fontSize: 12 }}>（选填）</span></>}
            >
              <Input
                prefix={<BankOutlined />}
                placeholder="例：XX市XX路跨XX河大桥"
                size="large"
              />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item
              name="location"
              label={<>项目位置 <span style={{ color: 'var(--c-text-3)', fontWeight: 400, fontSize: 12 }}>（选填）</span></>}
            >
              <Input
                prefix={<EnvironmentOutlined />}
                placeholder="例：广东省广州市天河区"
                size="large"
              />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item
              name="designCompany"
              label={<>设计单位 <span style={{ color: 'var(--c-text-3)', fontWeight: 400, fontSize: 12 }}>（选填）</span></>}
            >
              <Input
                prefix={<UserOutlined />}
                placeholder="例：XX省交通规划设计研究院"
                size="large"
              />
            </Form.Item>
          </Col>
        </Row>
      </Form>

      <div className="form-tips">
        <span>本页信息仅用于生成报告封面，可跳过直接进入设计。</span>
      </div>

      <div className="form-actions">
        <Button size="large" onClick={handleSkip}>
          跳过此步
        </Button>
        <Button type="primary" size="large" onClick={handleSubmit}>
          下一步：桥梁基本参数 →
        </Button>
      </div>
    </div>
  )
}

export default ProjectInfoForm
