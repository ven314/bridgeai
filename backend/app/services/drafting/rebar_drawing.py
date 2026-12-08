"""
配筋图与钢筋表

内容
────
    · 主梁配筋断面大样（放大比例，标注钢筋编号）
    * 钢筋明细表（编号、规格、根数、单长、总长、重量）
    · 配筋率与保护层说明

为什么施工图必须有钢筋表
────────────────────────
钢筋表是"从图到料"的桥梁：施工单位按表下料，监理按表验收。
没有钢筋表的配筋图在工程上是不完整的。

钢筋表计算规则
──────────────
    单根长度 = 构件长度 + 锚固/弯钩增量
    根数     = 按断面配筋与梁片数计算
    总长     = 单根长 × 根数
    重量     = 总长 × 单位重量（kg/m）

    单位重量 = 0.00617 × d²（d 为直径 mm，此为钢筋理论重量公式）
"""

import math
from dataclasses import dataclass
from typing import List, Optional, Dict, Any

from app.services.drafting.base import (
    Drawing, TITLE_BLOCK_HEIGHT, pick_scale,
)
from app.services.analysis.capacity_check import CapacityCheckService
from app.models.bridge import BridgeDesignRequest


# 钢筋规格与理论重量（kg/m）
REBAR_UNIT_WEIGHT = {
    6: 0.222, 8: 0.395, 10: 0.617, 12: 0.888,
    14: 1.21, 16: 1.58, 18: 2.00, 20: 2.47,
    22: 2.98, 25: 3.85, 28: 4.83, 32: 6.31,
    36: 7.99, 40: 9.87,
}

REBAR_NAMES = {
    20: "Φ", 22: "Φ", 25: "Φ", 28: "Φ", 32: "Φ",
}


@dataclass
class RebarItem:
    """钢筋明细行"""
    mark: str           # 编号（如 ①、②）
    diameter: int       # 直径 mm
    spec: str           # 规格描述（如 HRB400 Φ25）
    shape: str          # 形状（直筋/弯筋/箍筋）
    count: int          # 根数
    singleLength: float # 单根长 m
    totalLength: float  # 总长 m
    unitWeight: float   # 单位重 kg/m
    weight: float       # 重量 kg


