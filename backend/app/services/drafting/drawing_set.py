"""
图纸集 PDF 导出

功能
────
把三张施工图合并为一个 PDF 文件，并加封面与目录，
形成可直接交付的「图纸集」。

结构
────
    第 1 页：封面（项目信息、图纸清单、编制说明）
    第 2 页：目录
    第 3~5 页：B-01 总体布置图、B-02 横断面、B-03 配筋图

为什么需要封面与目录
────────────────────
工程图纸交付时，一套图必须有封面（项目名、图号、编制单位、日期）
和目录（图号索引），否则无法归档。这是制图管理的基本要求
（GB/T 10609.1 对图样目录有规定）。

实现
────
    · 封面/目录用 reportlab 直接绘制（文字为主）
    · 图纸页由 SvgToPdf 转换
    · 用 pypdf 合并
"""

import io
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

from app.services.drafting.svg_pdf import SvgToPdf, _ensure_font
from app.models.bridge import BridgeDesignRequest


BRIDGE_NAMES = {
    "SIMPLY_SUPPORTED": "简支梁桥",
    "CONTINUOUS": "连续梁桥",
    "RIGID_FRAME": "刚构桥",
    "CABLE_STAYED": "斜拉桥",
    "SUSPENSION": "悬索桥",
    "ARCH": "拱桥",
}


