"""
横剖面图（桥梁标准横断面）

内容
────
    · 桥面横断面（车行道、人行道、护栏）
    · 主梁断面（T 梁多片 / 箱梁整体）
    · 横向尺寸标注（各部件宽度）
    · 竖向尺寸标注（梁高、铺装厚度）
    · 横坡标注

与纵剖面互补：纵剖面看"长"，横剖面看"宽"。

绘制策略
────────
横剖面本身就是"宽×高"，量级相近（12m × 2m），
故用统一比例即可，不需要异比例。

对 T 梁桥：画出全部梁片，展示横向分布
对箱梁桥：画整体断面，展示箱室构造
"""

import math
from typing import List, Optional, Dict, Any

from app.services.drafting.base import (
    Drawing, TITLE_BLOCK_HEIGHT, pick_scale,
)
from app.models.bridge import BridgeDesignRequest


GIRDER_NAMES = {
    "T_BEAM": "预应力混凝土 T 梁",
    "I_BEAM": "预应力混凝土工字梁",
    "BOX_SINGLE": "预应力混凝土箱梁（单箱单室）",
    "BOX_DOUBLE": "预应力混凝土箱梁（单箱双室）",
    "BOX_TRIPLE": "预应力混凝土箱梁（单箱三室）",
}


class CrossSectionDrawing:
    """
    横剖面图生成器
    """

    def __init__(self, request: BridgeDesignRequest):
        self.req = request
        self.b = request.basicParams
        self.m = request.materialParams

        self.deck_w_m = float(self.b.deckWidth or 12.0)
        self.girder_h_m = float(self.b.girderHeight or 2.0)
        self.girder_type = self.b.girderType or "BOX_SINGLE"
        self.lane_count = self.b.laneCount or 2
        self.sidewalk_w_m = float(self.b.sidewalkWidth or 0.0)

        # 梁片数
        gt = self.girder_type
        if gt.startswith("BOX"):
            self.girder_count = 1
        elif gt in ("T_BEAM", "I_BEAM"):
            self.girder_count = max(3, round(self.deck_w_m / 2.2))
        else:
            self.girder_count = 1

        self.girder_spacing = self.deck_w_m / self.girder_count

        # 构造尺寸
        self.pavement_t_mm = float(self.m.pavementThickness or 10.0) * 10.0
        self.deck_slab_t_mm = 250.0     # 桥面板厚
        self.rail_h_mm = 1100.0         # 防撞护栏高
        self.waterproof_t_mm = 10.0     # 防水层

    # ── 主入口 ──────────────────────────────────────────────

    def render(self, sheet: str = "A2") -> str:
        """生成 SVG"""
        note_h = 26

        probe = Drawing(sheet=sheet, scale=1.0)
        plotL = probe.plotLeft + 24
        plotR = probe.plotRight - 24
        plotB = probe.plotBottom + TITLE_BLOCK_HEIGHT + note_h + 8
        plotT = probe.plotTop - 24

        avail_w = plotR - plotL
        avail_h = plotT - plotB

        # 模型尺寸（mm）
        W_mm = self.deck_w_m * 1000.0
        H_mm = (self.girder_h_m * 1000.0 + self.rail_h_mm +
                self.pavement_t_mm + self.deck_slab_t_mm)

        # 统一比例（横剖面宽高量级相近）
        scale = pick_scale_fitting_both(W_mm, H_mm, avail_w * 0.82, avail_h * 0.66)
        sc = 1.0 / scale

        d = Drawing(
            sheet=sheet,
            scale=scale,
            title="桥梁标准横断面图",
            subtitle=GIRDER_NAMES.get(self.girder_type, ""),
        )

        # 定位：水平居中
        ox = plotL + (avail_w - W_mm * sc) / 2
        # 梁顶位置：结构垂直居中
        content_h = H_mm * sc
        center_y = plotB + avail_h / 2
        # 梁顶（桥面顶）在中心偏上
        deck_top_y = center_y + content_h / 2 - self.rail_h_mm * sc

        def X(x_mm: float) -> float:
            """模型 x(mm) → 图纸 x"""
            return ox + x_mm * sc

        def Y(y_mm: float) -> float:
            """
            模型 y(mm) → 图纸 y

            约定：y = 0 在桥面顶（路面），向下为正。
            """
            return deck_top_y - y_mm * sc

        # ── 绘制 ──
        if self.girder_count > 1:
            self._draw_multi_girder(d, X, Y, sc)
        else:
            self._draw_box_girder(d, X, Y, sc)

        # ── 标注 ──
        self._draw_dimensions(d, X, Y, sc, deck_top_y)

        # ── 说明 ──
        self._draw_notes(d, plotL, plotB, note_h)

        # ── 标题栏 ──
        d._draw_title_block({"drawingNo": "B-02"})

        return d.render()

    # ── T 梁 / 工字梁断面 ────────────────────────────────────

    def _draw_multi_girder(self, d: Drawing, X, Y, sc) -> None:
        """多梁式桥（T 梁、工字梁）"""
        n = self.girder_count
        spacing_mm = self.girder_spacing * 1000.0
        t_flange = self.deck_slab_t_mm
        t_web = 300.0 if self.girder_type == "T_BEAM" else 240.0
        h = self.girder_h_m * 1000.0

        # 桥面（整块翼缘）
        d.rect(X(0), Y(t_flange), X(self.deck_w_m * 1000.0) - X(0), t_flange * sc,
               fill="#eef1f5", style="medium")

        # 各片梁的腹板
        for i in range(n):
            cx = spacing_mm * (i + 0.5)
            web_x0 = cx - t_web / 2
            web_x1 = cx + t_web / 2
            web_y0 = t_flange
            web_y1 = h

            d.rect(X(web_x0), Y(web_y1), (web_x1 - web_x0) * sc, (web_y1 - web_y0) * sc,
                   fill="#eef1f5", style="medium")

            # 梁号
            d.circle(X(cx), Y(h) - 6, 3.2, fill="#ffffff", style="thin")
            d.text(X(cx), Y(h) - 7.2, str(n - i), 2.2, weight="bold")

        # 梁中心线
        for i in range(n):
            cx = spacing_mm * (i + 0.5)
            d.line(X(cx), Y(-200), X(cx), Y(h) + 4, "centerline")

        # 铺装层
        self._draw_pavement(d, X, Y, sc)

    # ── 箱梁断面 ────────────────────────────────────────────────

    def _draw_box_girder(self, d: Drawing, X, Y, sc) -> None:
        """箱梁断面"""
        W = self.deck_w_m * 1000.0
        h = self.girder_h_m * 1000.0

        t_top = min(350.0, max(220.0, 0.09 * W))
        t_bot = min(300.0, max(180.0, 0.08 * W))
        t_web = min(600.0, max(400.0, 0.15 * h))

        cells = 1 if W <= 12000 else (2 if W <= 18000 else 3)
        n_web = cells + 1

        # 外轮廓（顶板 + 两侧腹板 + 底板，带倒角简化为直角）
        pts = [
            (X(0), Y(0)),
            (X(W), Y(0)),
            (X(W), Y(h)),
            (X(0), Y(h)),
        ]
        d.polygon(pts, fill="#eef1f5", style="thick")

        # 内腔
        inner_top = t_top
        inner_bot = h - t_bot
        inner_l = t_web
        inner_r = W - t_web
        cell_w = (inner_r - inner_l - (n_web - 1) * t_web) / cells

        for k in range(cells):
            cx0 = inner_l + k * (cell_w + t_web)
            cx1 = cx0 + cell_w
            cavity = [
                (X(cx0), Y(inner_top)),
                (X(cx1), Y(inner_top)),
                (X(cx1), Y(inner_bot)),
                (X(cx0), Y(inner_bot)),
            ]
            d.polygon(cavity, fill="#ffffff", style="medium")

        # 中心线
        d.line(X(W / 2), Y(-250), X(W / 2), Y(h) + 4, "centerline")

        # 铺装层
        self._draw_pavement(d, X, Y, sc)

    # ── 铺装与护栏 ──────────────────────────────────────────

    def _draw_pavement(self, d: Drawing, X, Y, sc) -> None:
        """桥面铺装与护栏"""
        W = self.deck_w_m * 1000.0
        pt = self.pavement_t_mm
        wp = self.waterproof_t_mm

        # 防水层
        d.rect(X(0), Y(pt + wp), W * sc, wp * sc,
               fill="#f0e6d2", style="thin")

        # 铺装层
        d.rect(X(0), Y(pt), W * sc, pt * sc,
               fill="#4a5568", style="thin")

        # 两侧防撞护栏
        rail_w = 400.0
        rail_h = self.rail_h_mm

        for rx in (0.0, W - rail_w):
            d.rect(X(rx), Y(0) - rail_h * sc, rail_w * sc, rail_h * sc,
                   fill="#a0aec0", style="medium")

        # 横坡示意（1.5% 双向坡，用箭头表示）
        mid = W / 2
        slope_y = pt
        drop = (W / 2) * 0.015

        # 左坡
        d.line(X(0), Y(slope_y + drop), X(mid), Y(slope_y), "thin", "#c05621")
        # 右坡
        d.line(X(mid), Y(slope_y), X(W), Y(slope_y + drop), "thin", "#c05621")

        # 横坡标注
        d.text(X(mid) + 14, Y(slope_y + drop / 2) + 6, "i=1.5%", 1.9,
               anchor="start", color="#c05621")
        d.text(X(0) - 24, Y(slope_y + drop / 2) + 6, "i=1.5%", 1.9,
               anchor="end", color="#c05621")

    # ── 尺寸标注 ────────────────────────────────────────────

    def _draw_dimensions(self, d: Drawing, X, Y, sc, deck_top_y: float) -> None:
        """标注横向与竖向尺寸"""
        W = self.deck_w_m * 1000.0
        h = self.girder_h_m * 1000.0

        # 总宽（桥面顶上方）
        d.dim_h(X(0), X(W), Y(-self.rail_h_mm) + 14, f"{W:.0f}", 2.6)

        # 各梁间距（T 梁）
        if self.girder_count > 1:
            n = self.girder_count
            sp = self.girder_spacing * 1000.0
            # 半间距链（避免与总宽标注冲突，放在下一层）
            y_dim = Y(-self.rail_h_mm) + 7
            for i in range(n + 1):
                if i == 0:
                    x1, x2 = X(0), X(sp * 0.5)
                    lbl = f"{sp / 2:.0f}"
                elif i == n:
                    x1, x2 = X(sp * (n - 0.5)), X(W)
                    lbl = f"{sp / 2:.0f}"
                else:
                    x1, x2 = X(sp * (i - 0.5)), X(sp * (i + 0.5))
                    lbl = f"{sp:.0f}"
                d.dim_h(x1, x2, y_dim, lbl, 1.9)

        # 梁高（左侧）
        d.dim_v(Y(h), Y(0), X(0) - 18, f"{h:.0f}", 2.2)

        # 铺装厚度（右侧）
        d.dim_v(Y(self.pavement_t_mm), Y(0), X(W) + 14,
                f"{self.pavement_t_mm:.0f}", 1.8)

        # 梁号标注（T 梁）
        if self.girder_count > 1:
            y_lbl = Y(h) - 16
            for i in range(self.girder_count):
                cx = self.girder_spacing * 1000.0 * (i + 0.5)
                d.text(X(cx), y_lbl, f"{i + 1}", 2.0, color="#5b6b7c")
            d.text(X(W / 2), y_lbl + 6, "梁号", 1.9, color="#5b6b7c")

    # ── 说明 ────────────────────────────────────────────────

    def _draw_notes(self, d: Drawing, plotL: float, plotB: float, note_h: float) -> None:
        """技术说明"""
        notes = [
            "说明：",
            "1. 图中尺寸均以 mm 计，标高以 m 计。",
            f"2. 桥面净宽 {self.deck_w_m * 1000:.0f} mm，双向横坡 1.5%。",
            f"3. 主梁为 {GIRDER_NAMES.get(self.girder_type, self.girder_type)}，"
            f"梁高 {self.girder_h_m * 1000:.0f} mm"
            + (f"，共 {self.girder_count} 片" if self.girder_count > 1 else "") + "。",
            f"4. 桥面铺装 {self.pavement_t_mm:.0f} mm 厚，含防水层 {self.waterproof_t_mm:.0f} mm。",
            "5. 本图为方案设计阶段断面示意，配筋与构造详见结构施工图。",
        ]
        for i, n in enumerate(notes):
            d.text(plotL, plotB + (len(notes) - 1 - i) * 3.6, n, 1.8,
                   anchor="start", color="#444444" if i == 0 else "#666666")

    # ── 元数据 ──────────────────────────────────────────────

    def metadata(self) -> Dict[str, Any]:
        return {
            "code": "B-02",
            "name": "桥梁标准横断面图",
            "sheet": "A2",
            "deckWidth": round(self.deck_w_m * 1000, 0),
            "girderHeight": round(self.girder_h_m * 1000, 0),
            "girderCount": self.girder_count,
            "girderSpacing": round(self.girder_spacing * 1000, 0),
            "girderType": GIRDER_NAMES.get(self.girder_type, ""),
        }


def pick_scale_fitting_both(
    w_mm: float, h_mm: float,
    avail_w: float, avail_h: float,
) -> float:
    """选择同时满足宽高约束的标准比例"""
    STANDARD = [10, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200,
                250, 300, 400, 500, 600, 800, 1000]
    for s in STANDARD:
        if w_mm / s <= avail_w and h_mm / s <= avail_h:
            return float(s)
    return float(STANDARD[-1])