class RebarDrawing:
    """
    配筋图与钢筋表生成器
    """

    def __init__(self, request: BridgeDesignRequest):
        self.req = request
        self.b = request.basicParams
        self.m = request.materialParams

        self.girder_h_mm = float(self.b.girderHeight or 2.0) * 1000.0
        self.girder_type = self.b.girderType or "BOX_SINGLE"
        self.span_m = float(self.b.totalLength or 30.0)
        self.rebar_grade = self.m.rebarGrade or "HRB400"

        # 从承载力验算取配筋量
        #
        # 注意 rebarRatio 的量纲：CapacityCheckService 返回的
        # summary.rebarRatio 已经是**百分数**（如 0.352 表示 0.352%），
        # 显示时直接加 % 即可，不要再乘 100。
        # （踩过坑：乘 100 后显示成 35.2%，比实际大 100 倍）
        try:
            cap = CapacityCheckService(request)
            r = cap.run()
            self.total_as = cap.As
            self.single_width_mm = cap._single_girder_width_mm()
            self.girder_count = cap.girder_count
            self.rebar_ratio_pct = r["summary"].get("rebarRatio", 0.0)
            self.design_moment = cap.Md
        except Exception:
            self.total_as = 15000.0
            self.single_width_mm = 2400.0
            self.girder_count = 5
            self.rebar_ratio_pct = 0.35
            self.design_moment = 10000.0

        self.cover_mm = 60.0

    # ── 钢筋配置推算 ────────────────────────────────────────

    def _layout_rebar(self) -> List[RebarItem]:
        """
        推算钢筋配置

        策略：
            主筋：按总配筋面积反算，选用能排布的最大直径
            架立筋：按构造要求配 4Φ16
            箍筋：按间距 200mm 配双肢箍
            分布筋：按构造配 Φ12@200
        """
        As = self.total_as
        items: List[RebarItem] = []

        # ── 主筋 ──
        # 可用宽度（单梁腹板或底板）
        gt = self.girder_type
        if gt in ("T_BEAM", "I_BEAM"):
            zone_w = 300.0
        else:
            zone_w = min(self.single_width_mm * 0.8, 12000.0)

        avail = max(zone_w - 2 * (self.cover_mm + 12), 120.0)

        chosen_d = 25
        n_main = 0
        for d in (32, 28, 25, 22, 20):
            count = math.ceil(As / (math.pi * d * d / 4))
            per_row = max(2, int(avail / (d + 25)) + 1)
            rows = math.ceil(count / per_row)
            if rows <= 4:
                chosen_d, n_main = d, count
                break
        if n_main == 0:
            chosen_d = 32
            n_main = math.ceil(As / (math.pi * 32 * 32 / 4))

        # 主筋：直筋，长度 = 跨径 + 2×锚固（锚固取 40d）
        anchor = 40 * chosen_d / 1000.0
        main_len = self.span_m + 2 * anchor
        per_girder = n_main * self.girder_count

        items.append(RebarItem(
            mark="①",
            diameter=chosen_d,
            spec=f"{self.rebar_grade} Φ{chosen_d}",
            shape="直筋（主筋）",
            count=per_girder,
            singleLength=round(main_len, 2),
            totalLength=round(main_len * per_girder, 1),
            unitWeight=REBAR_UNIT_WEIGHT.get(chosen_d, 0.00617 * chosen_d ** 2),
            weight=round(main_len * per_girder *
                         REBAR_UNIT_WEIGHT.get(chosen_d, 0.00617 * chosen_d ** 2), 0),
        ))

        # ── 架立筋 ──
        stirrup_len = self.span_m + 0.6
        n_stirrup_top = 4 * self.girder_count
        items.append(RebarItem(
            mark="②",
            diameter=16,
            spec=f"{self.rebar_grade} Φ16",
            shape="直筋（架立筋）",
            count=n_stirrup_top,
            singleLength=round(stirrup_len, 2),
            totalLength=round(stirrup_len * n_stirrup_top, 1),
            unitWeight=REBAR_UNIT_WEIGHT[16],
            weight=round(stirrup_len * n_stirrup_top * REBAR_UNIT_WEIGHT[16], 0),
        ))

        # ── 箍筋 ──
        # 间距 200mm，沿跨径布置
        n_stirrup_each = int(self.span_m * 1000 / 200) + 1
        # 箍筋周长（腹板周长简化）
        web_w = 300.0 if gt in ("T_BEAM", "I_BEAM") else 2400.0
        stirrup_peri = 2 * (web_w + self.girder_h_mm) / 1000.0 + 0.4  # m，含弯钩
        n_stirrup = n_stirrup_each * self.girder_count

        items.append(RebarItem(
            mark="③",
            diameter=12,
            spec=f"{self.rebar_grade} Φ12",
            shape="箍筋（双肢，@200）",
            count=n_stirrup,
            singleLength=round(stirrup_peri, 2),
            totalLength=round(stirrup_peri * n_stirrup, 1),
            unitWeight=REBAR_UNIT_WEIGHT[12],
            weight=round(stirrup_peri * n_stirrup * REBAR_UNIT_WEIGHT[12], 0),
        ))

        # ── 桥面板分布筋 ──
        deck_len = self.span_m
        n_dist = int(deck_len * 1000 / 200) * 2  # 上下两层
        dist_len = self.single_width_mm / 1000.0

        items.append(RebarItem(
            mark="④",
            diameter=12,
            spec=f"{self.rebar_grade} Φ12",
            shape="分布筋（@200，双层）",
            count=n_dist,
            singleLength=round(dist_len, 2),
            totalLength=round(dist_len * n_dist, 1),
            unitWeight=REBAR_UNIT_WEIGHT[12],
            weight=round(dist_len * n_dist * REBAR_UNIT_WEIGHT[12], 0),
        ))

        return items

    # ── 主入口 ──────────────────────────────────────────────

    def render(self, sheet: str = "A2") -> str:
        """生成 SVG"""
        items = self._layout_rebar()

        d = Drawing(
            sheet=sheet,
            scale=25,
            title="主梁配筋图及钢筋表",
            subtitle=f"{self.rebar_grade}",
        )

        plotL = d.plotLeft + 12
        plotR = d.plotRight - 12
        plotB = d.plotBottom + TITLE_BLOCK_HEIGHT + 10
        plotT = d.plotTop - 12

        # ── 左侧：配筋断面大样 ──
        detail_w = (plotR - plotL) * 0.38
        self._draw_rebar_detail(
            d, plotL + 6, plotB + 8, detail_w - 12, plotT - plotB - 20, items
        )

        # ── 右侧：钢筋表 ──
        table_x = plotL + detail_w + 10
        table_w = plotR - table_x - 6
        self._draw_rebar_table(d, table_x, plotT - 8, table_w, items)

        # ── 标题栏 ──
        d._draw_title_block({"drawingNo": "B-03"})

        return d.render()

    # ── 配筋大样 ────────────────────────────────────────────

    def _draw_rebar_detail(
        self, d: Drawing,
        x0: float, y0: float, w: float, h: float,
        items: List[RebarItem],
    ) -> None:
        """
        绘制主梁断面的配筋大样

        绘制整片 T 梁断面（含翼缘），而非仅腹板——
        只画腹板会得到 300×2000 的细条，看不出构造，也不符合施工图习惯。
        """
        gt = self.girder_type
        if gt in ("T_BEAM", "I_BEAM"):
            sec_w = self.single_width_mm          # 含翼缘全宽
            t_flange = 250.0 if gt == "T_BEAM" else 200.0
            t_web = 300.0 if gt == "T_BEAM" else 240.0
            is_t = True
        else:
            sec_w = self.single_width_mm
            t_flange = 0.0
            t_web = sec_w
            is_t = False

        sec_h = self.girder_h_mm

        # 比例：断面宽高都放进 70% 的框
        scale = max(sec_w / (w * 0.72), sec_h / (h * 0.72))
        sc = 1.0 / scale

        pw = sec_w * sc
        ph = sec_h * sc

        # 居中
        cx = x0 + w / 2
        cy = y0 + h / 2
        sx = cx - pw / 2
        sy = cy - ph / 2

        # 断面轮廓
        if is_t:
            fh = t_flange * sc
            tw = t_web * sc
            pts = [
                (sx, sy + ph),                 # 左上（翼缘顶）
                (sx + pw, sy + ph),            # 右上
                (sx + pw, sy + ph - fh),       # 右翼缘底
                (sx + pw / 2 + tw / 2, sy + ph - fh),
                (sx + pw / 2 + tw / 2, sy),    # 右腹板底
                (sx + pw / 2 - tw / 2, sy),
                (sx + pw / 2 - tw / 2, sy + ph - fh),
                (sx, sy + ph - fh),
            ]
            d.polygon(pts, fill="#f7f9fc", style="thick")
        else:
            d.rect(sx, sy, pw, ph, fill="#f7f9fc", style="thick")

        # 箍筋（仅腹板范围）
        inset_v = (self.cover_mm + 6) * sc
        if is_t:
            sth_x = sx + pw / 2 - t_web / 2 * sc + inset_v
            sth_w = (t_web * sc) - 2 * inset_v
            sth_y = sy + inset_v
            sth_h = ph - t_flange * sc - 2 * inset_v
            d.rect(sth_x, sth_y, sth_w, sth_h,
                   fill="none", stroke="#8fa3b8", style="thin", dash="4 2")
        else:
            d.rect(sx + inset_v, sy + inset_v, pw - 2 * inset_v, ph - 2 * inset_v,
                   fill="none", stroke="#8fa3b8", style="thin", dash="4 2")

        # 主筋（底部，按实际根数画）
        main = items[0]
        n_per_girder = max(1, main.count // max(self.girder_count, 1))
        rows = 2 if n_per_girder > 6 else 1
        per_row = math.ceil(n_per_girder / rows)
        r_dot = max(0.9, main.diameter / 2 * sc)

        bar_zone_w = (t_web * sc) if is_t else (pw * 0.85)
        bar_y = sy + (self.cover_mm + 12 + main.diameter / 2) * sc

        for row in range(rows):
            yy = bar_y + row * (main.diameter + 30) * sc
            for k in range(per_row):
                xx = (sx + pw / 2 - bar_zone_w / 2 +
                      bar_zone_w * k / max(per_row - 1, 1))
                d.circle(xx, yy, r_dot, fill="#d69e2e", stroke="#b7791f",
                         style="thin")

        # 架立筋（翼缘内）
        top_y = sy + ph - (self.cover_mm + 20) * sc
        for k in range(4):
            xx = sx + pw * (0.2 + 0.2 * k)
            d.circle(xx, top_y, max(0.9, 8 * sc), fill="#d69e2e",
                     stroke="#b7791f", style="thin")

        # 编号引出
        d.leader(
            sx + pw / 2, bar_y,
            sx + pw / 2 + 16, bar_y - 8,
            f"① {n_per_girder}Φ{main.diameter}",
            1.8,
        )
        d.leader(
            sx + pw * 0.4, top_y,
            sx + pw * 0.4 - 18, top_y + 10,
            f"② 4Φ16",
            1.8,
            anchor="end",
        )
        d.leader(
            sx + pw / 2 - t_web / 2 * sc, sy + ph * 0.45,
            sx + pw / 2 - t_web / 2 * sc - 16, sy + ph * 0.45,
            f"③ Φ12@200",
            1.8,
            anchor="end",
        )

        # 尺寸标注
        d.dim_v(sy, sy + ph, sx - 14, f"{sec_h:.0f}", 1.9)
        d.dim_h(sx, sx + pw, sy - 8, f"{sec_w:.0f}", 1.9)
        if is_t:
            d.dim_h(sx + pw / 2 - t_web / 2 * sc, sx + pw / 2 + t_web / 2 * sc,
                    sy - 15, f"{t_web:.0f}", 1.7)

        # 标题
        d.text(x0 + w / 2, y0 + h + 6, "主梁配筋断面大样", 2.4, weight="bold")
        d.text(x0 + w / 2, y0 + h + 1,
               f"比例 1:{int(scale)}", 1.7, color="#888888")

        # 配筋率说明
        d.text(x0 + w / 2, y0 - 4,
               f"ρ = {self.rebar_ratio_pct:.3f}%　保护层 {self.cover_mm:.0f} mm",
               1.8, color="#5b6b7c")

    # ── 钢筋表 ──────────────────────────────────────────────

    def _draw_rebar_table(
        self, d: Drawing,
        x0: float, y0: float, w: float,
        items: List[RebarItem],
    ) -> None:
        """绘制钢筋明细表"""
        d.text(x0 + w / 2, y0 + 6, "钢筋明细表", 2.6, weight="bold",
               color="#0d47a1")

        # 列定义（相对宽度比例）
        cols = [
            ("编号", 0.07),
            ("规格", 0.14),
            ("形状", 0.22),
            ("根数", 0.08),
            ("单长(m)", 0.11),
            ("总长(m)", 0.12),
            ("单位重(kg/m)", 0.14),
            ("总重(kg)", 0.12),
        ]

        row_h = 7.0
        table_top = y0 - 4
        table_w = w

        # 表头
        hdr_y = table_top - row_h
        d.rect(x0, hdr_y, table_w, row_h, fill="#eef5ff", style="medium")

        # 列分隔与标题
        cx = x0
        for name, frac in cols:
            cw = table_w * frac
            d.text(cx + cw / 2, hdr_y + 2.4, name, 1.8, weight="bold")
            cx += cw
            if cx < x0 + table_w - 1:
                d.line(cx, hdr_y, cx, hdr_y + row_h, "thin")
        d.line(x0, hdr_y, x0 + table_w, hdr_y, "medium")

        # 数据行
        total_weight = 0.0
        y_row = hdr_y
        for i, it in enumerate(items):
            y_row -= row_h
            fill = "#ffffff" if i % 2 == 0 else "#fafbfc"
            d.rect(x0, y_row, table_w, row_h, fill=fill, style="thin")

            vals = [
                it.mark,
                it.spec,
                it.shape,
                f"{it.count:,}",
                f"{it.singleLength:.2f}",
                f"{it.totalLength:,.1f}",
                f"{it.unitWeight:.3f}",
                f"{it.weight:,.0f}",
            ]

            cx = x0
            for (name, frac), v in zip(cols, vals):
                cw = table_w * frac
                align = "middle" if name in ("编号", "根数") else "middle"
                d.text(cx + cw / 2, y_row + 2.3, v, 1.7, anchor=align)
                cx += cw
                if cx < x0 + table_w - 1:
                    d.line(cx, y_row, cx, y_row + row_h, "thin")

            total_weight += it.weight

        # 合计行
        y_row -= row_h
        d.rect(x0, y_row, table_w, row_h, fill="#f0f7ff", style="medium")
        d.text(x0 + table_w * 0.55, y_row + 2.4,
               "钢筋总重合计", 1.9, weight="bold", anchor="middle")
        d.text(x0 + table_w * 0.94, y_row + 2.4,
               f"{total_weight:,.0f} kg", 1.9, weight="bold", anchor="middle")

        # 说明
        note_y = y_row - 6
        notes = [
            f"1. 钢筋采用 {self.rebar_grade}，fy = {360 if '400' in self.rebar_grade else 435} MPa。",
            "2. 单位重量按 0.00617×d² 计算。",
            "3. 主筋锚固长度按 40d 计，箍筋含弯钩增量。",
            f"4. 全桥主梁钢筋总重 {total_weight / 1000:.2f} t。",
            "5. 本表为方案阶段估算，施工图阶段应按实际配筋图复核。",
        ]
        for i, n in enumerate(notes):
            d.text(x0, note_y - i * 4.0, n, 1.7,
                   anchor="start", color="#666666")

    # ── 元数据 ──────────────────────────────────────────────

    def metadata(self) -> Dict[str, Any]:
        items = self._layout_rebar()
        total_w = sum(it.weight for it in items)
        return {
            "code": "B-03",
            "name": "主梁配筋图及钢筋表",
            "sheet": "A2",
            "totalRebarArea": round(self.total_as, 0),
            "rebarRatio": round(self.rebar_ratio_pct, 4),
            "cover": self.cover_mm,
            "items": [
                {
                    "mark": it.mark,
                    "spec": it.spec,
                    "shape": it.shape,
                    "count": it.count,
                    "singleLength": it.singleLength,
                    "totalLength": it.totalLength,
                    "weight": it.weight,
                }
                for it in items
            ],
            "totalWeight": round(total_w, 0),
            "totalWeightTon": round(total_w / 1000.0, 2),
        }
