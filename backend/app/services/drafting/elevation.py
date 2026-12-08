"""
纵剖面图（桥梁总体布置图）

内容
────
    · 桥梁立面（主梁、墩台、基础）
    · 跨径标注、梁底/梁顶标高
    · 支座位置与型号
    * 桥面横坡与纵坡示意
    · 墩台编号

为什么这张图重要
────────────────
纵剖面是桥梁"骨架"的表达。所有后续详图（横剖面、配筋大样）都以它定位。
规范要求它给出：跨径布置、标高、墩台位置、主要构件尺寸。
"""

import math
from typing import List, Optional, Dict, Any

from app.services.drafting.base import (
    Drawing, SHEETS, TITLE_BLOCK_WIDTH, TITLE_BLOCK_HEIGHT,
    pick_scale, pick_scale_fitting,
)
from app.services.analysis.static_analysis import StaticAnalysisService
from app.models.bridge import BridgeDesignRequest


# 桥型中文名
BRIDGE_NAMES = {
    "SIMPLY_SUPPORTED": "简支梁桥",
    "CONTINUOUS": "连续梁桥",
    "RIGID_FRAME": "刚构桥",
    "CABLE_STAYED": "斜拉桥",
    "SUSPENSION": "悬索桥",
    "ARCH": "拱桥",
}

GIRDER_NAMES = {
    "T_BEAM": "预应力混凝土 T 梁",
    "I_BEAM": "预应力混凝土工字梁",
    "BOX_SINGLE": "预应力混凝土箱梁（单箱单室）",
    "BOX_DOUBLE": "预应力混凝土箱梁（单箱双室）",
    "BOX_TRIPLE": "预应力混凝土箱梁（单箱三室）",
}


def _parse_spans(b) -> List[float]:
    """解析跨径布置"""
    if b.spanType == "custom" and b.customSpans:
        parts = [p.strip() for p in str(b.customSpans).replace("×", "x").split("+")
                 if p.strip()]
        vals = []
        for p in parts:
            try:
                vals.append(float(p))
            except ValueError:
                pass
        if vals:
            return vals
    if b.spanType == "multi" and b.spanCount and b.totalLength:
        return [b.totalLength / b.spanCount] * int(b.spanCount)
    return [b.totalLength or 50.0]


