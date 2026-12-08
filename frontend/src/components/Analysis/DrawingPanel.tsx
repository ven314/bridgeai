import React, { useState, useEffect, useRef } from 'react'
import {
  Card, Row, Col, Button, Space, Tag, Alert, Segmented, Empty,
  Typography, Divider, Table, Spin, message,
} from 'antd'
import {
  FileImageOutlined, DownloadOutlined, ReloadOutlined,
  ExpandOutlined, CompressOutlined, FilePdfOutlined, FileExcelOutlined,
} from '@ant-design/icons'
import { drawingsApi } from '@/services/api'
import type { BridgeDesignParams } from '@/types/bridge'

const { Text } = Typography

// ══════════════════════════════════════════════════════════════
// 类型
// ══════════════════════════════════════════════════════════════

interface DrawingMeta {
  code: string
  name: string
  sheet: string
  [key: string]: unknown
}

interface RebarItem {
  mark: string
  spec: string
  shape: string
  count: number
  singleLength: number
  totalLength: number
  weight: number
}

interface RebarMeta extends DrawingMeta {
  totalRebarArea: number
  rebarRatio: number
  cover: number
  items: RebarItem[]
  totalWeight: number
  totalWeightTon: number
}

interface Props {
  params: BridgeDesignParams
}

// ══════════════════════════════════════════════════════════════
// 主面板
// ══════════════════════════════════════════════════════════════