class DrawingSetPdf:
    """
    图纸集 PDF 生成器
    """

    def __init__(self, request: BridgeDesignRequest, drawings: List[Dict[str, Any]]):
        """
        参数：
            request : 设计请求（取项目信息）
            drawings: [{code, name, meta, svg}, ...]
        """
        self.req = request
        self.drawings = drawings
        self.font = _ensure_font()

    # ── 封面 ────────────────────────────────────────────────

    def _cover_page(self) -> bytes:
        """生成封面页"""
        p = self.req.projectInfo
        b = self.req.basicParams
        d = self.req.designRequirements

        # A2 横向
        W, H = 594 * mm, 420 * mm
        buf = io.BytesIO()
        c = pdfcanvas.Canvas(buf, pagesize=(W, H))

        # 外框
        c.setStrokeColor(HexColor("#1a365d"))
        c.setLineWidth(2.5)
        c.rect(20 * mm, 20 * mm, W - 40 * mm, H - 40 * mm)

        # 内框
        c.setLineWidth(0.6)
        c.rect(24 * mm, 24 * mm, W - 48 * mm, H - 48 * mm)

        # 标题
        c.setFillColor(HexColor("#0d47a1"))
        c.setFont(self.font, 30)
        c.drawCentredString(W / 2, H - 85 * mm, "桥 梁 工 程 施 工 图")

        c.setFont(self.font, 16)
        c.setFillColor(HexColor("#2d3748"))
        c.drawCentredString(W / 2, H - 105 * mm, "（方案设计阶段）")

        # 分隔线
        c.setStrokeColor(HexColor("#2b6cb0"))
        c.setLineWidth(1.2)
        c.line(W / 2 - 90 * mm, H - 112 * mm, W / 2 + 90 * mm, H - 112 * mm)

        # 项目信息
        bridge_type = BRIDGE_NAMES.get(
            (b.bridgeType or ["SIMPLY_SUPPORTED"])[0], "桥梁"
        )
        info_lines = [
            ("工　程　名　称", p.projectName or "未命名"),
            ("建　设　地　点", p.location or "—"),
            ("桥　梁　类　型", bridge_type),
            ("跨　径　布　置", f"{b.totalLength or 0:.1f} m"),
            ("桥　面　宽　度", f"{b.deckWidth or 0:.1f} m"),
            ("设 计 使 用 年 限", f"{d.designLife or 100} 年"),
        ]

        y = H - 140 * mm
        for label, value in info_lines:
            c.setFont(self.font, 13)
            c.setFillColor(HexColor("#5b6b7c"))
            c.drawString(140 * mm, y, label)

            c.setFillColor(HexColor("#1a202c"))
            c.setFont(self.font, 13)
            c.drawString(230 * mm, y, "：")
            c.drawString(240 * mm, y, str(value))
            y -= 14 * mm

        # 图纸清单
        c.setFillColor(HexColor("#2d3748"))
        c.setFont(self.font, 14)
        c.drawString(140 * mm, y - 6 * mm, "本 册 图 纸：")

        y2 = y - 18 * mm
        for i, dwg in enumerate(self.drawings, 1):
            c.setFont(self.font, 12)
            c.setFillColor(HexColor("#2b6cb0"))
            c.drawString(150 * mm, y2, f"{i}.　{dwg['code']}")

            c.setFillColor(HexColor("#1a202c"))
            c.drawString(180 * mm, y2, dwg["name"])

            c.setFillColor(HexColor("#718096"))
            c.setFont(self.font, 10)
            c.drawString(340 * mm, y2, f"图幅 {dwg.get('meta', {}).get('sheet', 'A2')}")
            y2 -= 11 * mm

        # 编制信息
        now = datetime.now()
        c.setFont(self.font, 11)
        c.setFillColor(HexColor("#4a5568"))
        c.drawString(60 * mm, 48 * mm,
                     f"编制单位：{p.designCompany or 'BridgeAI 桥梁智能设计系统'}")
        c.drawString(60 * mm, 40 * mm,
                     f"编制日期：{now.strftime('%Y 年 %m 月 %d 日')}")

        # 右下声明
        c.setFont(self.font, 9)
        c.setFillColor(HexColor("#a0aec0"))
        c.drawRightString(W - 60 * mm, 42 * mm,
                          "本套图纸由 BridgeAI 自动生成，用于方案设计阶段")
        c.drawRightString(W - 60 * mm, 36 * mm,
                          "施工图设计须由具备资质的设计单位完成")

        c.showPage()
        c.save()
        return buf.getvalue()

    # ── 目录 ────────────────────────────────────────────────

    def _toc_page(self) -> bytes:
        """生成目录页"""
        W, H = 594 * mm, 420 * mm
        buf = io.BytesIO()
        c = pdfcanvas.Canvas(buf, pagesize=(W, H))

        # 外框
        c.setStrokeColor(HexColor("#1a365d"))
        c.setLineWidth(2.0)
        c.rect(20 * mm, 20 * mm, W - 40 * mm, H - 40 * mm)

        # 标题
        c.setFillColor(HexColor("#0d47a1"))
        c.setFont(self.font, 22)
        c.drawCentredString(W / 2, H - 55 * mm, "图 纸 目 录")

        c.setStrokeColor(HexColor("#cbd5e0"))
        c.setLineWidth(0.8)
        c.line(40 * mm, H - 62 * mm, W - 40 * mm, H - 62 * mm)

        # 表头
        y = H - 80 * mm
        c.setFont(self.font, 12)
        c.setFillColor(HexColor("#4a5568"))
        c.drawString(50 * mm, y, "序号")
        c.drawString(80 * mm, y, "图号")
        c.drawString(130 * mm, y, "图纸名称")
        c.drawString(360 * mm, y, "图幅")
        c.drawString(410 * mm, y, "页码")
        c.drawString(460 * mm, y, "备注")

        c.setStrokeColor(HexColor("#e2e8f0"))
        c.line(45 * mm, y - 3 * mm, W - 45 * mm, y - 3 * mm)

        # 目录行
        y -= 14 * mm
        for i, dwg in enumerate(self.drawings, 1):
            c.setFont(self.font, 12)
            c.setFillColor(HexColor("#1a202c"))
            c.drawString(50 * mm, y, str(i))
            c.drawString(80 * mm, y, dwg["code"])
            c.drawString(130 * mm, y, dwg["name"])
            c.drawString(360 * mm, y, dwg.get("meta", {}).get("sheet", "A2"))
            c.drawString(410 * mm, y, str(i + 2))  # 封面1 + 目录1 = 2 页
            c.setFillColor(HexColor("#718096"))
            c.setFont(self.font, 10)
            c.drawString(460 * mm, y, "方案阶段")
            y -= 12 * mm

            c.setStrokeColor(HexColor("#f0f3f7"))
            c.setLineWidth(0.4)
            c.line(45 * mm, y + 4 * mm, W - 45 * mm, y + 4 * mm)

        # 说明
        c.setFont(self.font, 10)
        c.setFillColor(HexColor("#718096"))
        notes = [
            "说明：",
            "1. 本册图纸共 " + str(len(self.drawings)) + " 张，另附封面与本目录。",
            "2. 图纸按 GB/T 14689（图幅）、GB/T 10609.1（标题栏）、GB/T 4458.4（尺寸标注）绘制。",
            "3. 图中尺寸除标高以 m 计外，其余均以 mm 计。",
            "4. 本套图纸为方案设计阶段成果，施工图阶段须补充构造详图与结构计算书。",
        ]
        ny = 90 * mm
        for n in notes:
            c.drawString(50 * mm, ny, n)
            ny -= 7 * mm

        c.showPage()
        c.save()
        return buf.getvalue()

    # ── 主入口 ──────────────────────────────────────────────

    def build(self, out_path: Optional[str] = None) -> bytes:
        """
        生成完整图纸集 PDF

        ── 图纸册分册 ──
        上部结构（B 系列）与下部结构（S 系列）分册，
        这是设计院的标准做法：
            第一册：总体与上部结构（B-01~B-03, D-01）
            第二册：下部结构（S-01~S-03）
        若不适用下部结构（如扩大基础无桩），自动跳过对应图。

        返回：PDF 字节流
        """
        from pypdf import PdfWriter, PdfReader

        writer = PdfWriter()

        # 封面
        cover_bytes = self._cover_page()
        cover_reader = PdfReader(io.BytesIO(cover_bytes))
        for page in cover_reader.pages:
            writer.add_page(page)

        # 目录
        toc_bytes = self._toc_page()
        toc_reader = PdfReader(io.BytesIO(toc_bytes))
        for page in toc_reader.pages:
            writer.add_page(page)

        # 图纸页
        for dwg in self.drawings:
            svg = dwg.get("svg", "")
            if not svg:
                continue
            conv = SvgToPdf(svg)
            pdf_buf = io.BytesIO()
            conv.convert(pdf_buf)
            pdf_buf.seek(0)

            reader = PdfReader(pdf_buf)
            for page in reader.pages:
                writer.add_page(page)

        # 元数据
        writer.add_metadata({
            "/Title": f"{self.req.projectInfo.projectName} - 桥梁工程施工图",
            "/Author": self.req.projectInfo.designCompany or "BridgeAI",
            "/Subject": "方案设计阶段施工图",
            "/Creator": "BridgeAI 桥梁智能设计系统",
        })

        out = io.BytesIO()
        writer.write(out)
        data = out.getvalue()

        if out_path:
            Path(out_path).write_bytes(data)

        return data
