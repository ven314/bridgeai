"""
图纸引擎

施工图与示意图的本质区别
────────────────────────
示意图只要"看起来像"，施工图必须满足制图规范：

    · 图幅与图框（GB/T 14689）
    · 标题栏（GB/T 10609.1）
    · 比例尺（GB/T 14690）
    · 线型与线宽（GB/T 4457.4）
    · 字体（GB/T 14691，工程字）
    · 尺寸标注（GB/T 4458.4）

本模块提供这些规范元素的绘制原语，具体图纸（纵剖面、横剖面、
配筋大样）在此基础上组装。

坐标系
──────
内部统一用「图纸坐标」：单位 mm，原点在图纸左下角。
这样打印时直接按 1:1 输出到 A3/A2 纸面即可。

    y ↑
      │
      │   ┌──────── 图框 ────────┐
      │   │                      │
      │   │      绘图区          │
      │   │                      │
      │   │  ┌────标题栏────┐    │
      │   └──┴──────────────┴────┘
      └──────────────────────────→ x

比例
────
绘图区内的结构按 scale 缩放（如 1:100 表示图上 1mm = 实际 100mm）。
标注文字始终按图纸尺寸绘制（不随比例缩放），这是制图的基本要求。
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# ══════════════════════════════════════════════════════════════
# 图幅（GB/T 14689）
# ══════════════════════════════════════════════════════════════

@dataclass
class SheetSize:
    """图幅尺寸（mm）"""
    name: str
    width: float
    height: float
    # 图框左边距（装订边）
    marginLeft: float = 25
    marginRight: float = 5
    marginTop: float = 5
    marginBottom: float = 5


SHEETS = {
    "A0": SheetSize("A0", 1189, 841),
    "A1": SheetSize("A1", 841, 594),
    "A2": SheetSize("A2", 594, 420),
    "A3": SheetSize("A3", 420, 297),
    "A4": SheetSize("A4", 297, 210),
}

# 标题栏尺寸（GB/T 10609.1 简化）
TITLE_BLOCK_WIDTH = 180
TITLE_BLOCK_HEIGHT = 56

# 线宽（GB/T 4457.4，单位 mm）
LINE_WIDTHS = {
    "thick": 0.7,       # 主要可见轮廓线
    "medium": 0.35,     # 一般可见轮廓线
    "thin": 0.18,       # 尺寸线、剖面线、引出线
    "dashed": 0.18,     # 虚线（不可见轮廓）
    "centerline": 0.18, # 中心线、对称线
}


# ══════════════════════════════════════════════════════════════
# 绘图原语
# ══════════════════════════════════════════════════════════════

class Drawing:
    """
    SVG 图纸构建器

    用法：
        d = Drawing("A2", scale=100, title="...")
        d.line(x1, y1, x2, y2, "thick")
        d.rect(x, y, w, h)
        d.text(x, y, "...")
        svg = d.render()
    """

    def __init__(
        self,
        sheet: str = "A2",
        scale: float = 100.0,
        title: str = "",
        subtitle: str = "",
        showBorder: bool = True,
    ):
        """
        参数：
            sheet   : 图幅代号 A0~A4
            scale   : 比例分母，如 100 表示 1:100
            title   : 图名
            subtitle: 副标题
        """
        self.sheet = SHEETS.get(sheet.upper(), SHEETS["A2"])
        self.scale = max(scale, 1.0)
        self.title = title
        self.subtitle = subtitle
        self.showBorder = showBorder

        self.elements: List[str] = []
        self.defs: List[str] = []

        # 绘图区（图框内边界）
        self.plotLeft = self.sheet.marginLeft
        self.plotRight = self.sheet.width - self.sheet.marginRight
        self.plotBottom = self.sheet.marginBottom
        self.plotTop = self.sheet.height - self.sheet.marginTop

        # 绘图区尺寸
        self.plotW = self.plotRight - self.plotLeft
        self.plotH = self.plotTop - self.plotBottom

        # 视图偏移（由 set_view 设定）
        self._vx = 0.0
        self._vy = 0.0

    # ── 坐标变换 ────────────────────────────────────────────

    def set_view(self, cx: float, cy: float) -> None:
        """设置视图中心（图纸坐标）"""
        self._vx = cx
        self._vy = cy

    def model_to_paper(self, x: float, y: float, ox: float = 0, oy: float = 0) -> Tuple[float, float]:
        """
        模型坐标（mm，实际尺寸）→ 图纸坐标（mm）

        ox, oy 为模型坐标原点在图纸上的位置。
        """
        return (ox + x / self.scale, oy + y / self.scale)

    # ── 基本图元 ────────────────────────────────────────────

    def line(
        self,
        x1: float, y1: float, x2: float, y2: float,
        style: str = "thin",
        color: str = "#000000",
        dash: Optional[str] = None,
    ) -> None:
        """直线"""
        w = LINE_WIDTHS.get(style, 0.18)
        d = dash
        if style == "dashed":
            d = "4 2"
        elif style == "centerline":
            d = "12 2 2 2"
        dashAttr = f' stroke-dasharray="{d}"' if d else ""
        self.elements.append(
            f'<line x1="{x1:.2f}" y1="{self._flip(y1):.2f}" '
            f'x2="{x2:.2f}" y2="{self._flip(y2):.2f}" '
            f'stroke="{color}" stroke-width="{w}" '
            f'stroke-linecap="round"{dashAttr}/>'
        )

    def rect(
        self,
        x: float, y: float, w: float, h: float,
        fill: str = "none",
        stroke: str = "#000000",
        style: str = "medium",
        dash: Optional[str] = None,
    ) -> None:
        """矩形（y 为下边缘）"""
        sw = LINE_WIDTHS.get(style, 0.35)
        dashAttr = f' stroke-dasharray="{dash}"' if dash else ""
        self.elements.append(
            f'<rect x="{x:.2f}" y="{self._flip(y + h):.2f}" '
            f'width="{w:.2f}" height="{h:.2f}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dashAttr}/>'
        )

    def polygon(
        self,
        points: List[Tuple[float, float]],
        fill: str = "none",
        stroke: str = "#000000",
        style: str = "medium",
        close: bool = True,
    ) -> None:
        """多边形"""
        if not points:
            return
        sw = LINE_WIDTHS.get(style, 0.35)
        pts = " ".join(f"{x:.2f},{self._flip(y):.2f}" for x, y in points)
        tag = "polygon" if close else "polyline"
        self.elements.append(
            f'<{tag} points="{pts}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{sw}" stroke-linejoin="round"/>'
        )

    def circle(
        self,
        cx: float, cy: float, r: float,
        fill: str = "none",
        stroke: str = "#000000",
        style: str = "medium",
        dash: Optional[str] = None,
    ) -> None:
        """圆（可选虚线，用于钢筋圈、中心线等）"""
        sw = LINE_WIDTHS.get(style, 0.35)
        dashAttr = f' stroke-dasharray="{dash}"' if dash else ""
        self.elements.append(
            f'<circle cx="{cx:.2f}" cy="{self._flip(cy):.2f}" r="{r:.2f}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dashAttr}/>'
        )

    def path(
        self,
        d: str,
        fill: str = "none",
        stroke: str = "#000000",
        style: str = "medium",
    ) -> None:
        """SVG 路径（坐标需调用者自行处理 y 翻转）"""
        sw = LINE_WIDTHS.get(style, 0.35)
        self.elements.append(
            f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
        )

    def text(
        self,
        x: float, y: float, s: str,
        size: float = 2.5,
        anchor: str = "middle",
        color: str = "#000000",
        weight: str = "normal",
        rotate: float = 0,
    ) -> None:
        """
        文字

        施工图字体按 GB/T 14691 用长仿宋，本实现用等宽无衬线替代。
        size 为字高（mm），常用：3.5（图名）、2.5（标注）、1.8（说明）。
        """
        tr = f' transform="rotate({-rotate} {x:.2f} {self._flip(y):.2f})"' if rotate else ""
        self.elements.append(
            f'<text x="{x:.2f}" y="{self._flip(y):.2f}" '
            f'font-size="{size}" text-anchor="{anchor}" '
            f'fill="{color}" font-weight="{weight}" '
            f'font-family="SimSun, Songti SC, serif"{tr}>{self._esc(s)}</text>'
        )

    # ── 尺寸标注 ────────────────────────────────────────────

    def dim_h(
        self,
        x1: float, x2: float, y: float,
        label: Optional[str] = None,
        size: float = 2.0,
        offset: float = 0,
    ) -> None:
        """
        水平尺寸标注

        按 GB/T 4458.4：尺寸线 + 两端斜线 + 尺寸数字。
        所有元素画在尺寸线**上方**（图纸坐标 y 增大方向），
        因为工程图的尺寸通常标在图形上方。
        """
        yy = y + offset
        # 尺寸线
        self.line(x1, yy, x2, yy, "thin")
        # 界线（向上引 2mm，指向被标注对象）
        self.line(x1, yy, x1, yy - 2, "thin")
        self.line(x2, yy, x2, yy - 2, "thin")
        # 斜线端部
        self.line(x1 - 0.8, yy - 0.8, x1 + 0.8, yy + 0.8, "thick")
        self.line(x2 - 0.8, yy - 0.8, x2 + 0.8, yy + 0.8, "thick")
        # 数字（在尺寸线上方）
        txt = label if label is not None else f"{abs(x2 - x1) * self.scale:.0f}"
        self.text((x1 + x2) / 2, yy + 2.6, txt, size)

    def dim_v(
        self,
        y1: float, y2: float, x: float,
        label: Optional[str] = None,
        size: float = 2.0,
        offset: float = 0,
    ) -> None:
        """垂直尺寸标注（尺寸线在左侧）"""
        xx = x + offset
        self.line(xx, y1, xx, y2, "thin")
        self.line(xx, y1, xx + 2, y1, "thin")
        self.line(xx, y2, xx + 2, y2, "thin")
        self.line(xx - 0.8, y1 - 0.8, xx + 0.8, y1 + 0.8, "thick")
        self.line(xx - 0.8, y2 - 0.8, xx + 0.8, y2 + 0.8, "thick")
        txt = label if label is not None else f"{abs(y2 - y1) * self.scale:.0f}"
        self.text(xx - 2, (y1 + y2) / 2, txt, size, rotate=90)

    def level_mark(
        self,
        x: float, y: float,
        elevation: float,
        size: float = 2.0,
    ) -> None:
        """
        标高标注

        按制图规范：三角形符号 + 标高数值（3 位小数）。
        三角尖端指向被标注面。
        """
        s = 2.2
        # 三角形
        self.polygon([
            (x - s / 2, y),
            (x + s / 2, y),
            (x, y + s * 0.87),
        ], fill="none", style="thin")
        # 引出线
        self.line(x + s / 2, y + s * 0.4, x + s / 2 + 14, y + s * 0.4, "thin")
        # 数值
        self.text(
            x + s / 2 + 1, y + s * 0.4 + 2.2,
            f"{elevation:+.3f}",
            size, anchor="start",
        )

    def leader(
        self,
        x1: float, y1: float,
        x2: float, y2: float,
        label: str,
        size: float = 2.0,
        anchor: str = "start",
    ) -> None:
        """
        引出标注（钢筋编号、材料说明等）

        规范：起点为实心小圆点，引线折向文字。
        """
        # 起点圆点
        self.circle(x1, y1, 0.45, fill="#000000", stroke="#000000", style="thin")
        # 引线
        self.line(x1, y1, x2, y2, "thin")
        # 水平段
        horiz = 10 if anchor == "start" else -10
        self.line(x2, y2, x2 + horiz, y2, "thin")
        # 文字
        self.text(
            x2 + horiz + (1 if anchor == "start" else -1),
            y2 + 2.0,
            label, size,
            anchor=anchor,
        )

    def hatch(
        self,
        x: float, y: float, w: float, h: float,
        angle: float = 45,
        spacing: float = 1.5,
        color: str = "#888888",
    ) -> None:
        """剖面线填充（混凝土剖面）"""
        self.defs.append(
            f'<pattern id="hatch{len(self.defs)}" patternUnits="userSpaceOnUse" '
            f'width="{spacing}" height="{spacing}" '
            f'patternTransform="rotate({angle})">'
            f'<line x1="0" y1="0" x2="0" y2="{spacing}" '
            f'stroke="{color}" stroke-width="0.15"/>'
            f'</pattern>'
        )
        pid = f"hatch{len(self.defs) - 1}"
        self.elements.append(
            f'<rect x="{x:.2f}" y="{self._flip(y + h):.2f}" '
            f'width="{w:.2f}" height="{h:.2f}" fill="url(#{pid})" '
            f'stroke="none"/>'
        )

    # ── 图框与标题栏 ────────────────────────────────────────

    def _draw_frame(self) -> None:
        """绘制图框"""
        s = self.sheet
        # 纸边界
        self.rect(0, 0, s.width, s.height, style="thin", stroke="#cccccc")
        # 图框
        self.rect(
            s.marginLeft,
            s.marginBottom,
            s.width - s.marginLeft - s.marginRight,
            s.height - s.marginBottom - s.marginTop,
            style="thick",
        )

    def _draw_title_block(self, extra: Optional[dict] = None) -> None:
        """绘制标题栏（右下角）"""
        s = self.sheet
        tw = TITLE_BLOCK_WIDTH
        th = TITLE_BLOCK_HEIGHT
        x0 = s.width - s.marginRight - tw
        y0 = s.marginBottom

        # 外框
        self.rect(x0, y0, tw, th, style="thick")

        # 分格
        row1 = y0 + th * 0.55   # 上排下边线
        self.line(x0, row1, x0 + tw, row1, "medium")

        # 竖分隔（上排分 4 格）
        for i in range(1, 4):
            xx = x0 + tw * i / 4
            self.line(xx, row1, xx, y0 + th, "thin")

        # 下排分格
        col2 = x0 + tw * 0.45
        col3 = x0 + tw * 0.70
        self.line(col2, y0, col2, row1, "thin")
        self.line(col3, y0, col3, row1, "thin")

        # 内容
        # 上排：图名（跨 2 格）+ 项目名 + 图号
        self.text(x0 + tw * 0.25, y0 + th * 0.78, self.title[:16],
                  3.5, weight="bold")
        self.text(x0 + tw * 0.62, y0 + th * 0.88, self.subtitle[:14] if self.subtitle else "",
                  2.2)
        self.text(x0 + tw * 0.62, y0 + th * 0.70, "BridgeAI 自动生成",
                  1.8, color="#888888")

        # 下排：设计/校核/审核/日期/比例/图号
        y_lbl = y0 + th * 0.30
        y_val = y0 + th * 0.12
        cells = [
            (0.075, "设计", ""),
            (0.32, "校核", ""),
            (0.575, "审核", ""),
            (0.85, "日期", ""),
        ]
        for frac, lbl, val in cells:
            self.text(x0 + tw * frac, y_lbl, lbl, 1.8, color="#666666")
            self.text(x0 + tw * frac, y_val, val or "—", 2.0)

        # 比例
        self.line(x0 + tw * 0.45, y0 + th * 0.28, x0 + tw, y0 + th * 0.28, "thin")
        self.text(x0 + tw * 0.545, y0 + th * 0.17, "比例", 1.8,
                  anchor="middle", color="#666666")
        self.text(x0 + tw * 0.545, y0 + th * 0.07, f"1:{int(self.scale)}", 2.4,
                  anchor="middle", weight="bold")

        self.text(x0 + tw * 0.775, y0 + th * 0.17, "图号", 1.8,
                  anchor="middle", color="#666666")
        self.text(x0 + tw * 0.775, y0 + th * 0.07,
                  (extra or {}).get("drawingNo", "—"), 2.2, anchor="middle")

    def draw_scale_bar(
        self,
        x: float, y: float,
        model_length: float = 5000.0,
    ) -> None:
        """
        比例尺（图形比例尺）

        施工图习惯附比例尺，避免图纸缩印后比例失真。
        """
        bar_len = model_length / self.scale
        segs = 5
        seg_w = bar_len / segs

        for i in range(segs):
            fill = "#000000" if i % 2 == 0 else "#ffffff"
            self.rect(x + i * seg_w, y, seg_w, 1.2, fill=fill, style="thin")

        # 刻度标注
        for i in range(segs + 1):
            self.text(x + i * seg_w, y - 3.2,
                      f"{i * model_length / segs / 1000:.1f}", 1.6)

        self.text(x + bar_len / 2, y - 6.5, "比例尺 (m)", 1.6)

    # ── 输出 ────────────────────────────────────────────────

    def _flip(self, y: float) -> float:
        """SVG 的 y 轴向下，需翻转"""
        return self.sheet.height - y

    @staticmethod
    def _esc(s: str) -> str:
        """XML 转义"""
        return (s.replace("&", "&amp;")
                 .replace("<", "&lt;")
                 .replace(">", "&gt;")
                 .replace('"', "&quot;"))

    def render(self, background: bool = True) -> str:
        """
        输出 SVG

        参数：
            background: 是否绘制白色背景（导出 PNG 时需要）
        """
        s = self.sheet

        frame = ''
        if self.showBorder:
            self._draw_frame()
            frame = "\n".join(self.elements[-2:]) if len(self.elements) >= 2 else ""

        defs = f"<defs>{''.join(self.defs)}</defs>" if self.defs else ""
        bg = (f'<rect x="0" y="0" width="{s.width}" height="{s.height}" '
              f'fill="#ffffff"/>') if background else ""

        body = "\n".join(self.elements)

        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{s.width}mm" height="{s.height}mm" '
            f'viewBox="0 0 {s.width} {s.height}">'
            f'{defs}{bg}{body}</svg>'
        )


# ══════════════════════════════════════════════════════════════
# 工具函数
# ══════════════════════════════════════════════════════════════

def pick_scale(required_mm: float, available_mm: float) -> float:
    """
    自动选择制图比例（仅按一个方向约束）

    从标准比例序列中选最小的、能放下的分母。
    标准比例（GB/T 14690）：1:10, 1:20, 1:25, 1:50, 1:100, 1:150,
                          1:200, 1:250, 1:300, 1:500, 1:1000
    """
    STANDARD = [10, 20, 25, 50, 100, 150, 200, 250, 300, 400,
                500, 600, 800, 1000, 1500, 2000, 2500, 5000]
    for s in STANDARD:
        if required_mm / s <= available_mm:
            return float(s)
    return float(STANDARD[-1])


def pick_scale_fitting(
    width_mm: float,
    height_mm: float,
    avail_w_mm: float,
    avail_h_mm: float,
) -> float:
    """
    自动选择制图比例（同时满足宽高约束）

    目标：让结构尽可能「填满」图面——即取满足约束的**最小**分母。
    分母越小，图上尺寸越大，图面利用越充分。

    参数：
        width_mm  : 结构实际宽度（mm）
        height_mm : 结构实际高度（mm）
        avail_w_mm: 图面可用宽度（mm）
        avail_h_mm: 图面可用高度（mm）

    返回：
        标准比例分母

    示例：
        30m 桥（30000mm）在 A2 上可用宽 520mm：
            1:50 → 600mm 放不下
            1:100 → 300mm 放得下，但只占 58% 宽度
            实际应选 1:100（标准序列中无 1:60~1:90 的常用档）

        若可用宽更大或桥更长，会自动调整。
    """
    STANDARD = [10, 20, 25, 50, 100, 150, 200, 250, 300, 400,
                500, 600, 800, 1000, 1500, 2000, 2500, 5000,
                7500, 10000]

    for s in STANDARD:
        if width_mm / s <= avail_w_mm and height_mm / s <= avail_h_mm:
            return float(s)

    return float(STANDARD[-1])


def fmt_mm(v: float, digits: int = 0) -> str:
    """格式化毫米数值"""
    return f"{v:.{digits}f}"


def fmt_elev(v: float) -> str:
    """格式化标高（3 位小数，带正负号）"""
    return f"{v:+.3f}"
