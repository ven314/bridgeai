import React from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { Layout } from 'antd'
import DesignPage from './pages/DesignPage'
import ResultPage from './pages/ResultPage'
import packageInfo from '../package.json'
import './App.css'

const { Header, Content } = Layout

// 桥梁几何线条图标（SVG，专业）
const BridgeMark: React.FC = () => (
  <svg width="22" height="22" viewBox="0 0 22 22" fill="none" xmlns="http://www.w3.org/2000/svg">
    {/* 桥面 */}
    <line x1="2" y1="13" x2="20" y2="13" stroke="currentColor" strokeWidth="1.5" />
    {/* 桥塔 */}
    <line x1="7" y1="3" x2="7" y2="13" stroke="currentColor" strokeWidth="1.5" />
    <line x1="15" y1="3" x2="15" y2="13" stroke="currentColor" strokeWidth="1.5" />
    {/* 斜拉索 */}
    <line x1="7" y1="4" x2="2" y2="12" stroke="currentColor" strokeWidth="0.8" opacity="0.6" />
    <line x1="7" y1="4" x2="11" y2="12" stroke="currentColor" strokeWidth="0.8" opacity="0.6" />
    <line x1="15" y1="4" x2="11" y2="12" stroke="currentColor" strokeWidth="0.8" opacity="0.6" />
    <line x1="15" y1="4" x2="20" y2="12" stroke="currentColor" strokeWidth="0.8" opacity="0.6" />
    {/* 主缆 */}
    <path d="M2 13 Q11 6 20 13" stroke="currentColor" strokeWidth="1" opacity="0.5" fill="none" />
  </svg>
)

const App: React.FC = () => {
  return (
    <Layout className="app-layout">
      <Header className="app-header">
        <div className="logo">
          <div className="logo-icon"><BridgeMark /></div>
          <span className="logo-text">
            BridgeAI
            <span className="divider">/</span>
            <span className="subtitle">桥梁智能设计</span>
          </span>
        </div>
        <div className="header-menu">
          <span className="version">v{packageInfo.version}</span>
        </div>
      </Header>
      <Content className="app-content">
        <Routes>
          <Route path="/" element={<Navigate to="/design" replace />} />
          <Route path="/design" element={<DesignPage />} />
          <Route path="/result" element={<ResultPage />} />
        </Routes>
      </Content>
    </Layout>
  )
}

export default App
