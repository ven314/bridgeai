import React, { useState } from 'react'
import { message } from 'antd'
import { useNavigate, useLocation } from 'react-router-dom'
import ProjectInfoForm from '@/components/InputForm/ProjectInfoForm'
import BasicParamsForm from '@/components/InputForm/BasicParamsForm'
import MaterialParamsForm from '@/components/InputForm/MaterialParamsForm'
import LoadParamsForm from '@/components/InputForm/LoadParamsForm'
import DesignRequirementsForm from '@/components/InputForm/DesignRequirementsForm'
import ParameterSummary from '@/components/InputForm/ParameterSummary'
import { BridgeDesignParams } from '@/types/bridge'
import '@/components/InputForm/FormStyles.css'

const steps = [
  { key: 'projectInfo', title: '项目信息' },
  { key: 'basicParams', title: '几何参数' },
  { key: 'materialParams', title: '材料参数' },
  { key: 'loadParams', title: '荷载参数' },
  { key: 'designRequirements', title: '设计要求' },
  { key: 'summary', title: '参数确认' },
]

const DesignPage: React.FC = () => {
  const navigate = useNavigate()
  const location = useLocation()
  const restoredParams = location.state?.params as Partial<BridgeDesignParams> | undefined

  const [currentStep, setCurrentStep] = useState(0)
  const [designParams, setDesignParams] = useState<Partial<BridgeDesignParams>>(restoredParams ?? {})

  const handleNext = (data: Partial<BridgeDesignParams>) => {
    setDesignParams(prev => ({ ...prev, ...data }))
    if (currentStep < steps.length - 1) {
      setCurrentStep(currentStep + 1)
    }
  }

  const handlePrev = () => {
    if (currentStep > 0) setCurrentStep(currentStep - 1)
  }

  const handleStartDesign = async () => {
    const hide = message.loading('启动智能设计与分析...', 0)
    try {
      hide()
      navigate('/result', { state: { params: designParams } })
    } catch {
      hide()
      message.error('启动失败，请检查参数')
    }
  }

  const renderStepContent = () => {
    switch (currentStep) {
      case 0: return <ProjectInfoForm initialValues={designParams.projectInfo} onNext={handleNext} />
      case 1: return <BasicParamsForm initialValues={designParams.basicParams} onNext={handleNext} onPrev={handlePrev} />
      case 2: return <MaterialParamsForm initialValues={designParams.materialParams} onNext={handleNext} onPrev={handlePrev} />
      case 3: return <LoadParamsForm initialValues={designParams.loadParams} onNext={handleNext} onPrev={handlePrev} />
      case 4: return <DesignRequirementsForm initialValues={designParams.designRequirements} onNext={handleNext} onPrev={handlePrev} />
      case 5: return <ParameterSummary params={designParams} onEdit={(step) => setCurrentStep(step)} onConfirm={handleStartDesign} onPrev={handlePrev} />
      default: return null
    }
  }

  return (
    <div className="design-page">
      {/* 左侧步骤导航 */}
      <div className="design-sidebar">
        <div className="sidebar-title">设计流程</div>
        {steps.map((step, i) => (
          <button
            key={step.key}
            className={`sidebar-step ${i === currentStep ? 'active' : ''} ${i < currentStep ? 'done' : ''}`}
            onClick={() => { if (i <= currentStep) setCurrentStep(i) }}
            disabled={i > currentStep}
            aria-current={i === currentStep ? 'step' : undefined}
          >
            <div className="step-number">
              {i < currentStep ? '✓' : String(i + 1).padStart(2, '0')}
            </div>
            <div>
              <span className="step-label">{step.title}</span>
            </div>
          </button>
        ))}

        {/* 进度指示 */}
        <div className="sidebar-progress">
          <div className="sidebar-progress-label">
            <span>完成进度</span>
            <span className="sidebar-progress-pct">
              {Math.round((currentStep / (steps.length - 1)) * 100)}%
            </span>
          </div>
          <div className="sidebar-progress-bar">
            <div
              className="sidebar-progress-fill"
              style={{ width: `${(currentStep / (steps.length - 1)) * 100}%` }}
            />
          </div>
        </div>
      </div>

      {/* 右侧表单 */}
      <div className="design-main">
        {renderStepContent()}
      </div>
    </div>
  )
}

export default DesignPage