const DrawingPanel: React.FC<Props> = ({ params }) => {
  const [loading, setLoading] = useState(false)
  const [sheet, setSheet] = useState('A2')
  const [active, setActive] = useState('B-01')
  const [svgs, setSvgs] = useState<Record<string, string>>({})
  const [metas, setMetas] = useState<DrawingMeta[]>([])
  const [error, setError] = useState<string | null>(null)
  const [zoomed, setZoomed] = useState(false)
  const [zoomFactor, setZoomFactor] = useState(100)
  const containerRef = useRef<HTMLDivElement>(null)

  const DRAWING_LIST = [
    { code: 'B-01', name: '桥梁总体布置图', desc: '纵剖面·跨径与标高', category: '上部结构' },
    { code: 'B-02', name: '桥梁标准横断面图', desc: '横剖面·桥宽与梁高', category: '上部结构' },
    { code: 'B-03', name: '主梁配筋图及钢筋表', desc: '配筋大样·钢筋明细', category: '上部结构' },
    { code: 'S-01', name: '桥墩配筋图', desc: '墩身立面·断面·钢筋表', category: '下部结构' },
    { code: 'S-02', name: '桩基大样图', desc: '桩身配筋·钢筋笼·声测管', category: '下部结构' },
    { code: 'S-03', name: '承台配筋图', desc: '平面·剖面·钢筋表', category: '下部结构' },
  ]

  const loadAll = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await drawingsApi.getAllDrawings(params, sheet) as {
        drawings: Array<{ code: string; name: string; meta: DrawingMeta; svg: string }>
      }
      const map: Record<string, string> = {}
      const metaList: DrawingMeta[] = []
      res.drawings.forEach(d => {
        map[d.code] = d.svg
        metaList.push(d.meta)
      })
      setSvgs(map)
      setMetas(metaList)
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      setError(err?.response?.data?.detail || err?.message || '图纸生成失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAll()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params, sheet])

  // 下载 SVG
  const downloadSvg = (code: string) => {
    const svg = svgs[code]
    if (!svg) {
      message.warning('图纸尚未生成')
      return
    }
    const blob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${code}-${DRAWING_LIST.find(d => d.code === code)?.name || 'drawing'}.svg`
    a.click()
    URL.revokeObjectURL(url)
    message.success('已下载 SVG，可用浏览器打开或打印为 PDF')
  }

  // 下载 DXF
  const [dxfLoading, setDxfLoading] = useState(false)

  const downloadDxf = async (which = 'all') => {
    setDxfLoading(true)
    try {
      const blob = await drawingsApi.getDxf(params, sheet, which)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${params.projectInfo?.projectName || 'bridge'}-施工图.dxf`
      a.click()
      URL.revokeObjectURL(url)
      message.success('DXF 已下载，可用 AutoCAD 打开编辑（R12 格式，兼容性最好）')
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      message.error(err?.response?.data?.detail || err?.message || 'DXF 生成失败')
    } finally {
      setDxfLoading(false)
    }
  }

  // 下载 PDF 图纸集
  const [pdfLoading, setPdfLoading] = useState(false)

  const downloadPdf = async () => {
    setPdfLoading(true)
    try {
      const blob = await drawingsApi.getDrawingSetPdf(params, sheet)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${params.projectInfo?.projectName || '桥梁工程'}-施工图.pdf`
      a.click()
      URL.revokeObjectURL(url)
      message.success('图纸集 PDF 已下载（封面 + 目录 + 3 张图纸，共 5 页）')
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } }; message?: string }
      message.error(err?.response?.data?.detail || err?.message || 'PDF 生成失败')
    } finally {
      setPdfLoading(false)
    }
  }

  // 下载全部 SVG
  const downloadAll = () => {
    DRAWING_LIST.forEach((d, i) => {
      setTimeout(() => downloadSvg(d.code), i * 300)
    })
  }

  const currentSvg = svgs[active]
  const currentMeta = metas.find(m => m.code === active)
  const rebarMeta = metas.find(m => m.code === 'B-03') as RebarMeta | undefined

  // 钢筋表列
  const rebarColumns = [
    { title: '编号', dataIndex: 'mark', key: 'mark', width: 60 },
    { title: '规格', dataIndex: 'spec', key: 'spec', width: 120 },
    { title: '形状', dataIndex: 'shape', key: 'shape' },
    {
      title: '根数', dataIndex: 'count', key: 'count', width: 80,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toLocaleString()}</span>,
    },
    {
      title: '单长 (m)', dataIndex: 'singleLength', key: 'singleLength', width: 90,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toFixed(2)}</span>,
    },
    {
      title: '总长 (m)', dataIndex: 'totalLength', key: 'totalLength', width: 100,
      render: (v: number) => <span style={{ fontFamily: 'var(--mono)' }}>{v.toLocaleString()}</span>,
    },
    {
      title: '总重 (kg)', dataIndex: 'weight', key: 'weight', width: 100,
      render: (v: number) => (
        <span style={{ fontFamily: 'var(--mono)', fontWeight: 550 }}>{v.toLocaleString()}</span>
      ),
    },
  ]

  return (
    <div>
      {/* 工具条 */}
      <div style={{
        display: 'flex', justifyContent: 'space-between',
        alignItems: 'center', marginBottom: 14, flexWrap: 'wrap', gap: 10,
      }}>
        <Space size={12}>
          <Text style={{ fontSize: 12, color: 'var(--c-text-3)' }}>图幅：</Text>
          <Segmented
            size="small"
            value={sheet}
            onChange={v => setSheet(v as string)}
            options={['A3', 'A2', 'A1']}
          />
          <Divider type="vertical" />
          <Text style={{ fontSize: 11, color: 'var(--c-text-3)' }}>
            按 GB/T 14689 图幅 · GB/T 10609.1 标题栏 · GB/T 4458.4 尺寸标注
          </Text>
        </Space>
        <Space>
          <Button size="small" icon={<ReloadOutlined />} loading={loading} onClick={loadAll}>
            重新生成
          </Button>
          <Button
            size="small"
            icon={<DownloadOutlined />}
            onClick={downloadAll}
            disabled={!Object.keys(svgs).length}
          >
            下载 SVG
          </Button>
          <Button
            size="small"
            icon={<FileExcelOutlined />}
            loading={dxfLoading}
            onClick={() => downloadDxf('all')}
          >
            导出 DXF
          </Button>
          <Button
            size="small"
            type="primary"
            icon={<FilePdfOutlined />}
            loading={pdfLoading}
            onClick={downloadPdf}
          >
            导出 PDF 图纸集
          </Button>
        </Space>
      </div>

      {error && (
        <Alert type="error" showIcon message="图纸生成失败" description={error}
               style={{ marginBottom: 16 }} />
      )}

      {/* 图纸目录（按专业分组） */}
      {['上部结构', '下部结构'].map(cat => {
        const items = DRAWING_LIST.filter(d => d.category === cat)
        const avail = items.filter(d => svgs[d.code])
        if (items.length === 0) return null

        return (
          <div key={cat} style={{ marginBottom: 14 }}>
            <div style={{
              fontSize: 11.5, fontWeight: 600, color: 'var(--c-text-2)',
              marginBottom: 8, display: 'flex', alignItems: 'center', gap: 8,
            }}>
              <span>{cat}</span>
              <Tag style={{ fontSize: 9.5 }}>
                {avail.length}/{items.length} 张
              </Tag>
            </div>
            <Row gutter={12}>
              {items.map(d => {
                const isActive = active === d.code
                const hasSvg = Boolean(svgs[d.code])
                return (
                  <Col span={8} key={d.code}>
                    <Card
                      size="small"
                      hoverable={hasSvg}
                      onClick={() => hasSvg && setActive(d.code)}
                      style={{
                        borderColor: isActive ? 'var(--c-primary)' : undefined,
                        borderWidth: isActive ? 2 : 1,
                        cursor: hasSvg ? 'pointer' : 'not-allowed',
                        opacity: hasSvg ? 1 : 0.55,
                      }}
                      className={isActive ? 'stat-accent-primary' : undefined}
                    >
                      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
                        <div style={{
                          width: 34, height: 34, borderRadius: 4,
                          background: isActive ? 'var(--c-primary)' : 'var(--c-surface-2)',
                          color: isActive ? '#fff' : 'var(--c-text-2)',
                          display: 'flex', alignItems: 'center', justifyContent: 'center',
                          flexShrink: 0,
                        }}>
                          <FileImageOutlined style={{ fontSize: 16 }} />
                        </div>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div style={{
                            fontSize: 12.5, fontWeight: 550, marginBottom: 2,
                            color: isActive ? 'var(--c-primary)' : 'var(--c-text)',
                          }}>
                            <Tag color={isActive ? 'blue' : 'default'}
                                 style={{ fontSize: 9, marginRight: 6 }}>
                              {d.code}
                            </Tag>
                            {d.name}
                          </div>
                          <div style={{ fontSize: 10.5, color: 'var(--c-text-3)' }}>
                            {d.desc}
                            <span style={{ marginLeft: 6 }}>
                              · {hasSvg ? '已生成' : (loading ? '生成中' : '不适用')}
                            </span>
                          </div>
                        </div>
                      </div>
                    </Card>
                  </Col>
                )
              })}
            </Row>
          </div>
        )
      })}

      {/* 图纸预览 */}
      <Card
        size="small"
        title={
          <span>
            {DRAWING_LIST.find(d => d.code === active)?.name}
            {currentMeta && (
              <Tag color="blue" style={{ marginLeft: 8, fontSize: 10 }}>
                {currentMeta.sheet}
              </Tag>
            )}
            {currentMeta && currentMeta.rebarRatio !== undefined && (
              <Tag color="green" style={{ marginLeft: 4, fontSize: 10 }}>
                配筋率 {(currentMeta.rebarRatio as number).toFixed(3)}%
              </Tag>
            )}
          </span>
        }
        extra={
          <Space>
            {zoomed && (
              <Segmented
                size="small"
                value={String(zoomFactor)}
                onChange={v => setZoomFactor(Number(v))}
                options={[
                  { label: '150%', value: '150' },
                  { label: '200%', value: '200' },
                  { label: '300%', value: '300' },
                ]}
              />
            )}
            <Button
              size="small"
              icon={zoomed ? <CompressOutlined /> : <ExpandOutlined />}
              onClick={() => setZoomed(z => !z)}
            >
              {zoomed ? '适应窗口' : '放大查看'}
            </Button>
            <Button
              size="small"
              icon={<DownloadOutlined />}
              onClick={() => downloadSvg(active)}
              disabled={!currentSvg}
            >
              下载本图
            </Button>
          </Space>
        }
        style={{ marginBottom: 16 }}
      >
        {loading ? (
          <div style={{ padding: '80px 0', textAlign: 'center' }}>
            <Spin tip="正在生成图纸…" size="large">
              <div style={{ height: 60 }} />
            </Spin>
          </div>
        ) : currentSvg ? (
          <div
            ref={containerRef}
            style={{
              background: '#fbfcfe',
              border: '1px solid var(--c-border)',
              borderRadius: 4,
              padding: 12,
              overflow: 'auto',
              maxHeight: zoomed ? 900 : 640,
              display: 'flex',
              justifyContent: 'center',
              alignItems: 'flex-start',
            }}
          >
            {/*
              SVG 缩放策略

              关键：SVG 自带 width/height（mm 单位）与 viewBox。
              若用 width:100% 缩放，宽高比不同会导致只显示局部。
              正确做法：让 SVG 保持自身宽高比，整体缩放到容器宽度。

              用 wrapper 的 aspect-ratio 由 SVG 自身的 viewBox 决定，
              并通过 [&>svg] 选择器强制内部 svg 为 100% 宽高。
            */}
            <div
              style={{
                width: zoomed ? `${zoomFactor}%` : '100%',
                maxWidth: zoomed ? 'none' : 1180,
                transition: 'width 0.2s',
                lineHeight: 0,
              }}
              className="drawing-svg-wrap"
              // SVG 由后端生成，内容为本系统可控的制图输出
              dangerouslySetInnerHTML={{ __html: currentSvg }}
            />
          </div>
        ) : (
          <Empty description="图纸尚未生成" />
        )}

        <div style={{
          marginTop: 10, fontSize: 11, color: 'var(--c-text-3)',
          lineHeight: 1.8,
        }}>
          <div>· SVG 为矢量格式，可无损缩放；打印时选择「实际大小」即为标准图幅。</div>
          <div>· 也可下载后用浏览器打开，按 Ctrl+P 打印为 PDF 归档。</div>
        </div>
      </Card>

      {/* 钢筋表（仅在 B-03 时显示） */}
      {active === 'B-03' && rebarMeta && (
        <Card
          size="small"
          title="钢筋明细表"
          extra={
            <Space size={16}>
              <Text style={{ fontSize: 11.5 }}>
                总重 <b style={{ fontFamily: 'var(--mono)', color: 'var(--c-primary)' }}>
                  {rebarMeta.totalWeightTon.toFixed(2)} t
                </b>
              </Text>
              <Text style={{ fontSize: 11.5, color: 'var(--c-text-3)' }}>
                配筋面积 {rebarMeta.totalRebarArea.toFixed(0)} mm²
              </Text>
            </Space>
          }
          style={{ marginBottom: 16 }}
        >
          <Table
            dataSource={rebarMeta.items}
            columns={rebarColumns}
            pagination={false}
            size="small"
            rowKey="mark"
            summary={() => (
              <Table.Summary.Row style={{ background: '#f0f7ff' }}>
                <Table.Summary.Cell index={0} colSpan={6}>
                  <b>钢筋总重合计</b>
                </Table.Summary.Cell>
                <Table.Summary.Cell index={6}>
                  <b style={{ fontFamily: 'var(--mono)' }}>
                    {rebarMeta.totalWeight.toLocaleString()} kg
                  </b>
                </Table.Summary.Cell>
              </Table.Summary.Row>
            )}
          />
          <div style={{
            marginTop: 10, fontSize: 11, color: 'var(--c-text-3)', lineHeight: 1.8,
          }}>
            钢筋表是「从图到料」的桥梁：施工单位按表下料，监理按表验收。
            单位重量按 0.00617×d² 计算，主筋锚固长度按 40d 计。
          </div>
        </Card>
      )}

      {/* 说明 */}
      <Card size="small" title="关于施工图">
        <div style={{ fontSize: 11.5, color: 'var(--c-text-2)', lineHeight: 1.9 }}>
          <div>
            <b>本套图纸包含三张：</b>总体布置图（纵剖面）、标准横断面、主梁配筋图。
            这三张是方案设计阶段的核心图纸，能表达桥梁的"骨架、断面、配筋"三个层面。
          </div>
          <Divider style={{ margin: '8px 0' }} />
          <div style={{ color: 'var(--c-text-3)' }}>
            <b>与施工图设计的差距：</b>
            <div>· 缺少构造详图（支座、伸缩缝、防撞护栏节点）</div>
            <div>· 缺少钢筋大样（弯折尺寸、焊接/搭接详图）</div>
            <div>· 缺少墩台、基础、桥面系的详细图纸</div>
            <div>· 标高与尺寸为估算值，未按实测地形调整</div>
            <div style={{ marginTop: 4 }}>
              本套图纸用于方案汇报与初步设计，施工图阶段应由设计单位按实测资料重新绘制。
            </div>
          </div>
        </div>
      </Card>

      {/* SVG 自适应样式 */}
      <style>{`
        .drawing-svg-wrap > svg {
          width: 100% !important;
          height: auto !important;
          display: block;
        }
      `}</style>
    </div>
  )
}

export default DrawingPanel
