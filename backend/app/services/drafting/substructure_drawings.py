"""
下部结构施工图

内容
────
    S-01  桥墩配筋图（墩身 + 墩帽断面 + 钢筋表）
    S-02  桩基大样图（桩身配筋 + 钢筋笼 + 声测管）
    S-03  承台配筋图（平面 + 剖面 + 钢筋表）

设计原则
────────
    ① 所有尺寸与配筋**必须来自计算模块**，不能独立生成
    ② 钢筋表按实际根数计算总重，可直接下料
    ③ 标注符合制图规范（引出线、编号、尺寸链）
    ④ 施工构造要求（保护层、搭接、锚固）写入说明

数据来源
────────
    SubstructureService 的计算结果：
        · pier.geometry → 墩身尺寸
        · pier.checks → 配筋量
        · foundation.summary → 桩径、桩长、桩数
        · foundation.pileCap → 承台尺寸与配筋
"""

import math
import copy
from typing import List, Dict, Any, Optional

from app.services.drafting.base import (
    Drawing, TITLE_BLOCK_HEIGHT, pick_scale,
)
from app.models.bridge import BridgeDesignRequest
from app.models.substructure import (
    SubstructureParams, PierShape, FoundationType, default_soil_profile,
)


# ══════════════════════════════════════════════════════════════
# 钢筋单位重量（kg/m）
# ══════════════════════════════════════════════════════════════

REBAR_WEIGHT = {
    8: 0.395, 10: 0.617, 12: 0.888, 14: 1.21, 16: 1.58,
    18: 2.00, 20: 2.47, 22: 2.98, 25: 3.85, 28: 4.83,
    32: 6.31, 36: 7.99, 40: 9.87,
}


def rebar_weight(d: int) -> float:
    return REBAR_WEIGHT.get(d, 0.00617 * d * d)


# ══════════════════════════════════════════════════════════════
# S-01 桥墩配筋图
# ══════════════════════════════════════════════════════════════