class ElevationDrawing:
    """
    纵剖面图生成器
    """

    def __init__(self, request: BridgeDesignRequest):
        self.req = request
        self.b = request.basicParams
        self.m = request.materialParams
        self.d = request.designRequirements

        self.spans = _parse_spans(self.b)
        self.total_length = sum(self.spans)

        # 从静力分析取截面几何
        try:
            static = StaticAnalysisService(request).run()
            sm = static.get("summary", {})
            self.girder_h_m = float(self.b.girderHeight or 2.0)
            self.section_area = sm.get("sectionArea", 6.0)
            self.girder_count = sm.get("girderCount", 1)
        except Exception:
            self.girder_h_m = float(self.b.girderHeight or 2.0)
            self.section_area = 6.0
            self.girder_count = 1

        self.deck_width = float(self.b.deckWidth or 12.0)
        self.bridge_type = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        self.girder_type = self.b.girderType or "BOX_SINGLE"

        # 墩高（按经验推定：跨径的 1/3，最小 5m）
        self.pier_h_m = max(5.0, min(20.0, self.total_length / 8))
        # 基础厚度
        self.footing_h_m = 2.0

        # 桥面标高基准：梁顶
        self.deck_level = 0.0
        self.girder_bottom = -self.girder_h_m

        # ── 墩台尺寸（顺桥向，单位 mm，工程合理值）──
        #
        # 原实现写死 300mm/800mm，在 1:200 比例下只有 1.5~4mm，
        # 几乎看不见，且不符合工程实际。
        #
        # 按经验：
        #   桥台顺桥向顶宽 ≈ 跨径/12（且 ≥ 2.0m）
        #   桥墩顺桥向宽 ≈ 跨径/25（且 ≥ 1.2m）
        L_max = max(self.spans)
        self.abutment_top_w = max(2000.0, L_max * 1000.0 / 12.0)
        self.abutment_bot_w = self.abutment_top_w * 1.6
        self.pier_w = max(1200.0, L_max * 1000.0 / 25.0)
        self.pier_cap_w = self.pier_w * 1.8
        self.pier_cap_h = 600.0
        self.footing_w = self.pier_w * 2.2
        self.abutment_footing_w = self.abutment_top_w * 1.5

    # ── 主体 ────────────────────────────────────────────────

    def render(self, sheet: str = "A2") -> str:
        """
        生成 SVG

        制图约定：纵剖面采用**纵横异比例**
        ─────────────────────────────────────
        桥梁长细比很大（30m 跨 × 2m 梁高 = 15:1），若用同一比例，
        梁体在图上是一条细线，看不出构造。

        施工图通用做法：纵向用较小比例（如 1:200），
        横向用较大比例（如 1:50），使断面细节可见。
        图上需分别标注两个比例。

        本实现：
            · 纵向比例按「总长填满图宽」确定
            · 横向比例按「梁高占图高 25%」确定
            · 标题栏标注两个比例
        """
        # ── 第一步：确定绘图区 ──
        probe = Drawing(sheet=sheet, scale=1.0)

        plotL = probe.plotLeft + 20
        plotR = probe.plotRight - 20
        plotB = probe.plotBottom + TITLE_BLOCK_HEIGHT + 34
        plotT = probe.plotTop - 32

        avail_w = plotR - plotL
        avail_h = plotT - plotB

        # ── 第二步：纵向比例（全桥长度方向）──
        L_mm = self.total_length * 1000.0
        scale_x = pick_scale(L_mm, avail_w * 0.90)
        scx = 1.0 / scale_x

        # ── 第三步：横向比例（高度方向，放大 3~5 倍）──
        #
        # 桥梁总高 = 梁高 + 墩高 + 基础
        # 目标：让总高占绘图区高度的 70%
        H_mm = (self.girder_h_m + self.pier_h_m + self.footing_h_m) * 1000.0
        target_h = avail_h * 0.70
        scale_y_raw = H_mm / target_h

        # 取标准比例，且不超过纵向比例的 1/3（避免过度夸张）
        min_scale_y = max(10.0, scale_x / 6.0)
        scale_y = pick_scale(H_mm, target_h)
        # 确保横向比例比纵向大（即分母小），且不至于太夸张
        scale_y = max(scale_y, min_scale_y)
        if scale_y > scale_x:
            scale_y = scale_x  # 不允许比纵向更小
        # 反算：若 scale_y 使高度过大，回调
        while H_mm / scale_y > avail_h * 0.85 and scale_y < scale_x:
            scale_y = min(scale_x, scale_y * 1.5)

        scy = 1.0 / scale_y

        d = Drawing(
            sheet=sheet,
            scale=scale_x,
            title="桥梁总体布置图",
            subtitle=BRIDGE_NAMES.get(self.bridge_type, ""),
        )
        # 记录横向比例，供标题栏显示
        d.scale_y = scale_y

        L_paper = L_mm * scx
        H_paper = H_mm * scy

        # ── 第四步：定位 ──
        ox = plotL + (avail_w - L_paper) / 2
        content_center = plotB + avail_h / 2
        top_y = content_center + H_paper / 2

        def MX(x_m: float) -> float:
            """模型 x(m) → 图纸 x（纵向比例）"""
            return ox + x_m * 1000.0 * scx

        def MY(y_m: float) -> float:
            """模型 y(m) → 图纸 y（横向比例，y 向上增长故取负）"""
            return top_y - y_m * 1000.0 * scy

        # ── 支座位置 ──
        support_x: List[float] = [0.0]
        acc = 0.0
        for s in self.spans[:-1]:
            acc += s
            support_x.append(acc)
        support_x.append(self.total_length)

        # ── 1. 主梁 ──
        gh = self.girder_h_m * 1000.0 * scy
        y_top = top_y                 # 梁顶（图纸坐标）
        y_bot = top_y - gh            # 梁底在梁顶下方

        # 主梁轮廓（rect 的参数是左下角 y 与高度）
        d.rect(MX(0), y_bot, L_paper, gh, fill="#f0f4f8", style="thick")

        # 梁内分隔线（表示节段/跨）
        for sx in support_x[1:-1]:
            xp = MX(sx)
            d.line(xp, y_top, xp, y_bot, "thin", "#c9d1dc", dash="6 3")

        # 桥面横坡示意（梁顶加粗线）
        d.line(MX(0) - 3, y_top, MX(self.total_length) + 3, y_top, "thick")

        # ── 2. 墩台 ──
        for i, sx in enumerate(support_x):
            xp = MX(sx)
            is_abutment = i == 0 or i == len(support_x) - 1

            if is_abutment:
                # 桥台：梯形
                top_w = self.abutment_top_w / 2 * scx
                bot_w = self.abutment_bot_w / 2 * scx
                h = self.pier_h_m * 1000.0 * scy
                y_t = y_bot
                y_b = y_bot - h

                pts = [
                    (xp - top_w, y_t),
                    (xp + top_w, y_t),
                    (xp + bot_w, y_b),
                    (xp - bot_w, y_b),
                ]
                d.polygon(pts, fill="#e8edf3", style="medium")

                # 基础
                f_w = self.abutment_footing_w / 2 * scx
                f_h = self.footing_h_m * 1000.0 * scy
                d.rect(xp - f_w, y_b - f_h, f_w * 2, f_h,
                       fill="#dbe3ec", style="thick")

                # 台号
                d.text(xp, y_b - f_h - 5, f"{'0#' if i == 0 else f'{i}#'}台",
                       2.4, weight="bold")
            else:
                # 桥墩：矩形 + 承台
                top_w = self.pier_w * scx
                h = self.pier_h_m * 1000.0 * scy
                y_t = y_bot
                y_b = y_bot - h

                # 墩身（略收坡）
                pts = [
                    (xp - top_w / 2, y_t),
                    (xp + top_w / 2, y_t),
                    (xp + top_w / 2 * 1.1, y_b),
                    (xp - top_w / 2 * 1.1, y_b),
                ]
                d.polygon(pts, fill="#e8edf3", style="medium")

                # 墩帽
                cap_w = self.pier_cap_w * scx
                cap_h = self.pier_cap_h * scy
                d.rect(xp - cap_w / 2, y_t - cap_h, cap_w, cap_h,
                       fill="#dbe3ec", style="medium")

                # 承台
                f_w = self.footing_w * scx
                f_h = self.footing_h_m * 1000.0 * scy
                d.rect(xp - f_w / 2, y_b - f_h, f_w, f_h,
                       fill="#dbe3ec", style="thick")

                # 墩号
                d.text(xp, y_b - f_h - 5, f"{i}#墩", 2.4, weight="bold")

        # ── 3. 地面线 ──
        ground_y = y_bot - self.pier_h_m * 1000.0 * scy - self.footing_h_m * 1000.0 * scy * 0.3
        d.line(plotL + 8, ground_y, plotR - 8, ground_y, "medium",
               "#8b7355", dash="2 1")
        # 地面线填充（示意，在地面线下方）
        d.hatch(plotL + 8, ground_y - 3, plotR - plotL - 16, 3,
                angle=45, spacing=1.2, color="#b8a78f")
        d.text(plotL + 12, ground_y + 3, "地面线", 1.9, anchor="start", color="#8b7355")

        # ── 4. 跨径标注 ──
        #
        # 标注放在梁顶上方（图纸坐标 y 更大 = 更高）
        dim_y = y_top + 10
        for i, s in enumerate(self.spans):
            x1 = MX(support_x[i])
            x2 = MX(support_x[i + 1])
            d.dim_h(x1, x2, dim_y, f"{s:.0f}", 2.4)

        # 总长标注（再上一层）
        total_dim_y = dim_y + 9
        d.dim_h(MX(0), MX(self.total_length), total_dim_y,
                f"{self.total_length:.0f}", 2.6)

        # ── 5. 标高标注 ──
        # 梁顶
        d.level_mark(MX(0) - 4, y_top, 0.000, 2.0)
        # 梁底
        d.level_mark(MX(0) - 4, y_bot, -self.girder_h_m, 2.0)
        # 墩顶（中间墩）
        if len(support_x) > 2:
            mid_x = MX(support_x[1])
            d.level_mark(mid_x, y_bot, -self.girder_h_m, 1.9)

        # ── 6. 支座 ──
        for sx in support_x:
            xp = MX(sx)
            bw = 500.0 * scx
            bh = 200.0 * scy
            d.rect(xp - bw / 2, y_bot - bh, bw, bh, fill="#c53030",
                   style="thin", stroke="#8b1a1a")
        ref_x = MX(support_x[1]) if len(support_x) > 2 else MX(support_x[0])
        d.leader(
            ref_x,
            y_bot - 60 * scy,
            ref_x + 18,
            y_bot + 14,
            "板式橡胶支座 GJZ",
            1.9,
        )

        # ── 7. 图例与说明 ──
        note_x = d.plotLeft + 14
        note_y = d.plotBottom + TITLE_BLOCK_HEIGHT + 16
        notes = [
            "说明：",
            "1. 图中尺寸除标高以 m 计外，其余均以 mm 计。",
            f"2. 主梁采用 {GIRDER_NAMES.get(self.girder_type, self.girder_type)}，梁高 {self.girder_h_m * 1000:.0f} mm。",
            f"3. 本图比例为 1:{int(d.scale)}，为方案设计阶段总体布置示意。",
            "4. 墩台尺寸为估算值，施工图阶段应按地质勘察与下部结构计算确定。",
        ]
        for i, n in enumerate(notes):
            d.text(note_x, note_y + (len(notes) - 1 - i) * 4.2, n, 1.9,
                   anchor="start", color="#444444" if i == 0 else "#666666")

        # ── 8. 比例尺 ──
        d.draw_scale_bar(plotR - 90, plotB - 2, 5000.0)

        # ── 9. 标题栏 ──
        # 纵横异比例说明（放在说明文字区）
        d.text(
            plotR - 10, plotB - 6,
            f"纵向 1:{int(scale_x)}　横向 1:{int(scale_y)}",
            2.0, anchor="end", color="#c05621", weight="bold",
        )

        d._draw_title_block({
            "drawingNo": "B-01",
        })

        return d.render()

    # ── 元数据 ──────────────────────────────────────────────

    def metadata(self) -> Dict[str, Any]:
        """图纸信息（供前端展示）"""
        return {
            "code": "B-01",
            "name": "桥梁总体布置图",
            "sheet": "A2",
            "spans": self.spans,
            "totalLength": round(self.total_length, 2),
            "girderHeight": round(self.girder_h_m * 1000, 0),
            "pierHeight": round(self.pier_h_m, 2),
            "bridgeType": BRIDGE_NAMES.get(self.bridge_type, ""),
            "girderType": GIRDER_NAMES.get(self.girder_type, ""),
        }
