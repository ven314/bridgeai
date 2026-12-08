"""
拱桥专用图纸

为什么需要单独实现
──────────────────
通用 ElevationDrawing 是按梁桥写的：
    · 主梁是水平直线
    · 桥墩是竖向构件
    · 支座画在梁墩之间

对拱桥套用这套画法会得到**完全错误的图**：
    实测 v3.10.0，100m 拱桥画成一条水平直线梁 + 一个桥台，
    图上没有任何拱，且图幅溢出被裁切。

拱桥的正确画法
──────────────
    ① 拱轴线（抛物线）
    ② 拱圈（沿拱轴的双线，中间是截面高度）
    ③ 拱脚（起拱线与基础相接）
    ④ 拱顶
    ⑤ 桥面系（立柱连接拱与桥面）
    ⑥ 拱座基础

Drawing 接口说明
────────────────
    Drawing(sheet="A2", scale=100)   scale 是比例分母
    model_to_paper(x, y, ox, oy)     模型 mm → 图纸 mm
    line/rect/polygon/circle/path/text/dim_h/dim_v/leader/hatch
    render()                         返回 SVG 字符串

模型坐标单位统一用 mm（工程制图惯例），故跨径要乘 1000。
"""

import math
from typing import Dict, Any, List, Optional

from app.services.drafting.base import (
    Drawing, SHEETS, TITLE_BLOCK_WIDTH, TITLE_BLOCK_HEIGHT,
)