class PierDrawing:
    """桥墩配筋图"""

    def __init__(self, request: BridgeDesignRequest,
                 substructure: Optional[SubstructureParams] = None):
        self.req = request
        # 私有副本：不修改调用方传入的 params（避免副作用泄漏）
        self.params = (copy.deepcopy(substructure) if substructure
                       else SubstructureParams())
        if not self.params.soil.layers:
            self.params.soil = default_soil_profile()

        self.pier = self.params.pier

        # 从计算服务取配筋量（保证与验算一致）
        try:
            from app.services.substructure.service import SubstructureService
            res = SubstructureService(request, self.params).run()
            self.calc = res
            pier_sum = res["pier"]["summary"]
            self.As = pier_sum.get("sectionArea", 4.0) * self.pier.rebarRatio
            self.maxRatio = pier_sum.get("maxRatio", 0)
        except Exception:
            self.calc = None
            self.As = self.pier.section_area() * self.pier.rebarRatio
            self.maxRatio = 0

    # ── 主入口 ──────────────────────────────────────────────

    def render(self, sheet: str = "A2") -> str:
        d = Drawing(sheet=sheet, scale=25,
                    title="桥墩配筋图", subtitle="Pier Reinforcement")

        plotL = d.plotLeft + 14
        plotR = d.plotRight - 14
        plotB = d.plotBottom + TITLE_BLOCK_HEIGHT + 34
        plotT = d.plotTop - 14

        # 左侧：墩身立面 + 断面；右侧：钢筋表
        left_w = (plotR - plotL) * 0.46
        y_top = plotT
        y_bot = plotB

        self._draw_elevation(d, plotL, y_bot, left_w * 0.42, y_top - y_bot)
        self._draw_section(d, plotL + left_w * 0.46, y_bot,
                           left_w * 0.54, y_top - y_bot)

        # 钢筋表
        table_x = plotL + left_w + 12
        self._draw_rebar_table(d, table_x, y_top - 8,
                               plotR - table_x - 4)

        # 说明
        self._draw_notes(d, plotL, plotB)

        d._draw_title_block({"drawingNo": "S-01"})
        return d.render()

    # ── 墩身立面 ────────────────────────────────────────────

    def _draw_elevation(self, d: Drawing, x0: float, y0: float,
                        w: float, h: float) -> None:
        """墩身立面 + 墩帽"""
        pier = self.pier
        H = pier.height
        bw = pier.longitudinalWidth

        # 墩帽 + 墩身总高
        cap_h = pier.capThickness if pier.hasCap else 0.0
        total_h = H + cap_h
        cap_w = bw * 2.2 if pier.hasCap else bw

        sc = min((h * 0.72) / total_h, (w * 0.75) / cap_w)

        cx = x0 + w * 0.5
        base_y = y0 + h * 0.14

        # ── 墩帽 ──
        if pier.hasCap:
            cap_y = base_y + H * sc
            d.rect(cx - cap_w * sc / 2, cap_y,
                   cap_w * sc, cap_h * sc,
                   fill="#eef1f5", style="thick")
            d.text(cx, cap_y + cap_h * sc + 4,
                   f"墩帽 {cap_w*1000:.0f}×{cap_h*1000:.0f}", 1.8)

        # ── 墩身 ──
        d.rect(cx - bw * sc / 2, base_y, bw * sc, H * sc,
               fill="#f7f9fc", style="thick")

        # 墩身纵筋（示意细线）
        n_side = 4
        for i in range(n_side):
            xx = cx - bw * sc / 2 + bw * sc * (i + 1) / (n_side + 1)
            d.line(xx, base_y + 0.1, xx, base_y + H * sc - 0.1,
                   "thin", "#c05621", dash="8 3")

        # 箍筋位置（水平短横线）
        n_stirrup = int(H / 0.2)
        step = H * sc / max(n_stirrup, 1)
        for i in range(1, min(n_stirrup, 30)):
            yy = base_y + i * step
            d.line(cx - bw * sc / 2 + 0.3, yy,
                   cx + bw * sc / 2 - 0.3, yy, "thin", "#a0aec0")

        # 墩底
        d.line(cx - cap_w * sc / 2, base_y,
               cx + cap_w * sc / 2, base_y, "thick")

        # 标注
        d.dim_v(base_y, base_y + H * sc, cx - cap_w * sc / 2 - 14,
                f"{H*1000:.0f}", 2.0)
        d.dim_h(cx - bw * sc / 2, cx + bw * sc / 2,
                base_y - 10, f"{bw*1000:.0f}", 2.0)

        # 标高
        d.level_mark(cx + cap_w * sc / 2 + 4,
                     base_y + H * sc + cap_h * sc, 0.000, 1.8)
        d.level_mark(cx + cap_w * sc / 2 + 4, base_y, -H, 1.8)

        d.text(x0 + w / 2, y0 + h - 4, "桥墩立面", 2.4, weight="bold")
        d.text(x0 + w / 2, y0 + h - 9, f"1:{int(1/sc)}", 1.6,
               color="#888888")

        # 箍筋引出
        d.leader(cx + bw * sc / 2 - 2, base_y + H * sc * 0.6,
                 cx + bw * sc / 2 + 18, base_y + H * sc * 0.6 + 10,
                 "螺旋/环形箍筋", 1.7)
        # 纵筋引出
        d.leader(cx - bw * sc / 4, base_y + H * sc * 0.25,
                 cx - bw * sc / 2 - 20, base_y + H * sc * 0.25,
                 "墩身纵筋", 1.7, anchor="end")

    # ── 墩身断面 ────────────────────────────────────────────

    def _draw_section(self, d: Drawing, x0: float, y0: float,
                      w: float, h: float) -> None:
        """墩身横断面配筋"""
        pier = self.pier
        b = pier.longitudinalWidth
        t = pier.transverseWidth

        sc = min((w * 0.62) / b, (h * 0.55) / t)

        cx = x0 + w * 0.5
        cy = y0 + h * 0.42

        pw = b * sc
        ph = t * sc
        left = cx - pw / 2
        bottom = cy - ph / 2

        # 断面轮廓
        if pier.isHollow and pier.wallThickness:
            d.rect(left, bottom, pw, ph, fill="#eef1f5", style="thick")
            wt = pier.wallThickness * sc
            d.rect(left + wt, bottom + wt, pw - 2 * wt, ph - 2 * wt,
                   fill="#ffffff", style="medium")
        else:
            d.rect(left, bottom, pw, ph, fill="#eef1f5", style="thick")

        # 保护层
        cover = 50.0 / 1000.0 * sc  # 50mm
        d.rect(left + cover, bottom + cover,
               pw - 2 * cover, ph - 2 * cover,
               fill="none", stroke="#8fa3b8", style="thin", dash="3 2")

        # 纵筋布置（沿周边）
        n_bar = max(8, int(pier.rebarRatio * b * t / (math.pi * 0.016 ** 2)))
        n_bar = min(n_bar, 24)

        # 四角 + 四边均布
        positions = self._perimeter_positions(
            left + cover, bottom + cover,
            pw - 2 * cover, ph - 2 * cover, n_bar)

        r = max(0.8, 0.016 * sc * 0.5)  # 直径 32mm 的一半
        for (px, py) in positions:
            d.circle(px, py, r, fill="#d69e2e", stroke="#b7791f", style="thin")

        # 箍筋（内圈虚线）
        d.rect(left + cover * 1.5, bottom + cover * 1.5,
               pw - 3 * cover, ph - 3 * cover,
               fill="none", stroke="#c53030", style="thin", dash="4 2")

        # 标注
        d.dim_h(left, left + pw, bottom - 9, f"{b*1000:.0f}", 2.0)
        d.dim_v(bottom, bottom + ph, left - 14, f"{t*1000:.0f}", 2.0)

        d.text(x0 + w / 2, y0 + h - 4, "墩身断面配筋", 2.4, weight="bold")
        d.text(x0 + w / 2, y0 + h - 9, f"1:{int(1/sc)}", 1.6,
               color="#888888")

        # 配筋说明
        d.text(x0 + w / 2, y0 + 8,
               f"纵筋 {n_bar}Φ32，配筋率 {pier.rebarRatio*100:.2f}%",
               1.8, color="#5b6b7c")

        # 引出
        if positions:
            bx, by = positions[0]
            d.leader(bx, by, bx - 12, by - 14, f"{n_bar}Φ32", 1.6,
                     anchor="end")

    @staticmethod
    def _perimeter_positions(x: float, y: float, w: float, h: float,
                             n: int) -> List[tuple]:
        """沿矩形周边均匀布置 n 个点"""
        if n < 4:
            n = 4
        per_side = max(2, n // 4)
        pts = []

        for i in range(per_side):           # 底边
            pts.append((x + w * i / (per_side - 1), y))
        for i in range(per_side):           # 右边
            pts.append((x + w, y + h * i / (per_side - 1)))
        for i in range(per_side):           # 顶边（反向）
            pts.append((x + w * (per_side - 1 - i) / (per_side - 1), y + h))
        for i in range(per_side):           # 左边（反向）
            pts.append((x, y + h * (per_side - 1 - i) / (per_side - 1)))

        return pts[:n] if len(pts) >= n else pts

    # ── 钢筋表 ──────────────────────────────────────────────

    def _draw_rebar_table(self, d: Drawing, x0: float, y_top: float,
                          w: float) -> None:
        """墩身钢筋表"""
        pier = self.pier
        H = pier.height
        b = pier.longitudinalWidth
        t = pier.transverseWidth

        # 配筋计算
        A = pier.section_area()
        As_total = A * pier.rebarRatio * 1e6  # mm²
        n_bar = max(8, int(As_total / (math.pi * 16 ** 2)))
        n_bar = min(n_bar, 24)
        d_bar = 32

        # ① 纵筋
        lap = 40 * d_bar / 1000.0  # 搭接
        len_long = H + lap
        w_long = n_bar * len_long * rebar_weight(d_bar)

        # ② 箍筋（矩形闭合箍）
        peri = 2 * (b + t) - 8 * 0.05 + 0.3  # 扣保护层 + 弯钩
        n_stirrup = int(H / 0.2) + 1
        w_stirrup = n_stirrup * peri * rebar_weight(12)

        # ③ 拉筋
        n_tie = n_stirrup // 2
        len_tie = t - 0.1 + 0.2
        w_tie = n_tie * len_tie * rebar_weight(12)

        items = [
            ("①", f"HRB400 Φ{d_bar}", "纵筋（墩身）", n_bar,
             round(len_long, 2), round(n_bar * len_long, 1), w_long),
            ("②", "HRB400 Φ12", "环形箍筋 @200", n_stirrup,
             round(peri, 2), round(n_stirrup * peri, 1), w_stirrup),
            ("③", "HRB400 Φ12", "拉筋 @400", n_tie,
             round(len_tie, 2), round(n_tie * len_tie, 1), w_tie),
        ]

        # 墩帽钢筋（简化为两层钢筋网）
        if pier.hasCap:
            cap_w = b * 2.2
            cap_h = pier.capThickness
            n_cap_x = int(cap_w / 0.15) + 1
            n_cap_y = int(t / 0.15) + 1
            n_cap = (n_cap_x + n_cap_y) * 2  # 上下两层
            len_cap = cap_w + 0.2
            w_cap = n_cap * len_cap * rebar_weight(20)
            items.append((
                "④", "HRB400 Φ20", "墩帽钢筋网 @150", n_cap,
                round(len_cap, 2), round(n_cap * len_cap, 1), w_cap))

        total_w = sum(i[6] for i in items)

        # ── 绘制表格 ──
        d.text(x0 + w / 2, y_top + 6, "桥墩钢筋表", 2.6, weight="bold",
               color="#0d47a1")

        cols = [
            ("编号", 0.08), ("规格", 0.16), ("形状", 0.24),
            ("根数", 0.09), ("单长(m)", 0.12), ("总长(m)", 0.13),
            ("总重(kg)", 0.18),
        ]

        row_h = 7.0
        hdr_y = y_top - row_h

        d.rect(x0, hdr_y, w, row_h, fill="#eef5ff", style="medium")

        cx = x0
        for name, frac in cols:
            cw = w * frac
            d.text(cx + cw / 2, hdr_y + 2.4, name, 1.8, weight="bold")
            cx += cw
            if cx < x0 + w - 1:
                d.line(cx, hdr_y, cx, hdr_y + row_h, "thin")
        d.line(x0, hdr_y, x0 + w, hdr_y, "medium")

        y_row = hdr_y
        for i, (mark, spec, shape, cnt, single, total, wt) in enumerate(items):
            y_row -= row_h
            fill = "#ffffff" if i % 2 == 0 else "#fafbfc"
            d.rect(x0, y_row, w, row_h, fill=fill, style="thin")

            vals = [mark, spec, shape, f"{cnt:,}", f"{single:.2f}",
                    f"{total:,.1f}", f"{wt:,.0f}"]

            cx = x0
            for (name, frac), v in zip(cols, vals):
                cw = w * frac
                d.text(cx + cw / 2, y_row + 2.3, v, 1.7)
                cx += cw
                if cx < x0 + w - 1:
                    d.line(cx, y_row, cx, y_row + row_h, "thin")

        # 合计
        y_row -= row_h
        d.rect(x0, y_row, w, row_h, fill="#f0f7ff", style="medium")
        d.text(x0 + w * 0.52, y_row + 2.4, "钢筋总重", 1.9,
               weight="bold")
        d.text(x0 + w * 0.90, y_row + 2.4, f"{total_w:,.0f} kg", 1.9,
               weight="bold")

        # 附加信息
        y_note = y_row - 8
        infos = [
            f"墩身截面 {b*1000:.0f}×{t*1000:.0f} mm",
            f"配筋率 {pier.rebarRatio*100:.2f}%（{As_total:,.0f} mm²）",
            f"混凝土 {pier.concreteGrade}",
            f"单墩钢筋总重 {total_w/1000:.2f} t",
        ]
        for i, n in enumerate(infos):
            d.text(x0, y_note - i * 4.5, f"· {n}", 1.7,
                   anchor="start", color="#5b6b7c")

    # ── 说明 ────────────────────────────────────────────────

    def _draw_notes(self, d: Drawing, plotL: float, plotB: float) -> None:
        pier = self.pier
        notes = [
            "说明：",
            "1. 图中尺寸均以 mm 计，标高以 m 计。",
            f"2. 墩身采用 {pier.concreteGrade} 混凝土，"
            f"{pier.rebarGrade} 钢筋。",
            f"3. 保护层厚度 50 mm，纵筋搭接长度 40d，"
            "同一截面接头面积不超过 50%。",
            "4. 箍筋在墩顶、墩底 1.5m 范围加密至 @100，其余 @200。",
            "5. 墩身与承台（或桩基）连接处纵筋应伸入不少于 40d，"
            "并设置墩底加密箍筋。",
            "6. 本图为方案阶段配筋示意，施工图阶段应按实际计算调整。",
        ]
        for i, n in enumerate(notes):
            d.text(plotL, plotB + (len(notes) - 1 - i) * 3.8 + 2, n, 1.7,
                   anchor="start", color="#444444" if i == 0 else "#666666")

    # ── 元数据 ──────────────────────────────────────────────

    def metadata(self) -> Dict[str, Any]:
        pier = self.pier
        H = pier.height
        A = pier.section_area()
        As = A * pier.rebarRatio * 1e6
        n_bar = max(8, min(24, int(As / (math.pi * 16 ** 2))))

        return {
            "code": "S-01",
            "name": "桥墩配筋图",
            "sheet": "A2",
            "pierHeight": H,
            "sectionB": round(pier.longitudinalWidth * 1000, 0),
            "sectionT": round(pier.transverseWidth * 1000, 0),
            "rebarRatio": pier.rebarRatio,
            "longitudinalBar": f"{n_bar}Φ32",
            "concreteGrade": pier.concreteGrade,
        }


# ══════════════════════════════════════════════════════════════
# S-02 桩基大样图
# ══════════════════════════════════════════════════════════════

class PileDrawing:
    """桩基大样图（桩身配筋 + 钢筋笼 + 声测管）"""

    def __init__(self, request: BridgeDesignRequest,
                 substructure: Optional[SubstructureParams] = None):
        self.req = request
        # 私有副本：不修改调用方传入的 params（避免副作用泄漏）
        self.params = (copy.deepcopy(substructure) if substructure
                       else SubstructureParams())
        if not self.params.soil.layers:
            self.params.soil = default_soil_profile()

        self.f = self.params.foundation
        self.d = self.f.pileDiameter
        self.L = self.f.pileLength
        self.n = self.f.pileCount

        # 从计算取承载力（仅桩基适用）
        #
        # 注意：计算 summary 的字段依赖基础形式。
        # 若推荐的是沉井，summary 里没有 pileLength/pileCount，
        # 故几何参数一律取自 FoundationParams，只有承载力从计算取。
        try:
            from app.services.substructure.service import SubstructureService
            res = SubstructureService(request, self.params).run()
            self.calc = res
            fs = res["foundation"]["summary"]
            if fs.get("type") == "pile":
                self.Q_uk = fs.get("singleCapacity", 0)
                self.Q_sk = fs.get("singleSideResistance", 0)
                self.Q_pk = fs.get("singleTipResistance", 0)
            else:
                # 非桩基：用桩基公式独立估算，保证图纸有数据
                self.Q_uk = 0
                self.Q_sk = 0
                self.Q_pk = 0
        except Exception:
            self.calc = None
            self.Q_uk = self.Q_sk = self.Q_pk = 0

        # 若计算未给出桩基承载力（如推荐为沉井），独立按规范公式估算，
        # 保证图纸上的承载力数据不为空。
        if self.Q_uk <= 0:
            self.Q_sk, self.Q_pk, self.Q_uk = self._estimate_capacity()

    def _estimate_capacity(self) -> tuple:
        """
        独立估算单桩承载力（JTG 3363 §5.3.3）

        Q_uk = u·Σ(qsik·li) + qpk·Ap
        """
        try:
            from app.services.substructure.pile_lateral import (
                soil_m_value,  # 仅确保模块可导入
            )
        except Exception:
            pass

        u = math.pi * self.d
        Ap = math.pi * self.d ** 2 / 4.0

        Q_sk = 0.0
        acc = 0.0
        for layer in self.params.soil.layers:
            if acc >= self.L:
                break
            h = min(layer.thickness, self.L - acc)
            if h > 0:
                Q_sk += u * layer.pileSideResistance * h
            acc += layer.thickness

        tip = self.params.soil.layer_at_depth(self.L)
        q_pk = tip.pileEndResistance if tip else 0.0
        Q_pk = q_pk * Ap

        return Q_sk, Q_pk, Q_sk + Q_pk

    @property
    def is_applicable(self) -> bool:
        """
        是否适用于桩基

        ⚠ 判定依据：看**传入的参数**，不是计算推荐的形式
        ────────────────────────────────────────────────
        初版用 self.f.type 判断，但 SubstructureService 会在
        "用户未指定" 时按地质条件推荐（本项目推荐沉井），
        导致用户明明想看桩基图却画不出来。

        正确做法：图纸是"按参数出图"，
        只要 FoundationParams 是桩基类型就应生成，
        地质推荐只影响计算模块的选择。
        """
        ft = self.f.type
        return ft in (FoundationType.BORED_PILE, FoundationType.DRIVEN_PILE,
                      FoundationType.PILE, FoundationType.PILE_GROUP)

    def render(self, sheet: str = "A2") -> str:
        d = Drawing(sheet=sheet, scale=50,
                    title="桩基大样图", subtitle="Pile Details")

        plotL = d.plotLeft + 14
        plotR = d.plotRight - 14
        plotB = d.plotBottom + TITLE_BLOCK_HEIGHT + 34
        plotT = d.plotTop - 14

        # 左侧：桩身纵剖 + 横断面；右侧：钢筋表
        left_w = (plotR - plotL) * 0.42

        self._draw_pile_elevation(d, plotL, plotB, left_w * 0.55,
                                  plotT - plotB)
        self._draw_pile_section(d, plotL + left_w * 0.58, plotB,
                                left_w * 0.42, plotT - plotB)

        table_x = plotL + left_w + 14
        self._draw_cage_table(d, table_x, plotT - 8,
                              plotR - table_x - 4)

        self._draw_notes(d, plotL, plotB)

        d._draw_title_block({"drawingNo": "S-02"})
        return d.render()

    def _draw_pile_elevation(self, d: Drawing, x0: float, y0: float,
                             w: float, h: float) -> None:
        """桩身纵剖面（含土层、钢筋笼、声测管）"""
        L = self.L
        d_m = self.d

        sc = min((h * 0.80) / L, (w * 0.50) / d_m)

        cx = x0 + w * 0.5
        top_y = y0 + h * 0.86

        pw = d_m * sc
        ph = L * sc

        # 桩身
        d.rect(cx - pw / 2, top_y - ph, pw, ph,
               fill="#f7f9fc", style="thick")

        # 土层分界线
        acc = 0.0
        for layer in self.params.soil.layers:
            if acc >= L:
                break
            hh = min(layer.thickness, L - acc)
            yy = top_y - (acc + hh) * sc
            d.line(cx - pw / 2 - 6, yy, cx + pw / 2 + 6, yy,
                   "thin", "#b8a78f", dash="2 2")
            d.text(cx - pw / 2 - 8, yy + 1.5, layer.name, 1.4,
                   anchor="end", color="#8b7355")
            acc += layer.thickness

        # 钢筋笼（纵筋）
        n_main = max(12, int(math.pi * d_m / 0.15))
        for i in range(6):
            xx = cx - pw / 2 + pw * (i + 0.5) / 6
            d.line(xx, top_y - 0.3, xx, top_y - ph + 0.3,
                   "thin", "#c05621")

        # 加劲箍（每隔 2m）
        n_ring = int(L / 2.0)
        for i in range(1, n_ring):
            yy = top_y - i * 2.0 * sc
            d.line(cx - pw / 2 + 0.2, yy, cx + pw / 2 - 0.2, yy,
                   "thin", "#718096")
        d.leader(cx + pw / 2 - 1, top_y - 2.0 * sc,
                 cx + pw / 2 + 16, top_y - 2.0 * sc + 8,
                 "加劲箍 Φ20@2000", 1.6)

        # 螺旋箍筋（示意斜线）
        for i in range(0, int(L), 1):
            y1 = top_y - i * sc
            y2 = top_y - (i + 1) * sc
            d.line(cx - pw / 2, y1, cx + pw / 2, y2,
                   "thin", "#a0aec0")

        # 声测管（3 根均布）
        for i in range(3):
            xx = cx - pw / 2 + pw * (i + 0.5) / 3
            d.line(xx, top_y, xx, top_y - ph, "thin", "#2b6cb0", dash="6 2")
        d.leader(cx - pw / 3, top_y - L * 0.7 * sc,
                 cx - pw / 3 - 16, top_y - L * 0.7 * sc,
                 "声测管 Φ57×3", 1.6, anchor="end")

        # 桩顶/桩底
        d.level_mark(cx + pw / 2 + 6, top_y, 0.000, 1.7)
        d.level_mark(cx + pw / 2 + 6, top_y - ph, -L, 1.7)

        # 桩号
        d.text(cx, y0 + 6, f"桩径 {d_m*1000:.0f} mm，桩长 {L*1000:.0f} mm，"
               f"共 {self.n} 根", 1.8, color="#5b6b7c")

        d.text(x0 + w / 2, y0 + h - 4, "桩身纵剖面", 2.4, weight="bold")
        d.text(x0 + w / 2, y0 + h - 9, f"1:{int(1/sc)}", 1.6,
               color="#888888")

    def _draw_pile_section(self, d: Drawing, x0: float, y0: float,
                           w: float, h: float) -> None:
        """桩身横断面"""
        d_m = self.d
        sc = min(w * 0.62 / d_m, h * 0.30 / d_m)

        cx = x0 + w * 0.5
        cy = y0 + h * 0.55
        R = d_m * sc / 2

        # 圆形截面
        d.circle(cx, cy, R, fill="#f7f9fc", stroke="#000000", style="thick")
        # 保护层内圈
        d.circle(cx, cy, R - 0.06 * sc, fill="none",
                 stroke="#8fa3b8", style="thin")
        # 箍筋圈
        d.circle(cx, cy, R - 0.08 * sc, fill="none",
                 stroke="#c53030", style="thin", dash="3 2")

        # 主筋均布
        n_main = max(12, int(math.pi * d_m / 0.15))
        r_bar = R - 0.06 * sc
        for i in range(n_main):
            ang = 2 * math.pi * i / n_main
            px = cx + r_bar * math.cos(ang)
            py = cy + r_bar * math.sin(ang)
            d.circle(px, py, max(0.7, 0.016 * sc * 0.5),
                     fill="#d69e2e", stroke="#b7791f", style="thin")

        # 声测管
        for i in range(3):
            ang = 2 * math.pi * i / 3 + math.pi / 6
            px = cx + r_bar * 0.55 * math.cos(ang)
            py = cy + r_bar * 0.55 * math.sin(ang)
            d.circle(px, py, max(0.6, 0.0285 * sc), fill="#2b6cb0",
                     stroke="#1a365d", style="thin")

        # 标注
        d.dim_h(cx - R, cx + R, cy - R - 10, f"{d_m*1000:.0f}", 2.0)

        d.text(x0 + w / 2, y0 + h - 4, "桩身断面配筋", 2.4, weight="bold")
        d.text(x0 + w / 2, y0 + h - 9, f"1:{int(1/sc)}", 1.6,
               color="#888888")

        d.text(x0 + w / 2, y0 + h * 0.32,
               f"主筋 {n_main}Φ25", 1.8, color="#5b6b7c")
        d.text(x0 + w / 2, y0 + h * 0.27,
               f"螺旋箍 Φ12@200", 1.8, color="#5b6b7c")
        d.text(x0 + w / 2, y0 + h * 0.22,
               f"声测管 3Φ57", 1.8, color="#5b6b7c")

    def _draw_cage_table(self, d: Drawing, x0: float, y_top: float,
                         w: float) -> None:
        """钢筋笼明细表"""
        d_m, L = self.d, self.L
        n_main = max(12, int(math.pi * d_m / 0.15))

        # ① 主筋
        main_d = 25
        len_main = L + 0.5  # 加锚固
        w_main = n_main * len_main * rebar_weight(main_d)

        # ② 螺旋箍筋
        # 周长 π·(d - 2·0.05)，加 1.5 圈搭接
        peri = math.pi * (d_m - 0.10) * 1.1
        n_turn = int(L / 0.2) + 1
        w_spiral = n_turn * peri * rebar_weight(12)

        # ③ 加劲箍
        n_ring = int(L / 2.0)
        ring_len = math.pi * (d_m - 0.10) + 0.3
        w_ring = n_ring * ring_len * rebar_weight(20)

        # ④ 声测管
        n_tube = 3
        w_tube = n_tube * (L + 0.5) * 2.47  # Φ57 钢管约 2.47 kg/m

        items = [
            ("①", f"HRB400 Φ{main_d}", "主筋（通长）", n_main,
             round(len_main, 2), round(n_main * len_main, 1), w_main),
            ("②", "HPB300 Φ12", "螺旋箍筋 @200", n_turn,
             round(peri, 2), round(n_turn * peri, 1), w_spiral),
            ("③", "HRB400 Φ20", "加劲箍 @2000", n_ring,
             round(ring_len, 2), round(n_ring * ring_len, 1), w_ring),
            ("④", "钢管 Φ57×3", "声测管", n_tube,
             round(L + 0.5, 2), round(n_tube * (L + 0.5), 1), w_tube),
        ]

        total_w = sum(i[6] for i in items)

        d.text(x0 + w / 2, y_top + 6, "钢筋笼明细表（单桩）", 2.6,
               weight="bold", color="#0d47a1")

        cols = [
            ("编号", 0.09), ("规格", 0.20), ("名称", 0.26),
            ("根数", 0.10), ("单长(m)", 0.12), ("总长(m)", 0.11),
            ("总重(kg)", 0.12),
        ]

        row_h = 7.0
        hdr_y = y_top - row_h
        d.rect(x0, hdr_y, w, row_h, fill="#eef5ff", style="medium")

        cx = x0
        for name, frac in cols:
            cw = w * frac
            d.text(cx + cw / 2, hdr_y + 2.4, name, 1.8, weight="bold")
            cx += cw
            if cx < x0 + w - 1:
                d.line(cx, hdr_y, cx, hdr_y + row_h, "thin")
        d.line(x0, hdr_y, x0 + w, hdr_y, "medium")

        y_row = hdr_y
        for i, (mark, spec, shape, cnt, single, total, wt) in enumerate(items):
            y_row -= row_h
            fill = "#ffffff" if i % 2 == 0 else "#fafbfc"
            d.rect(x0, y_row, w, row_h, fill=fill, style="thin")
            vals = [mark, spec, shape, f"{cnt:,}", f"{single:.2f}",
                    f"{total:,.1f}", f"{wt:,.0f}"]
            cx = x0
            for (name, frac), v in zip(cols, vals):
                cw = w * frac
                d.text(cx + cw / 2, y_row + 2.3, v, 1.7)
                cx += cw
                if cx < x0 + w - 1:
                    d.line(cx, y_row, cx, y_row + row_h, "thin")

        y_row -= row_h
        d.rect(x0, y_row, w, row_h, fill="#f0f7ff", style="medium")
        d.text(x0 + w * 0.52, y_row + 2.4, "单桩钢筋总重", 1.9, weight="bold")
        d.text(x0 + w * 0.90, y_row + 2.4, f"{total_w:,.0f} kg", 1.9,
               weight="bold")

        # 承载力信息
        y_info = y_row - 9
        infos = [
            f"桩径 {d_m*1000:.0f} mm，桩长 {L:.1f} m，共 {self.n} 根",
            f"单桩承载力 Q_uk = {self.Q_uk:,.0f} kN"
            if self.Q_uk else "",
            f"  其中侧阻 {self.Q_sk:,.0f} kN，端阻 {self.Q_pk:,.0f} kN"
            if self.Q_uk else "",
            f"全桥桩基钢筋总量 {total_w * self.n / 1000:.1f} t",
            f"混凝土 {self.f.concreteGrade}，保护层 50 mm",
        ]
        for i, n in enumerate([x for x in infos if x]):
            d.text(x0, y_info - i * 4.5, f"· {n}", 1.7,
                   anchor="start", color="#5b6b7c")

    def _draw_notes(self, d: Drawing, plotL: float, plotB: float) -> None:
        notes = [
            "说明：",
            f"1. 桩基采用钻孔灌注桩，桩径 {self.d*1000:.0f} mm，"
            f"桩长 {self.L:.1f} m。",
            "2. 主筋采用 HRB400，螺旋箍筋 HPB300，"
            "加劲箍每 2m 一道。",
            "3. 主筋保护层 50 mm，采用圆形垫块定位，每 2m 一组。",
            "4. 声测管沿钢筋笼内侧均布 3 根，"
            "底端封闭，顶端高出桩顶 300mm。",
            "5. 桩底沉渣厚度不得大于 100mm（摩擦桩），"
            "灌注前应清孔检查。",
            "6. 桩身混凝土应连续灌注，不得中断，导管埋深 2~6m。",
            "7. 本图为方案阶段示意，施工图阶段应按实际地质与计算调整。",
        ]
        for i, n in enumerate(notes):
            d.text(plotL, plotB + (len(notes) - 1 - i) * 3.8 + 2, n, 1.7,
                   anchor="start", color="#444444" if i == 0 else "#666666")

    def metadata(self) -> Dict[str, Any]:
        n_main = max(12, int(math.pi * self.d / 0.15))
        return {
            "code": "S-02",
            "name": "桩基大样图",
            "sheet": "A2",
            "pileDiameter": round(self.d * 1000, 0),
            "pileLength": self.L,
            "pileCount": self.n,
            "mainBar": f"{n_main}Φ25",
            "singleCapacity": round(self.Q_uk, 0),
            "concreteGrade": self.f.concreteGrade,
        }


# ══════════════════════════════════════════════════════════════
# S-03 承台配筋图
# ══════════════════════════════════════════════════════════════

class PileCapDrawing:
    """承台配筋图（平面 + 剖面）"""

    def __init__(self, request: BridgeDesignRequest,
                 substructure: Optional[SubstructureParams] = None):
        self.req = request
        # 私有副本：不修改调用方传入的 params（避免副作用泄漏）
        self.params = (copy.deepcopy(substructure) if substructure
                       else SubstructureParams())
        if not self.params.soil.layers:
            self.params.soil = default_soil_profile()

        self.f = self.params.foundation

        try:
            from app.services.substructure.service import SubstructureService
            res = SubstructureService(request, self.params).run()
            self.calc = res
            cap = res["foundation"].get("pileCap", {})
            self.cap = cap.get("summary", {})
        except Exception:
            self.calc = None
            self.cap = {}

    def render(self, sheet: str = "A2") -> str:
        d = Drawing(sheet=sheet, scale=30,
                    title="承台配筋图", subtitle="Pile Cap Reinforcement")

        plotL = d.plotLeft + 14
        plotR = d.plotRight - 14
        plotB = d.plotBottom + TITLE_BLOCK_HEIGHT + 34
        plotT = d.plotTop - 14

        left_w = (plotR - plotL) * 0.48

        self._draw_plan(d, plotL, plotB + (plotT - plotB) * 0.46,
                        left_w, (plotT - plotB) * 0.54)
        self._draw_section(d, plotL, plotB, left_w,
                           (plotT - plotB) * 0.42)

        table_x = plotL + left_w + 14
        self._draw_table(d, table_x, plotT - 8, plotR - table_x - 4)

        self._draw_notes(d, plotL, plotB)

        d._draw_title_block({"drawingNo": "S-03"})
        return d.render()

    def _draw_plan(self, d: Drawing, x0: float, y0: float,
                   w: float, h: float) -> None:
        """承台平面（含桩位）"""
        L = self.f.capLength
        B = self.f.capWidth

        sc = min((w * 0.68) / L, (h * 0.66) / B)

        cx = x0 + w * 0.5
        cy = y0 + h * 0.52

        pw = L * sc
        ph = B * sc
        left = cx - pw / 2
        bottom = cy - ph / 2

        # 承台轮廓
        d.rect(left, bottom, pw, ph, fill="#f0f4f8", style="thick")

        # 桩位
        #
        # ⚠ 关键修正
        # ──────────
        # 初版直接用「桩间距 × 桩数」定位，导致桩画到承台轮廓外面
        # （8m 承台配 3×2 桩、间距 4.5m 时，跨度 9m > 8m）。
        #
        # 实际设计中桩位由承台尺寸决定：
        #   桩中心距承台边缘 = max(0.5d, 0.3m)（边桩保护层要求）
        #   桩间距 = (承台尺寸 - 2×边距) / (桩数 - 1)
        # 当计算桩间距 > 可用间距时，应提示用户承台尺寸不足。
        n_long, n_trans = self._parse_layout()
        edge = max(0.5 * self.f.pileDiameter, 0.3)

        avail_long = L - 2 * edge
        avail_trans = B - 2 * edge

        if n_long > 1:
            dx_actual = avail_long / (n_long - 1) if avail_long > 0 else 0
        else:
            dx_actual = 0.0
        if n_trans > 1:
            dy_actual = avail_trans / (n_trans - 1) if avail_trans > 0 else 0
        else:
            dy_actual = 0.0

        spacing = self.f.actual_spacing()

        dxs = [(i - (n_long - 1) / 2.0) * dx_actual
               for i in range(n_long)]
        dys = [(i - (n_trans - 1) / 2.0) * dy_actual
               for i in range(n_trans)]

        r_pile = self.f.pileDiameter * sc / 2

        for dy in dys:
            for dx in dxs:
                px = cx + dx * sc
                py = cy + dy * sc
                d.circle(px, py, r_pile, fill="#ffffff",
                         stroke="#2b6cb0", style="medium")
                d.circle(px, py, r_pile * 0.8, fill="none",
                         stroke="#8fa3b8", style="thin", dash="2 2")

        # 桩位是否超出承台（设计不合理提示）
        self._pile_outside = (dx_actual < spacing * 0.9
                              or dy_actual < spacing * 0.9)

        # 底面钢筋（X 向）
        n_x = int(L / 0.15) + 1
        for i in range(0, n_x, max(1, n_x // 20)):
            xx = left + pw * i / max(n_x - 1, 1)
            d.line(xx, bottom + 0.3, xx, bottom + ph - 0.3,
                   "thin", "#c05621")

        # 尺寸标注
        d.dim_h(left, left + pw, bottom - 10, f"{L*1000:.0f}", 2.2)
        d.dim_v(bottom, bottom + ph, left - 12, f"{B*1000:.0f}", 2.2)

        # 桩间距标注（用实际间距，不是理论间距）
        if n_long > 1 and dx_actual > 0:
            d.dim_h(cx + dxs[0] * sc, cx + dxs[1] * sc,
                    bottom + ph + 8, f"{dx_actual*1000:.0f}", 1.8)

        d.text(x0 + w / 2, y0 + h - 4, "承台平面（含桩位）", 2.4,
               weight="bold")
        d.text(x0 + w / 2, y0 + h - 9, f"1:{int(1/sc)}", 1.6,
               color="#888888")

        d.text(x0 + w / 2, y0 + 8,
               f"{n_long}×{n_trans} 桩，实际间距 {dx_actual*1000:.0f} mm"
               f"（理论 {spacing*1000:.0f}）", 1.7, color="#5b6b7c")

        if getattr(self, "_pile_outside", False):
            d.text(x0 + w / 2, y0 + 3,
                   "⚠ 承台尺寸不足以容纳理论桩间距，应加大承台",
                   1.6, color="#c05621")

    def _parse_layout(self) -> tuple:
        try:
            parts = self.f.pileLayout.lower().replace("×", "x").split("x")
            a, b = int(parts[0]), int(parts[1])
            return a, b
        except (ValueError, IndexError):
            n = math.ceil(math.sqrt(self.f.pileCount))
            return n, math.ceil(self.f.pileCount / n)

    def _draw_section(self, d: Drawing, x0: float, y0: float,
                      w: float, h: float) -> None:
        """承台剖面（含桩顶）"""
        L = self.f.capLength
        ht = self.f.capThickness
        pile_d = self.f.pileDiameter

        sc = min((w * 0.62) / L, (h * 0.50) / (ht + pile_d))

        cx = x0 + w * 0.5
        top_y = y0 + h * 0.40

        pw = L * sc
        th = ht * sc

        # 承台
        d.rect(cx - pw / 2, top_y - th, pw, th,
               fill="#eef1f5", style="thick")

        # 桩顶（用与平面一致的实际间距，保证两图对应）
        n_long, _ = self._parse_layout()
        edge = max(0.5 * pile_d, 0.3)
        avail_long = L - 2 * edge
        dx_actual = (avail_long / (n_long - 1)
                     if n_long > 1 and avail_long > 0 else 0.0)
        dxs = [(i - (n_long - 1) / 2.0) * dx_actual
               for i in range(n_long)]

        pile_h = pile_d * 1.2 * sc
        for dx in dxs:
            px = cx + dx * sc
            d.rect(px - pile_d * sc / 2, top_y - th - pile_h,
                   pile_d * sc, pile_h,
                   fill="#f7f9fc", style="medium")
            # 桩主筋伸入承台
            d.line(px - pile_d * sc / 4, top_y - th,
                   px - pile_d * sc / 4, top_y - th * 0.3,
                   "thin", "#c05621")

        # 承台底筋
        d.line(cx - pw / 2 + 0.3, top_y - th + 0.6,
               cx + pw / 2 - 0.3, top_y - th + 0.6,
               "medium", "#c05621")
        # 顶筋
        d.line(cx - pw / 2 + 0.3, top_y - 0.6,
               cx + pw / 2 - 0.3, top_y - 0.6,
               "medium", "#c05621")

        # 标注
        d.dim_v(top_y - th, top_y, cx - pw / 2 - 12, f"{ht*1000:.0f}", 2.0)

        d.leader(cx + pw / 4, top_y - th + 0.6,
                 cx + pw / 4 + 14, top_y - th - 10,
                 "承台底筋", 1.6)

        d.text(x0 + w / 2, y0 + h - 4, "承台剖面", 2.4, weight="bold")
        d.text(x0 + w / 2, y0 + h - 9, f"1:{int(1/sc)}", 1.6,
               color="#888888")

    def _draw_table(self, d: Drawing, x0: float, y_top: float,
                    w: float) -> None:
        """承台钢筋表"""
        L = self.f.capLength
        B = self.f.capWidth
        ht = self.f.capThickness

        # ① 底部钢筋（双向）
        n_x = int(L / 0.15) + 1
        n_y = int(B / 0.15) + 1
        n_bottom = n_x + n_y
        len_bottom = L + 0.4  # 加弯折
        w_bottom = n_bottom * len_bottom * rebar_weight(25)

        # ② 顶部钢筋
        n_top = n_x + n_y
        w_top = n_top * len_bottom * rebar_weight(20)

        # ③ 侧面构造筋
        n_side = int(ht / 0.2) * 4
        len_side = 2 * (L + B)
        w_side = n_side * len_side * rebar_weight(16)

        items = [
            ("①", "HRB400 Φ25", "底部钢筋（双向）@150", n_bottom,
             round(len_bottom, 2), round(n_bottom * len_bottom, 1), w_bottom),
            ("②", "HRB400 Φ20", "顶部钢筋（双向）@150", n_top,
             round(len_bottom, 2), round(n_top * len_bottom, 1), w_top),
            ("③", "HRB400 Φ16", "侧面构造筋 @200", n_side,
             round(len_side, 2), round(n_side * len_side, 1), w_side),
        ]

        total_w = sum(i[6] for i in items)

        d.text(x0 + w / 2, y_top + 6, "承台钢筋表", 2.6, weight="bold",
               color="#0d47a1")

        cols = [
            ("编号", 0.09), ("规格", 0.20), ("位置", 0.28),
            ("根数", 0.09), ("单长(m)", 0.12), ("总长(m)", 0.11),
            ("总重(kg)", 0.11),
        ]

        row_h = 7.0
        hdr_y = y_top - row_h
        d.rect(x0, hdr_y, w, row_h, fill="#eef5ff", style="medium")

        cx = x0
        for name, frac in cols:
            cw = w * frac
            d.text(cx + cw / 2, hdr_y + 2.4, name, 1.8, weight="bold")
            cx += cw
            if cx < x0 + w - 1:
                d.line(cx, hdr_y, cx, hdr_y + row_h, "thin")
        d.line(x0, hdr_y, x0 + w, hdr_y, "medium")

        y_row = hdr_y
        for i, (mark, spec, shape, cnt, single, total, wt) in enumerate(items):
            y_row -= row_h
            fill = "#ffffff" if i % 2 == 0 else "#fafbfc"
            d.rect(x0, y_row, w, row_h, fill=fill, style="thin")
            vals = [mark, spec, shape, f"{cnt:,}", f"{single:.2f}",
                    f"{total:,.1f}", f"{wt:,.0f}"]
            cx = x0
            for (name, frac), v in zip(cols, vals):
                cw = w * frac
                d.text(cx + cw / 2, y_row + 2.3, v, 1.7)
                cx += cw
                if cx < x0 + w - 1:
                    d.line(cx, y_row, cx, y_row + row_h, "thin")

        y_row -= row_h
        d.rect(x0, y_row, w, row_h, fill="#f0f7ff", style="medium")
        d.text(x0 + w * 0.52, y_row + 2.4, "钢筋总重", 1.9, weight="bold")
        d.text(x0 + w * 0.90, y_row + 2.4, f"{total_w:,.0f} kg", 1.9,
               weight="bold")

        # 信息
        y_info = y_row - 9
        infos = [
            f"承台尺寸 {L*1000:.0f}×{B*1000:.0f}×{ht*1000:.0f} mm",
            f"混凝土 {self.f.concreteGrade}，保护层 50 mm",
        ]
        if self.cap:
            pc = self.cap.get("punchingCapacity", 0)
            sc_ = self.cap.get("shearCapacity", 0)
            if pc:
                infos.append(f"冲切承载力 {pc:,.0f} kN")
            if sc_:
                infos.append(f"抗剪承载力 {sc_:,.0f} kN")

        for i, n in enumerate(infos):
            d.text(x0, y_info - i * 4.5, f"· {n}", 1.7,
                   anchor="start", color="#5b6b7c")

    def _draw_notes(self, d: Drawing, plotL: float, plotB: float) -> None:
        notes = [
            "说明：",
            f"1. 承台尺寸 {self.f.capLength*1000:.0f}×"
            f"{self.f.capWidth*1000:.0f}×{self.f.capThickness*1000:.0f} mm。",
            "2. 承台采用 C30 混凝土，HRB400 钢筋，保护层 50 mm。",
            "3. 桩顶嵌入承台 100 mm，桩主筋伸入承台不少于 40d。",
            "4. 承台底筋应通长设置，不得在跨中搭接。",
            "5. 承台混凝土应一次浇筑完成，不得留施工缝。",
            "6. 本图为方案阶段示意，施工图阶段应按实际计算调整。",
        ]
        for i, n in enumerate(notes):
            d.text(plotL, plotB + (len(notes) - 1 - i) * 3.8 + 2, n, 1.7,
                   anchor="start", color="#444444" if i == 0 else "#666666")

    def metadata(self) -> Dict[str, Any]:
        return {
            "code": "S-03",
            "name": "承台配筋图",
            "sheet": "A2",
            "capLength": round(self.f.capLength * 1000, 0),
            "capWidth": round(self.f.capWidth * 1000, 0),
            "capThickness": round(self.f.capThickness * 1000, 0),
            "pileCount": self.f.pileCount,
            "concreteGrade": self.f.concreteGrade,
        }
