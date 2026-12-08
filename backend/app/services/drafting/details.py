"""
构造详图

内容
────
    D-01  板式橡胶支座安装详图
    D-02  桥面伸缩缝构造详图
    D-03  桥面连续构造详图

为什么需要构造详图
──────────────────
总体布置图、横断面、配筋图解决了"结构怎么受力"，
但施工时还要回答"这些构件怎么连接"：

    · 支座怎么放？上下钢板多厚？锚栓怎么埋？
    · 伸缩缝留多宽？止水带怎么固定？
    · 桥面连续段的钢筋怎么连续？切缝在哪？

这些是施工图审查必查项，也是施工队真正照着做的东西。

绘制约定
────────
构造详图用大比例（1:10 ~ 1:25），突出细部：
    · 混凝土用剖面线表示
    · 钢材用实心填充
    · 橡胶用交叉线
    · 关键尺寸全部标出
"""

import math
from typing import List, Dict, Any, Optional

from app.services.drafting.base import (
    Drawing, TITLE_BLOCK_HEIGHT, pick_scale,
)
from app.models.bridge import BridgeDesignRequest


BRIDGE_NAMES = {
    "SIMPLY_SUPPORTED": "简支梁桥",
    "CONTINUOUS": "连续梁桥",
    "RIGID_FRAME": "刚构桥",
}

GIRDER_NAMES = {
    "T_BEAM": "预应力混凝土 T 梁",
    "I_BEAM": "预应力混凝土工字梁",
    "BOX_SINGLE": "预应力混凝土箱梁",
}