class ArchElevationDrawing:
    """
    拱桥立面图（B-01A）

    图幅：A2（594×420 mm）
    比例：按跨径自动选取标准比例
    """

    def __init__(self, request, arch_params: Optional[Dict] = None):
        self.req = request
        self.b = request.basicParams

        # 基本参数（模型坐标，单位 m，绘图时转 mm）
        self.span = float(self.b.totalLength or 100.0)
        self.deck_width = float(self.b.deckWidth or 12.0)

        # 矢跨比 1:5
        self.rise_ratio = 0.2
        self.rise = self.span * self.rise_ratio

        # 拱圈高度（按跨径推定，参考 100m 拱桥 ≈ 2.2m）
        self.arch_depth = max(1.0, self.span / 45.0)

        # 桥面标高：拱顶 + 立柱最小高度
        self.deck_level = self.rise + self.arch_depth + 2.0

        # 基础深度
        self.found_depth = 8.0

        if arch_params:
            self.rise = float(arch_params.get("rise", self.rise))
            self.rise_ratio = self.rise / self.span
            self.deck_level = self.rise + self.arch_depth + 2.0

    # ── 几何 ────────────────────────────────────────────────

    def _arch_y(self, x: float) -> float:
        """抛物线拱轴纵坐标（起拱线为 0），x 单位 m"""
        L, f = self.span, self.rise
        if L <= 0:
            return 0.0
        return 4.0 * f * x * (L - x) / (L * L)

    def _pick_scale(self, sheet: str = "A2") -> int:
        """
        按跨径与结构高度选标准比例（1:N）

        ⚠ 必须同时满足宽高两个方向
        ──────────────────────────
        初版只检查宽度（L/N ≤ 460），
        结果 100m 拱桥取 1:250 时宽度 400mm 通过，
        但结构高度（桥面 24.2m + 基础 8m = 32.2m）在 1:250 下
        占 129mm，加上标注空间后溢出图幅。

        正确做法：按实际图幅的绘图区尺寸计算可用空间。
        """
        sh = SHEETS.get(sheet.upper(), SHEETS["A2"])

        # 可用绘图区：去掉装订边、右边距、标题栏与上下标注空间
        avail_w = (sh.width - sh.marginLeft - sh.marginRight
                   - 60)          # 左右标注空间
        avail_h = (sh.height - sh.marginTop - sh.marginBottom
                   - TITLE_BLOCK_HEIGHT - 30)   # 标题栏与上下标注

        L_mm = self.span * 1000.0
        H_mm = (self.deck_level + self.found_depth) * 1000.0

        for n in (50, 75, 100, 150, 200, 250, 300, 400, 500,
                  600, 750, 1000, 1500, 2000):
            if L_mm / n <= avail_w and H_mm / n <= avail_h:
                return n
        return 2000

    # ── 绘制 ────────────────────────────────────────────────

    def render(self, sheet: str = "A2") -> str:
        scale = self._pick_scale(sheet)

        d = Drawing(
            sheet=sheet,
            scale=scale,
            title="拱桥总体布置图",
            subtitle=f"1:{scale}",
        )

        # ── 模型原点在图纸上的位置 ──
        #
        # 坐标约定（重要）
        # ────────────────
        # Drawing 内部：图纸坐标 y 向上为正，_flip() 负责转成 SVG 的 y 向下。
        # model_to_paper(x, y, ox, oy) = (ox + x/scale, oy + y/scale)
        # 即：模型原点 (0,0) 落在图纸的 (ox, oy)，y 方向一致（向上为正）。
        #
        # 起拱线（模型 y=0）应位于：
        #   oy = 图纸底部 + 基础深度占用的高度 + 下方标注空间
        #
        # 结构总高 = 桥面标高 + 基础深度
        struct_top_mm = (self.deck_level + 4.0) * 1000.0
        struct_bot_mm = -self.found_depth * 1000.0
        struct_h_paper = (struct_top_mm - struct_bot_mm) / scale

        # 垂直居中
        avail_h = d.plotTop - d.plotBottom - TITLE_BLOCK_HEIGHT - 30
        y_center = d.plotBottom + TITLE_BLOCK_HEIGHT + 15 + avail_h / 2
        oy = y_center - (struct_top_mm + struct_bot_mm) / 2 / scale

        # 水平居中
        struct_w_paper = self.span * 1000.0 / scale
        avail_w = d.plotRight - d.plotLeft - 60
        ox = d.plotLeft + 30 + max(0.0, (avail_w - struct_w_paper) / 2)

        def P(x_m: float, y_m: float):
            """模型(m) → 图纸(mm)"""
            return d.model_to_paper(x_m * 1000.0, y_m * 1000.0, ox, oy)

        # ── 图框与标题栏 ──
        d._draw_frame()
        d._draw_title_block({
            "project": self.req.projectInfo.projectName or "未命名工程",
            "number": "B-01A",
        })

        # ── 起拱线（地面）──
        g1 = P(-self.span * 0.04, 0.0)
        g2 = P(self.span * 1.04, 0.0)
        d.line(g1[0], g1[1], g2[0], g2[1], style="dashed")

        # ── 拱圈（内外两条曲线 + 填充）──
        n_seg = 80
        inner_pts = []
        outer_pts = []

        for i in range(n_seg + 1):
            x = self.span * i / n_seg
            y = self._arch_y(x)
            inner_pts.append(P(x, y))
            outer_pts.append(P(x, y + self.arch_depth))

        # 填充（先画，避免遮住轮廓线）
        fill_pts = inner_pts + list(reversed(outer_pts))
        d.polygon(fill_pts, fill="#e8eef5", stroke="none")

        # 轮廓
        #
        # ⚠ path() 与 polygon() 的 y 轴处理不同
        # ──────────────────────────────────
        # polygon() 内部调用 _flip(y)，接收「图纸坐标」（y 向上）
        # path()    不翻转，要求调用者传入「SVG 坐标」（y 向下）
        #
        # 混用会导致轮廓与填充上下颠倒（实测：填充正确，轮廓翻到下方）。
        # 这里统一用 polygon() 画轮廓（close=False 即为折线），
        # 避免两套坐标系混用。
        d.polygon(inner_pts, fill="none", stroke="#000000",
                  style="thick", close=False)
        d.polygon(outer_pts, fill="none", stroke="#000000",
                  style="thick", close=False)

        # 拱脚封口
        for x in (0.0, self.span):
            y0 = self._arch_y(x)
            pa = P(x, y0)
            pb = P(x, y0 + self.arch_depth)
            d.line(pa[0], pa[1], pb[0], pb[1], style="thick")

        # ── 桥面系 ──
        deck_top = self.deck_level
        deck_bot = self.deck_level - 1.2

        p1 = P(-self.span * 0.04, deck_top)
        p2 = P(self.span * 1.04, deck_top)
        d.line(p1[0], p1[1], p2[0], p2[1], style="thick")

        p3 = P(-self.span * 0.04, deck_bot)
        p4 = P(self.span * 1.04, deck_bot)
        d.line(p3[0], p3[1], p4[0], p4[1], style="medium")

        # 立柱
        n_post = max(5, int(self.span / 12))
        for i in range(1, n_post):
            x = self.span * i / n_post
            y_arch_top = self._arch_y(x) + self.arch_depth
            if deck_bot - y_arch_top < 0.4:
                continue
            pa = P(x, y_arch_top)
            pb = P(x, deck_bot)
            d.line(pa[0], pa[1], pb[0], pb[1], style="medium")

        # ── 拱座基础 ──
        bw = max(4.0, self.span * 0.06)
        for x_spring in (0.0, self.span):
            x0 = x_spring - bw / 2
            pa = P(x0, -self.found_depth)
            pb = P(x0 + bw, 0.0)
            d.rect(pa[0], pa[1], pb[0] - pa[0], pb[1] - pa[1],
                   style="thick", fill="#f2f2f2")
            d.hatch(pa[0], pa[1], pb[0] - pa[0], pb[1] - pa[1],
                    spacing=4.0, angle=45)

        # ── 尺寸标注 ──
        # 注意：dim_h / dim_v 接收的是**图纸坐标**，不是模型坐标
        # 跨径（起拱线下方）
        gx1 = P(0.0, 0.0)
        gx2 = P(self.span, 0.0)
        d.dim_h(gx1[0], gx2[0], gx1[1] - 12,
                f"L = {self.span:.0f} m")

        # 矢高（拱顶到起拱线）
        xm = self.span / 2
        pa = P(xm, 0.0)
        pb = P(xm, self.rise)
        d.dim_v(pa[1], pb[1], pa[0] - 16,
                f"f = {self.rise:.1f} m")

        # 拱圈高度
        xq = self.span * 0.20
        yq = self._arch_y(xq)
        pa2 = P(xq, yq)
        pb2 = P(xq, yq + self.arch_depth)
        d.dim_v(pa2[1], pb2[1], pa2[0] - 12,
                f"{self.arch_depth*1000:.0f}")

        # ── 文字引线标注 ──
        pt = P(xm, self.rise + self.arch_depth)
        d.leader(pt[0], pt[1], pt[0] + 18, pt[1] + 14, "拱顶")

        ps = P(self.span * 0.03, 0.0)
        d.leader(ps[0], ps[1], ps[0] - 20, ps[1] - 10, "拱脚")

        pa3 = P(self.span * 0.30,
                self._arch_y(self.span * 0.30) + self.arch_depth / 2)
        d.leader(pa3[0], pa3[1], pa3[0] + 16, pa3[1] + 20, "拱圈")

        xp = self.span * 0.38
        yp = (self._arch_y(xp) + self.arch_depth + deck_bot) / 2
        pp = P(xp, yp)
        d.leader(pp[0], pp[1], pp[0] - 16, pp[1] + 16, "立柱")

        # ── 说明 ──
        nx, ny = P(0.0, -self.found_depth - 8.0)
        d.text(nx, ny,
               f"拱轴线：抛物线   矢跨比 1:{1/self.rise_ratio:.1f}   "
               f"拱圈高 {self.arch_depth:.2f} m（等截面简化）",
               size=2.6)

        # 比例尺
        d.draw_scale_bar(d.plotLeft + 45, d.plotBottom + 18, 5.0)

        return d.render()

    def metadata(self) -> Dict[str, Any]:
        """
        元数据

        ⚠ 字段必须与 ElevationDrawing 保持一致
        ────────────────────────────────────
        前端按统一字段读取（code / name / sheet / bridgeType ...），
        若拱桥返回不同的键（如 title 而非 name），
        界面上会显示空白。
        """
        return {
            # 与 ElevationDrawing 一致的键
            "code": "B-01A",
            "name": "拱桥总体布置图",
            "sheet": "A2",
            "spans": [self.span],
            "totalLength": self.span,
            "bridgeType": "拱桥",
            "girderType": "钢筋混凝土拱圈",
            # 拱桥特有
            "span": self.span,
            "rise": round(self.rise, 2),
            "riseRatio": round(self.rise_ratio, 4),
            "archDepth": round(self.arch_depth, 2),
            "deckLevel": round(self.deck_level, 2),
            "scale": f"1:{self._pick_scale('A2')}",
        }

    def is_applicable(self) -> bool:
        bt = (self.b.bridgeType or [""])[0]
        return bt == "ARCH"
