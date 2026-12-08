"""
刚构桥专用图纸

为什么需要单独实现
──────────────────
刚构桥与连续梁桥的外观相似（都是多跨梁），但结构本质不同：

    连续梁桥：
        梁与墩之间有**支座**
        梁在支座上可以转动 → 温度变形自由
        墩只承受竖向力与水平力，不承受弯矩

    刚构桥：
        梁与墩**固结**（刚性连接）
        梁在墩顶不能转动 → 温度变形被约束
        墩承受弯矩，参与主梁受力

图纸上的关键区别
────────────────
    ① 墩梁连接处**不画支座符号**（连续梁要画）
    ② 墩顶与梁底**连续过渡**（无缝隙）
    ③ 墩身与梁同宽或接近（形成刚架）
    ④ 墩顶加粗/加强区（固结节点的构造）

若用连续梁的图画法，用户会看到一堆支座符号，
误以为这是连续梁桥。

绘制要点
────────
    · 主梁：沿桥纵向的矩形（梁高 girderHeight）
    · 桥墩：竖向矩形，与梁**共边**（无间隙）
    · 墩底：固结基础
    · 在墩梁节点处标注"固结"
"""

import math
from typing import Dict, Any, List, Optional

from app.services.drafting.base import (
    Drawing, SHEETS, TITLE_BLOCK_WIDTH, TITLE_BLOCK_HEIGHT,
)