class DetailDrawing:
    """
    构造详图生成器
    """

    def __init__(self, request: BridgeDesignRequest):
        self.req = request
        self.b = request.basicParams
        self.m = request.materialParams

        self.span_m = float(self.b.totalLength or 30.0)
        self.deck_w_m = float(self.b.deckWidth or 12.0)
        self.girder_h_m = float(self.b.girderHeight or 2.0)
        self.girder_type = self.b.girderType or "BOX_SINGLE"
        self.bridge_type = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]

        # 支座参数（按跨径与梁型推定）
        #
        # 板式橡胶支座规格按竖向承载力选取。
        # 单支座反力估算：恒载 + 活载，按梁片数分配到每个支座。
        # 常用规格：200×250、250×300、300×350、350×400、400×450、500×550
        R_kN = self._estimate_reaction()
        self.bearing_w, self.bearing_d = self._pick_bearing_size(R_kN* 1.4)
        # 支座高度按规格确定（橡胶层数 × 层厚 + 钢板）
        self.rubber_layers = 3 if self.bearing_d <= 400 else 4
        self.rubber_t = 21.0 if self.bearing_d <= 400 else 25.0
        self.steel_plate_t = 3.0
        self.sole_plate_t = 20.0
        self.bearing_h = (
            self.rubber_layers * self.rubber_t
            + (self.rubber_layers - 1) * self.steel_plate_t
            + 2 * 4.0   # 上下钢板各 4mm
        )
        self.reaction_kN = R_kN

        # 伸缩缝参数
        self.expansion_gap = self._calc_expansion_gap()

    def _estimate_reaction(self) -> float:
        """
        估算单个支座竖向反力（kN）

        支座数量推算
        ────────────
        · 多梁式桥（T/工字梁）：每片梁两端各 1 个
          支座数 = 梁片数 × 2
        · 箱梁：每端通常设 2 个支座（双支座抗扭，
          单支座会使箱梁在横桥向形成机构），当桥宽 > 16m 时每端 3~4 个
          支座数 = 端支座数 × 2

        踩过的坑：初版对箱梁也按 1×2=2 个支座算，
        得出 40m 箱梁单支座反力 2269 kN（需 600×650 支座），
        实际工程用 4 个支座，单支座约 1134 kN，350×400 即可。
        """
        # 恒载：混凝土 + 铺装 + 二期
        gtype = self.girder_type
        W = self.deck_w_m
        H = self.girder_h_m

        if gtype.startswith("BOX"):
            area = 0.09 * W * H + 0.25 * W  # 箱梁近似
            # 箱梁每端支座数：宽桥需更多支座
            if W <= 12:
                per_end = 2
            elif W <= 16:
                per_end = 2
            elif W <= 20:
                per_end = 3
            else:
                per_end = 4
            n_bearing = per_end * 2
        elif gtype in ("T_BEAM", "I_BEAM"):
            n_girder = max(3, round(W / 2.2))
            t_f = 0.25 if gtype == "T_BEAM" else 0.20
            t_w = 0.30 if gtype == "T_BEAM" else 0.24
            area = W * t_f + n_girder * H * t_w
            n_bearing = n_girder * 2
        else:
            area = 0.2 * W * H
            n_bearing = 2

        g_dead = 25.0 * area + 23.0 * 0.10 * W + 15.0  # kN/m

        # 活载：车道荷载的支反力（简化：qk×L/2 + Pk，乘车道数与折减）
        qk = 10.5
        Pk = 360.0
        n_lane = self.b.laneCount or 2
        reduction = {1: 1.0, 2: 0.78, 3: 0.67, 4: 0.60}.get(n_lane, 0.55)
        live_reaction = (qk * self.span_m / 2 + Pk) * n_lane * reduction

        # 单支座反力
        total_reaction = g_dead * self.span_m / 2 + live_reaction

        self.bearing_count = n_bearing
        return total_reaction / max(n_bearing, 2)

    def _pick_bearing_size(self, design_load_kN: float) -> tuple:
        """
        按设计荷载选支座平面尺寸

        板式橡胶支座承载力约 8~10 MPa（有效承压面积）。
        按 10 MPa 估算所需面积，再匹配常用规格。
        """
        # 所需面积（mm²）
        required_area = design_load_kN * 1000.0 / 10.0

        # 常用规格（顺桥向 × 横桥向，mm）
        specs = [
            (200, 250), (250, 300), (300, 350), (350, 400),
            (400, 450), (450, 500), (500, 550), (600, 650),
            (700, 750), (800, 850),
        ]
        for bw, bd in specs:
            if bw * bd >= required_area:
                return float(bw), float(bd)
        return 800.0, 850.0

    def _calc_expansion_gap(self) -> float:
        """
        计算伸缩缝宽度

        按 JTG D60-2015 §5.3：
            Δl = α·ΔT·L + 收缩徐变 + 支座变形
        简化：每 10m 跨径约需 5mm 伸缩量，取整到常用规格。
        """
        L_mm = self.span_m * 1000.0
        # 温度：α=1e-5, ΔT=±25℃
        temp = 1e-5 * 50 * L_mm
        # 收缩徐变：约 0.0002·L
        creep = 0.0002 * L_mm
        # 支座压缩：约 3mm
        bearing = 3.0

        total = temp + creep + bearing
        # 取常用规格
        for spec in (40, 60, 80, 100, 120, 160, 200):
            if spec >= total:
                return float(spec)
        return 200.0

    # ── 主入口 ──────────────────────────────────────────────

    def render_all(self, sheet: str = "A2") -> str:
        """生成含三张详图的图纸"""
        d = Drawing(
            sheet=sheet,
            scale=20,
            title="桥梁构造详图",
            subtitle=BRIDGE_NAMES.get(self.bridge_type, ""),
        )

        plotL = d.plotLeft + 14
        plotR = d.plotRight - 14
        plotB = d.plotBottom + TITLE_BLOCK_HEIGHT + 34
        plotT = d.plotTop - 14

        total_w = plotR - plotL
        total_h = plotT - plotB

        # 三张详图纵向排列
        h1 = total_h * 0.36
        h2 = total_h * 0.32
        h3 = total_h * 0.32

        y1 = plotT - h1
        y2 = y1 - h2
        y3 = y2 - h3

        self._draw_bearing(d, plotL, y1, total_w, h1)
        self._draw_expansion_joint(d, plotL, y2, total_w, h2)
        self._draw_deck_continuity(d, plotL, y3, total_w, h3)

        # 总说明
        self._draw_notes(d, plotL, plotB)

        d._draw_title_block({"drawingNo": "D-01"})
        return d.render()

    # ── D-01 支座详图 ────────────────────────────────────────

    def _draw_bearing(
        self, d: Drawing,
        x0: float, y0: float, w: float, h: float,
    ) -> None:
        """板式橡胶支座安装详图"""
        # 详图实际范围（含上下混凝土）
        bw = self.bearing_w
        total_h = (self.bearing_h + self.sole_plate_t + 120 + 100)  # 梁+支座+墩
        total_w = bw + 260

        # 比例：让详图占满分配区域的 75% 宽 / 70% 高
        #
        # 修正：初版用 pick_scale(bh, h*0.62)，只按高度选，
        # 得到的比例偏小，详图只占区域中间一小块（图面利用率约 25%）。
        # 正确做法：同时考虑宽度与高度约束。
        sx = (w * 0.75) / total_w
        sy = (h * 0.70) / total_h
        sc = min(sx, sy)
        scale = 1.0 / sc

        # 居中
        cx = x0 + w * 0.42
        cy = y0 + h * 0.44

        # ── 梁体（上部）──
        beam_h = 120.0
        d.rect(cx - bw * sc / 2 - 20 * sc, cy + total_h * sc / 2 - beam_h * sc,
               (bw + 40) * sc, beam_h * sc,
               fill="#eef1f5", style="thick")
        d.text(cx, cy + total_h * sc / 2 + 4, "梁体", 2.0)

        # ── 支承垫板（上）──
        sole_top = cy + total_h * sc / 2 - beam_h * sc
        d.rect(cx - (bw + 60) * sc / 2, sole_top - self.sole_plate_t * sc,
               (bw + 60) * sc, self.sole_plate_t * sc,
               fill="#4a5568", style="medium")
        d.text(cx + (bw + 60) * sc / 2 + 4, sole_top - self.sole_plate_t * sc / 2,
               "支承垫板 20mm", 1.7, anchor="start", color="#c05621")

        # ── 支座本体（橡胶+钢板交替）──
        bear_top = sole_top - self.sole_plate_t * sc
        bear_bot = bear_top - self.bearing_h * sc
        layer_h = self.bearing_h / (self.rubber_layers * 2 - 1)
        yy = bear_top
        for i in range(self.rubber_layers * 2 - 1):
            is_rubber = (i % 2 == 0)
            layer_scaled = layer_h * sc
            d.rect(cx - bw * sc / 2, yy - layer_scaled,
                   bw * sc, layer_scaled,
                   fill="#f6e05e" if is_rubber else "#718096",
                   style="thin")
            yy -= layer_scaled

        d.text(cx - bw * sc / 2 - 8, (bear_top + bear_bot) / 2,
               "板式橡胶支座", 1.8, anchor="end")
        d.text(cx - bw * sc / 2 - 8, (bear_top + bear_bot) / 2 - 5,
               f"{self.bearing_w:.0f}×{self.bearing_d:.0f}×{self.bearing_h:.0f}",
               1.6, anchor="end", color="#5b6b7c")

        # ── 墩顶（下部）──
        pier_h = 100.0
        d.rect(cx - (bw + 200) * sc / 2, bear_bot - pier_h * sc,
               (bw + 200) * sc, pier_h * sc,
               fill="#eef1f5", style="thick")
        d.hatch(cx - (bw + 200) * sc / 2, bear_bot - pier_h * sc,
                (bw + 200) * sc, pier_h * sc * 0.5,
                angle=45, spacing=1.4)
        d.text(cx, bear_bot - pier_h * sc - 6, "墩顶", 2.0)

        # ── 锚栓 ──
        anchor_x = bw * sc * 0.3
        for sign in (-1, 1):
            ax = cx + sign * anchor_x
            d.line(ax, bear_bot - pier_h * sc * 0.7, ax, sole_top - 3, "medium")
            d.circle(ax, sole_top - 1.5, 0.8, fill="#2d3748", style="thin")

        d.leader(
            cx + anchor_x, bear_bot - pier_h * sc * 0.4,
            cx + anchor_x + 26, bear_bot - pier_h * sc * 0.4 + 8,
            "锚栓 M16", 1.6,
        )

        # ── 尺寸标注 ──
        d.dim_v(bear_bot, bear_top, cx - bw * sc / 2 - 22,
                f"{self.bearing_h:.0f}", 1.8)
        d.dim_h(cx - bw * sc / 2, cx + bw * sc / 2,
                bear_bot - pier_h * sc * 0.25, f"{self.bearing_w:.0f}", 1.8)

        # 标题
        d.text(x0 + 20, y0 + h - 4, "D-01　板式橡胶支座安装详图", 2.4, weight="bold")
        d.text(x0 + 20, y0 + h - 9, f"比例 1:{int(scale)}", 1.6, color="#888888")

    # ── D-02 伸缩缝详图 ──────────────────────────────────────

    def _draw_expansion_joint(
        self, d: Drawing,
        x0: float, y0: float, w: float, h: float,
    ) -> None:
        """桥面伸缩缝构造详图"""
        gap = self.expansion_gap
        # 详图范围：缝两侧各 300mm
        detail_w = 600.0 + gap
        detail_h = 400.0
        # 比例：同时满足宽高，占区域 75% 宽 / 70% 高
        sc = min((w * 0.75) / detail_w, (h * 0.70) / detail_h)
        scale = 1.0 / sc

        cx = x0 + w * 0.42
        cy = y0 + h * 0.44

        pw = detail_w * sc
        ph = detail_h * sc
        left = cx - pw / 2
        bottom = cy - ph / 2
        gap_sc = gap * sc
        half_gap = gap_sc / 2

        # ── 两侧梁体 ──
        # 左梁
        d.rect(left, bottom, pw / 2 - half_gap, ph,
               fill="#eef1f5", style="thick")
        d.hatch(left, bottom, pw / 2 - half_gap, ph * 0.35, angle=45, spacing=1.5)
        # 右梁
        d.rect(cx + half_gap, bottom, pw / 2 - half_gap, ph,
               fill="#eef1f5", style="thick")
        d.hatch(cx + half_gap, bottom, pw / 2 - half_gap, ph * 0.35,
                angle=45, spacing=1.5)

        # ── 缝内填塞 ──
        d.rect(cx - half_gap, bottom + ph * 0.15, gap_sc, ph * 0.7,
               fill="#1a202c", style="thin")

        # ── 止水带 ──
        ws_y = bottom + ph * 0.28
        ws_w = gap + 160
        d.rect(cx - ws_w * sc / 2, ws_y, ws_w * sc, 8 * sc,
               fill="#c53030", style="thin")
        d.leader(
            cx + ws_w * sc * 0.3, ws_y + 4 * sc,
            cx + pw * 0.45, ws_y + 24 * sc,
            "橡胶止水带", 1.6,
        )

        # ── 跨缝钢板（梳齿板）──
        plate_y = bottom + ph - 20 * sc
        d.rect(cx - (gap + 240) * sc / 2, plate_y,
               (gap + 240) * sc, 10 * sc,
               fill="#4a5568", style="medium")
        d.leader(
            cx - (gap + 240) * sc * 0.3, plate_y + 5 * sc,
            cx - pw * 0.42, plate_y + 26 * sc,
            "梳齿钢板", 1.6,
            anchor="end",
        )

        # ── 锚固钢筋 ──
        for sign in (-1, 1):
            for k in range(3):
                ax = cx + sign * (half_gap + 40 * sc + k * 30 * sc)
                d.line(ax, plate_y, ax, plate_y - 60 * sc, "thin", "#c05621")
                d.circle(ax, plate_y - 60 * sc, 0.7, fill="#c05621", style="thin")

        # ── 尺寸标注 ──
        dim_y = bottom + ph + 8
        d.dim_h(cx - half_gap, cx + half_gap, dim_y, f"{gap:.0f}", 2.0)
        d.text(cx, dim_y + 6, f"伸缩缝宽 {gap:.0f} mm", 1.7,
               color="#c05621", weight="bold")

        # 标题
        d.text(x0 + 20, y0 + h - 4, "D-02　桥面伸缩缝构造详图", 2.4, weight="bold")
        d.text(x0 + 20, y0 + h - 9, f"比例 1:{int(scale)}", 1.6, color="#888888")

    # ── D-03 桥面连续详图 ────────────────────────────────────

    def _draw_deck_continuity(
        self, d: Drawing,
        x0: float, y0: float, w: float, h: float,
    ) -> None:
        """桥面连续构造详图（简支变连续的桥面做法）"""
        # 详图范围：墩顶两侧各 400mm
        detail_w = 800.0
        detail_h = 500.0
        # 比例：同时满足宽高，占区域 75% 宽 / 70% 高
        sc = min((w * 0.75) / detail_w, (h * 0.70) / detail_h)
        scale = 1.0 / sc

        cx = x0 + w * 0.42
        cy = y0 + h * 0.44

        pw = detail_w * sc
        ph = detail_h * sc
        left = cx - pw / 2
        bottom = cy - ph / 2

        # ── 两片梁端 ──
        gap = 20.0  # 梁端缝
        half_gap = gap * sc / 2

        # 左梁
        d.rect(left, bottom, pw / 2 - half_gap, ph * 0.72,
               fill="#eef1f5", style="thick")
        # 右梁
        d.rect(cx + half_gap, bottom, pw / 2 - half_gap, ph * 0.72,
               fill="#eef1f5", style="thick")

        # 梁端缝
        d.rect(cx - half_gap, bottom, gap * sc, ph * 0.72,
               fill="#ffffff", style="thin")

        # ── 桥面连续板（后浇）──
        cont_h = ph * 0.12
        cont_y = bottom + ph * 0.72
        d.rect(left, cont_y, pw, cont_h,
               fill="#c6f6d5", style="medium")
        d.text(cx, cont_y + cont_h + 4, "桥面连续板（后浇 C50 微膨胀混凝土）", 1.7,
               color="#2f855a")

        # ── 连续钢筋（跨缝）──
        n_bars = 5
        for k in range(n_bars):
            by = cont_y + cont_h * (0.25 + 0.5 * k / max(n_bars - 1, 1))
            d.line(left + 30 * sc, by, left + pw - 30 * sc, by,
                   "medium", "#c05621")
            # 钢筋端部弯钩
            d.line(left + 30 * sc, by, left + 30 * sc, by - 20 * sc,
                   "thin", "#c05621")
            d.line(left + pw - 30 * sc, by, left + pw - 30 * sc, by - 20 * sc,
                   "thin", "#c05621")

        d.leader(
            cx - 120 * sc, cont_y + cont_h * 0.5,
            cx - 120 * sc - 30, cont_y + 40 * sc,
            "连续钢筋 Φ16@150", 1.6,
            anchor="end",
        )

        # ── 切缝（假缝）──
        cut_y = cont_y + cont_h
        for cx_cut in (cx - 180 * sc, cx + 180 * sc):
            d.line(cx_cut, cut_y, cx_cut, cut_y - 25 * sc, "medium", "#1a202c")
        d.leader(
            cx + 180 * sc, cut_y - 12 * sc,
            cx + 260 * sc, cut_y + 30 * sc,
            "锯缝（假缝）", 1.6,
        )

        # ── 桥面铺装 ──
        pav_h = 30 * sc
        d.rect(left, cut_y, pw, pav_h, fill="#4a5568", style="thin")
        d.text(cx + pw * 0.35, cut_y + pav_h + 3, "桥面铺装", 1.6, color="#5b6b7c")

        # ── 支座（示意）──
        for bx in (left + pw * 0.2, left + pw * 0.8):
            d.rect(bx - 20 * sc, bottom - 30 * sc, 40 * sc, 30 * sc,
                   fill="#f6e05e", style="thin")

        # 标题
        d.text(x0 + 20, y0 + h - 4, "D-03　桥面连续构造详图", 2.4, weight="bold")
        d.text(x0 + 20, y0 + h - 9, f"比例 1:{int(scale)}", 1.6, color="#888888")

    # ── 说明 ────────────────────────────────────────────────

    def _draw_notes(self, d: Drawing, plotL: float, plotB: float) -> None:
        """技术说明"""
        notes = [
            "说明：",
            "1. 图中尺寸除标高以 m 计外，其余均以 mm 计。",
            f"2. 支座采用板式橡胶支座 GJZ {self.bearing_w:.0f}×{self.bearing_d:.0f}"
            f"×{self.bearing_h:.0f}，共 {self.rubber_layers} 层橡胶。",
            f"3. 伸缩缝按计算伸缩量取 {self.expansion_gap:.0f} mm，"
            "安装温度宜控制在 15~20℃。",
            "4. 桥面连续板采用 C50 微膨胀混凝土，连续钢筋 Φ16@150，"
            "两侧设锯缝（深度 1/3 板厚）。",
            "5. 支座安装前应检查垫石顶面标高与平整度，偏差不得大于 2mm。",
            "6. 本图为方案阶段构造示意，施工图阶段应结合厂家样本与实测标高确定。",
        ]
        for i, n in enumerate(notes):
            d.text(plotL, plotB + (len(notes) - 1 - i) * 3.8 + 2, n, 1.7,
                   anchor="start", color="#444444" if i == 0 else "#666666")

    # ── 元数据 ──────────────────────────────────────────────

    def metadata(self) -> Dict[str, Any]:
        return {
            "code": "D-01",
            "name": "桥梁构造详图",
            "sheet": "A2",
            "details": [
                {"code": "D-01", "name": "板式橡胶支座安装详图"},
                {"code": "D-02", "name": "桥面伸缩缝构造详图"},
                {"code": "D-03", "name": "桥面连续构造详图"},
            ],
            "bearingSize": f"{self.bearing_w:.0f}×{self.bearing_d:.0f}×{self.bearing_h:.0f}",
            "expansionGap": self.expansion_gap,
        }