class RigidFrameElevationDrawing:
    """
    刚构桥立面图（B-01B）

    图幅：A2
    比例：按总长与墩高自动选取
    """

    def __init__(self, request, frame_params: Optional[Dict] = None):
        self.req = request
        self.b = request.basicParams

        # 跨径布置
        self.spans = self._parse_spans()
        self.total_length = sum(self.spans)
        self.n_span = len(self.spans)

        # 梁与墩尺寸
        self.girder_h = float(self.b.girderHeight or 2.5)
        self.deck_w = float(self.b.deckWidth or 12.0)

        # 墩高（按跨径推定：刚构常用高墩吸收温度变形）
        self.pier_h = max(8.0, max(self.spans) * 0.30)

        # 墩宽（顺桥向）
        self.pier_w = max(1.5, max(self.spans) * 0.05)

        # 基础深度
        self.found_depth = 6.0

        if frame_params:
            self.pier_h = float(frame_params.get("pierHeight", self.pier_h))

    def _parse_spans(self) -> List[float]:
        """解析跨径布置"""
        total = float(self.b.totalLength or 60.0)
        n = int(getattr(self.b, "spanCount", 0) or 0)

        if n <= 0:
            st = getattr(self.b, "spanType", "single")
            n = 1 if st == "single" else max(2, int(round(total / 30)))

        return [total / n] * n

    def _pick_scale(self, sheet: str = "A2") -> int:
        sh = SHEETS.get(sheet.upper(), SHEETS["A2"])
        avail_w = (sh.width - sh.marginLeft - sh.marginRight - 60)
        avail_h = (sh.height - sh.marginTop - sh.marginBottom
                   - TITLE_BLOCK_HEIGHT - 30)

        L_mm = self.total_length * 1000.0
        H_mm = (self.pier_h + self.girder_h + self.found_depth) * 1000.0

        for n in (50, 75, 100, 150, 200, 250, 300, 400, 500,
                  600, 750, 1000, 1500, 2000, 3000):
            if L_mm / n <= avail_w and H_mm / n <= avail_h:
                return n
        return 3000

    def render(self, sheet: str = "A2") -> str:
        scale = self._pick_scale(sheet)

        d = Drawing(
            sheet=sheet,
            scale=scale,
            title="刚构桥总体布置图",
            subtitle=f"1:{scale}",
        )

        # 模型原点（左墩底）在图纸上的位置
        struct_top_mm = (self.pier_h + self.girder_h + 2.0) * 1000.0
        struct_bot_mm = -self.found_depth * 1000.0

        avail_h = d.plotTop - d.plotBottom - TITLE_BLOCK_HEIGHT - 30
        y_center = d.plotBottom + TITLE_BLOCK_HEIGHT + 15 + avail_h / 2
        oy = y_center - (struct_top_mm + struct_bot_mm) / 2 / scale

        struct_w_paper = self.total_length * 1000.0 / scale
        avail_w = d.plotRight - d.plotLeft - 60
        ox = d.plotLeft + 30 + max(0.0, (avail_w - struct_w_paper) / 2)

        def P(x_m: float, y_m: float):
            return d.model_to_paper(x_m * 1000.0, y_m * 1000.0, ox, oy)

        # ── 图框与标题栏 ──
        d._draw_frame()
        d._draw_title_block({
            "project": self.req.projectInfo.projectName or "未命名工程",
            "number": "B-01B",
        })

        deck_top = self.pier_h + self.girder_h
        deck_bot = self.pier_h

        # ── 主梁（整条，无断缝——刚构连续）──
        p1 = P(0.0, deck_bot)
        p2 = P(self.total_length, deck_top)
        d.rect(p1[0], p1[1], p2[0] - p1[0], p2[1] - p1[1],
               style="thick", fill="#e8eef5")

        # ── 桥墩（与梁共边，无间隙 = 固结）──
        pier_x = []
        acc = 0.0
        pier_x.append(0.0)
        for s in self.spans:
            acc += s
            pier_x.append(acc)

        for px in pier_x:
            x0 = px - self.pier_w / 2
            pa = P(x0, 0.0)
            pb = P(x0 + self.pier_w, deck_bot)   # 顶到梁底，无缝
            d.rect(pa[0], pa[1], pb[0] - pa[0], pb[1] - pa[1],
                   style="thick", fill="#f0f4f8")

            # 固结节点：墩顶加粗（构造加强区）
            cap_h = min(1.5, self.pier_h * 0.08)
            c0 = P(x0 - self.pier_w * 0.15, deck_bot - cap_h)
            c1 = P(x0 + self.pier_w * 1.15, deck_bot)
            d.rect(c0[0], c0[1], c1[0] - c0[0], c1[1] - c0[1],
                   style="thick", fill="#d8e2ec")

        # ── 基础 ──
        for px in pier_x:
            fw = self.pier_w * 2.0
            x0 = px - fw / 2
            pa = P(x0, -self.found_depth)
            pb = P(x0 + fw, 0.0)
            d.rect(pa[0], pa[1], pb[0] - pa[0], pb[1] - pa[1],
                   style="thick", fill="#f2f2f2")
            d.hatch(pa[0], pa[1], pb[0] - pa[0], pb[1] - pa[1],
                    spacing=4.0, angle=45)

        # ── 尺寸标注 ──
        # 各跨跨径
        acc = 0.0
        for i, s in enumerate(self.spans):
            a = P(acc, 0.0)
            b = P(acc + s, 0.0)
            d.dim_h(a[0], b[0], a[1] - 10,
                    f"{s:.0f}")
            acc += s

        # 总长
        a0 = P(0.0, 0.0)
        a1 = P(self.total_length, 0.0)
        d.dim_h(a0[0], a1[0], a0[1] - 18,
                f"L = {self.total_length:.0f} m")

        # 墩高
        pm = P(self.spans[0] / 2, 0.0)
        pm2 = P(self.spans[0] / 2, deck_bot)
        d.dim_v(pm[1], pm2[1], pm[0] - 14,
                f"H = {self.pier_h:.1f} m")

        # 梁高
        gl = P(self.spans[0] * 0.5, deck_bot)
        gl2 = P(self.spans[0] * 0.5, deck_top)
        d.dim_v(gl[1], gl2[1], gl[0] + 12,
                f"{self.girder_h*1000:.0f}")

        # ── 标注 ──
        # 固结节点（关键特征）
        pn = P(self.spans[0], deck_bot)
        d.leader(pn[0], pn[1], pn[0] + 16, pn[1] + 16, "墩梁固结")

        # 主梁
        pb = P(self.spans[0] * 0.5, deck_bot + self.girder_h * 0.5)
        d.leader(pb[0], pb[1], pb[0] - 14, pb[1] + 14, "主梁")

        # 桥墩
        pp = P(self.spans[0], self.pier_h * 0.5)
        d.leader(pp[0], pp[1], pp[0] - 16, pp[1] + 12, "桥墩")

        # ── 说明 ──
        nx, ny = P(0.0, -self.found_depth - 7.0)
        d.text(nx, ny,
               f"墩梁固结（无支座）    {self.n_span} 跨   "
               f"墩高 {self.pier_h:.1f} m   墩宽 {self.pier_w:.1f} m",
               size=2.6, anchor="start")

        # 比例尺
        d.draw_scale_bar(d.plotLeft + 45, d.plotBottom + 18, 5.0)

        return d.render()

    def metadata(self) -> Dict[str, Any]:
        """元数据（字段与 ElevationDrawing 一致）"""
        return {
            "code": "B-01B",
            "name": "刚构桥总体布置图",
            "sheet": "A2",
            "spans": [round(s, 1) for s in self.spans],
            "totalLength": round(self.total_length, 1),
            "bridgeType": "刚构桥",
            "girderType": "预应力混凝土箱梁",
            "girderHeight": round(self.girder_h * 1000, 0),
            "pierHeight": round(self.pier_h, 2),
            "pierWidth": round(self.pier_w, 2),
            "nSpan": self.n_span,
            "nPier": len(self.spans) + 1,
            "scale": f"1:{self._pick_scale('A2')}",
        }

    def is_applicable(self) -> bool:
        bt = (self.b.bridgeType or [""])[0]
        return bt == "RIGID_FRAME"
