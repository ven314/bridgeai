"""
基础设计

计算内容
────────
    A. 扩大基础
        ① 地基承载力（持力层）
        ② 基底压力（偏心）
        ③ 下卧层承载力
        ④ 沉降

    B. 桩基础
        ① 单桩竖向承载力（侧阻 + 端阻）
        ② 群桩效应与承载力
        ③ 桩顶反力分配（弹性地基梁法简化）
        ④ 单桩沉降与群桩沉降

    C. 承台
        ① 冲切承载力
        ② 剪切承载力
        ③ 配筋

规范依据
────────
    JTG 3363-2019   公路桥涵地基与基础设计规范
      §5.2  浅基础承载力
      §5.3  桩基础承载力
      §5.4  沉降计算
      §8.4  承台计算

关键公式
────────
    单桩承载力（摩擦桩）：
        Q_uk = Q_sk + Q_pk = u·Σ(q_sik·l_i) + q_pk·A_p

    群桩承载力：
        Q_gk = η·n·Q_uk（η 为群桩效应系数）

    沉降（分层总和法）：
        s = Σ(Δσ_zi·h_i/E_si)
"""

import math
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from app.models.substructure import (
    FoundationParams, FoundationType, SoilProfile, SoilLayer,
)


# ══════════════════════════════════════════════════════════════
# 结果容器
# ══════════════════════════════════════════════════════════════

@dataclass
class FoundationCheck:
    name: str
    demand: float
    capacity: float
    unit: str
    ratio: float
    passed: bool
    formula: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "demand": round(self.demand, 2),
            "capacity": round(self.capacity, 2),
            "unit": self.unit,
            "ratio": round(self.ratio, 4),
            "passed": self.passed,
            "formula": self.formula,
            "note": self.note,
        }


# ══════════════════════════════════════════════════════════════
# 地基承载力系数（JTG 3363-2019 表 5.2.2）
# ══════════════════════════════════════════════════════════════

# 承载力系数（按内摩擦角查表，此处用解析近似）
def bearing_capacity_factors(phi_deg: float) -> Dict[str, float]:
    """
    地基承载力系数 Nc, Nq, Nγ

    按 Terzaghi 公式近似（与规范表值接近）
    """
    phi = math.radians(max(0.0, min(45.0, phi_deg)))
    # Terzaghi 近似
    Nq = math.exp(math.pi * math.tan(phi)) * math.tan(
        math.radians(45 + phi_deg / 2)) ** 2
    Nc = (Nq - 1.0) / math.tan(phi) if phi > 0.01 else 5.7
    Ngamma = 1.8 * (Nq - 1.0) * math.tan(phi) if phi > 0.01 else 0.0
    return {"Nc": Nc, "Nq": Nq, "Ngamma": Ngamma}


# ══════════════════════════════════════════════════════════════
# 基础设计服务
# ══════════════════════════════════════════════════════════════

class FoundationDesignService:
    """基础设计验算"""

    def __init__(self, foundation: FoundationParams, soil: SoilProfile,
                 load: Dict[str, float]):
        self.f = foundation
        self.soil = soil
        self.load = load  # {N, H_longitudinal, H_transverse, M_longitudinal, M_transverse}

        self.N = load.get("N", 0.0)
        self.M_long = load.get("M_longitudinal", 0.0)
        self.M_trans = load.get("M_transverse", 0.0)

    # ── 主入口 ────────────────────────────────────────────────

    def run(self) -> Dict[str, Any]:
        ft = self.f.type

        if ft in (FoundationType.BORED_PILE, FoundationType.DRIVEN_PILE,
                  FoundationType.PILE, FoundationType.PILE_GROUP):
            result = self._run_pile()
        elif ft == FoundationType.SPREAD:
            result = self._run_spread()
        elif ft == FoundationType.CAISSON:
            result = self._run_caisson()
        else:
            result = self._run_spread()

        # 承台（桩基才有）
        if ft in (FoundationType.BORED_PILE, FoundationType.DRIVEN_PILE,
                  FoundationType.PILE, FoundationType.PILE_GROUP) and self.f.hasCap:
            result["pileCap"] = self._pile_cap_check()

        return result

    # ══════════════════════════════════════════════════════════
    # A. 扩大基础
    # ══════════════════════════════════════════════════════════

    def _run_spread(self) -> Dict[str, Any]:
        checks: List[FoundationCheck] = []

        # 基础尺寸
        L = self.f.spreadLength or 6.0
        B = self.f.spreadWidth or 5.0
        H = self.f.spreadThickness
        D = self.f.embedmentDepth

        area = L * B
        W_base = area * H * 25.0  # 基础自重 kN

        # 持力层
        layer = self.soil.layer_at_depth(D) or (
            self.soil.layers[0] if self.soil.layers else None)

        if layer is None:
            return {
                "summary": {"error": "无地质资料", "passed": False},
                "checks": [],
            }

        # ① 地基承载力
        fa0 = layer.bearingCapacity or 200.0
        # 深度修正（浅基础简明公式）
        gamma = layer.unitWeight
        eta_d = 1.0 if layer.frictionAngle >= 20 else 1.2
        fa = fa0 + eta_d * gamma * (D - 0.5) if D > 0.5 else fa0

        # 基础底面压力（考虑偏心）
        N_total = self.N + W_base
        e_L = self.M_long / N_total if N_total > 0 else 0.0
        e_B = self.M_trans / N_total if N_total > 0 else 0.0

        # 偏心距限值
        e_limit_L = L / 6.0
        e_limit_B = B / 6.0
        is_eccentric_ok = (abs(e_L) <= e_limit_L and abs(e_B) <= e_limit_B)

        if is_eccentric_ok:
            # 全截面受压
            p_max = N_total / area * (1 + 6 * abs(e_L) / L
                                      + 6 * abs(e_B) / B)
            p_min = N_total / area * (1 - 6 * abs(e_L) / L
                                      - 6 * abs(e_B) / B)
        else:
            # 部分脱空，按三角形分布
            k = 3.0 * (L / 2.0 - abs(e_L))
            p_max = 2.0 * N_total / (3.0 * B * k) if k > 0 else 999.0
            p_min = 0.0

        ratio1 = p_max / fa if fa > 0 else 99

        checks.append(FoundationCheck(
            name="地基承载力",
            demand=round(p_max, 1),
            capacity=round(fa, 1),
            unit="kPa",
            ratio=ratio1,
            passed=ratio1 <= 1.0,
            formula=(
                f"p_max = {p_max:.1f} kPa ≤ fa = {fa:.1f} kPa"
                f"（[fa0]={fa0:.0f}，深度修正后）"
            ),
            note=(
                f"基底压力 p_max={p_max:.1f} / p_min={p_min:.1f} kPa，"
                f"偏心 e_L={e_L:.3f}m / e_B={e_B:.3f}m"
            ),
        ))

        # ② 偏心距
        checks.append(FoundationCheck(
            name="基底偏心距",
            demand=round(max(abs(e_L) / e_limit_L if e_limit_L else 0,
                             abs(e_B) / e_limit_B if e_limit_B else 0) * 100, 1),
            capacity=100.0,
            unit="%",
            ratio=(max(abs(e_L) / e_limit_L if e_limit_L else 0,
                       abs(e_B) / e_limit_B if e_limit_B else 0)),
            passed=is_eccentric_ok,
            formula=(
                f"e_L={abs(e_L):.3f} ≤ L/6={e_limit_L:.3f}；"
                f"e_B={abs(e_B):.3f} ≤ B/6={e_limit_B:.3f}"
            ),
            note="" if is_eccentric_ok else "基底出现拉应力，应加大基础尺寸",
        ))

        # ③ 下卧层承载力
        z = D + H
        lower = self.soil.layer_at_depth(z)
        if lower and lower is not layer:
            sigma_self = self.soil.effective_weight_above(z)
            # 简化：附加应力按 1:2 扩散
            b_eff = B + H
            l_eff = L + H
            p_add = (N_total - sigma_self * area) / (b_eff * l_eff)
            sigma_z = sigma_self + p_add
            fa_lower = lower.bearingCapacity or 200.0
            ratio3 = sigma_z / fa_lower if fa_lower > 0 else 0

            checks.append(FoundationCheck(
                name="下卧层承载力",
                demand=round(sigma_z, 1),
                capacity=round(fa_lower, 1),
                unit="kPa",
                ratio=ratio3,
                passed=ratio3 <= 1.0,
                formula=(
                    f"σ_z = {sigma_z:.1f} kPa ≤ fa = {fa_lower:.1f} kPa"
                    f"（下卧层 {lower.name}）"
                ),
            ))

        # ④ 沉降
        settlement = self._settlement_spread(L, B, N_total, layer)

        checks.append(FoundationCheck(
            name="地基沉降",
            demand=round(settlement["total"], 1),
            capacity=settlement["limit"],
            unit="mm",
            ratio=settlement["total"] / settlement["limit"]
                  if settlement["limit"] > 0 else 0,
            passed=settlement["total"] <= settlement["limit"],
            formula=settlement["formula"],
            note=settlement["note"],
        ))

        return {
            "summary": {
                "type": "spread",
                "typeName": "扩大基础",
                "area": round(area, 2),
                "length": L,
                "width": B,
                "thickness": H,
                "embedmentDepth": D,
                "selfWeight": round(W_base, 1),
                "basePressureMax": round(p_max, 1),
                "basePressureMin": round(p_min, 1),
                "bearingCapacity": round(fa, 1),
                "settlement": round(settlement["total"], 1),
                "maxRatio": round(max(c.ratio for c in checks), 4),
                "passed": all(c.passed for c in checks),
            },
            "checks": [c.to_dict() for c in checks],
            "bearingLayer": {
                "name": layer.name,
                "type": layer.soilType.value,
                "fa0": fa0,
                "depth": D,
            },
            "dimensions": {
                "length": L,
                "width": B,
                "thickness": H,
            },
        }

    def _settlement_spread(self, L: float, B: float, N: float,
                           layer: SoilLayer) -> Dict[str, Any]:
        """
        沉降计算（分层总和法）

        s = Σ(Δσ_z / E_s) × h

        简化：只算持力层以下至压缩层底（附加应力 < 0.2 自重应力）
        """
        Es = layer.compressionModulus * 1000.0  # kPa
        p_base = N / (L * B) if L * B > 0 else 0
        sigma_self = self.soil.effective_weight_above(self.f.embedmentDepth)

        total = 0.0
        n_layers = 0
        z = 0.0
        max_z = min(30.0, self.soil.total_depth())
        dz = 1.0

        while z < max_z:
            z_mid = z + dz / 2
            # 附加应力按 1:2 扩散
            b_eff = B + z_mid
            l_eff = L + z_mid
            p_add = p_base * (L * B) / (b_eff * l_eff)

            sigma_z_self = self.soil.effective_weight_above(
                self.f.embedmentDepth + z_mid)

            # 压缩层底判据
            if p_add < 0.2 * sigma_z_self and z > 2.0:
                break

            total += p_add / Es * dz * 1000.0  # mm
            z += dz
            n_layers += 1

        limit = 100.0  # mm，一般桥梁墩台容许沉降

        return {
            "total": round(total, 2),
            "limit": limit,
            "layers": n_layers,
            "compressionModulus": Es / 1000.0,
            "formula": (
                f"s = Σ(Δσ_z/E_s)·h = {total:.2f} mm，"
                f"压缩层厚 {z:.1f} m，Es={Es/1000:.1f} MPa"
            ),
            "note": (
                f"计算沉降 {total:.1f} mm，容许 {limit} mm。"
                "未计固结时间效应，软土地基应做长期观测。"
            ),
        }

    # ══════════════════════════════════════════════════════════
    # B. 桩基础
    # ══════════════════════════════════════════════════════════

    def _run_pile(self) -> Dict[str, Any]:
        checks: List[FoundationCheck] = []

        d = self.f.pileDiameter
        L = self.f.pileLength
        n = self.f.pileCount

        u = self.f.pile_perimeter()
        Ap = self.f.pile_area()

        # ① 单桩侧阻力
        Q_sk, side_detail = self._pile_side_resistance(d, L)

        # ② 单桩端阻力
        tip_depth = L
        tip_layer = self.soil.layer_at_depth(tip_depth)
        if tip_layer is None:
            tip_layer = self.soil.layers[-1] if self.soil.layers else None

        q_pk = tip_layer.pileEndResistance if tip_layer else 0.0
        Q_pk = q_pk * Ap

        # ③ 单桩承载力
        Q_uk = Q_sk + Q_pk

        # ④ 群桩效应
        spacing = self.f.actual_spacing()
        eta_group = self._group_efficiency(n, d, spacing)

        Q_group = eta_group * n * Q_uk

        # ⑤ 承载力校核
        ratio_cap = self.N / Q_group if Q_group > 0 else 99

        checks.append(FoundationCheck(
            name="桩基竖向承载力",
            demand=round(self.N, 1),
            capacity=round(Q_group, 1),
            unit="kN",
            ratio=ratio_cap,
            passed=ratio_cap <= 1.0,
            formula=(
                f"Q_uk = u·Σqsik·li + qpk·Ap = "
                f"{Q_sk:,.0f} + {Q_pk:,.0f} = {Q_uk:,.0f} kN（单桩）；"
                f"Q_group = η·n·Q_uk = {eta_group:.2f}×{n}×{Q_uk:,.0f} "
                f"= {Q_group:,.0f} kN"
            ),
            note=(
                f"侧阻 {Q_sk:,.0f} kN（{Q_sk/Q_uk*100 if Q_uk else 0:.0f}%），"
                f"端阻 {Q_pk:,.0f} kN"
                f"（{Q_pk/Q_uk*100 if Q_uk else 0:.0f}%）；"
                f"群桩效率 η={eta_group:.3f}"
            ),
        ))

        # ⑥ 单桩反力（考虑偏心）
        # 按 m 法简化：桩顶反力 = N/n ± M·xi/Σxi²
        layout = self._parse_layout(self.f.pileLayout, n)
        n_long, n_trans = layout

        xi_long = self._pile_offsets(n_long, spacing)
        xi_trans = self._pile_offsets(n_trans, spacing)

        sum_x2_long = n_trans * sum(x ** 2 for x in xi_long)
        sum_x2_trans = n_long * sum(x ** 2 for x in xi_trans)

        H_cap = self.f.capThickness
        M_l = self.M_long + self.load.get("H_longitudinal", 0) * H_cap
        M_t = self.M_trans + self.load.get("H_transverse", 0) * H_cap

        # 最大单桩反力（角桩）
        N_avg = self.N / n
        dN_long = (M_l * max(abs(x) for x in xi_long) / sum_x2_long
                   if sum_x2_long > 0 else 0)
        dN_trans = (M_t * max(abs(x) for x in xi_trans) / sum_x2_trans
                    if sum_x2_trans > 0 else 0)
        N_max = N_avg + abs(dN_long) + abs(dN_trans)
        N_min = N_avg - abs(dN_long) - abs(dN_trans)

        ratio_max = N_max / Q_uk if Q_uk > 0 else 99

        checks.append(FoundationCheck(
            name="单桩最大反力",
            demand=round(N_max, 1),
            capacity=round(Q_uk, 1),
            unit="kN",
            ratio=ratio_max,
            passed=ratio_max <= 1.0,
            formula=(
                f"N_max = N/n + M·x_max/Σx² = {N_avg:,.0f} + "
                f"{abs(dN_long)+abs(dN_trans):,.0f} = {N_max:,.0f} kN "
                f"≤ Q_uk = {Q_uk:,.0f} kN"
            ),
            note=(
                f"桩顶反力 N_max={N_max:,.0f} / N_min={N_min:,.0f} kN。"
                + ("出现拉力桩，应加大承台或调整桩位。"
                   if N_min < 0 else "")
            ),
        ))

        # ⑦ 桩身强度
        N_design = N_max
        # 混凝土桩轴压承载力（简化）
        fcd = 18.4 * 1000.0  # C40 kPa
        As_rebar = 0.006 * Ap
        fy = 330000.0  # kPa
        N_u_pile = 0.9 * (fcd * Ap + fy * As_rebar)

        ratio_strength = N_design / N_u_pile if N_u_pile > 0 else 0

        checks.append(FoundationCheck(
            name="桩身抗压强度",
            demand=round(N_design, 1),
            capacity=round(N_u_pile, 1),
            unit="kN",
            ratio=ratio_strength,
            passed=ratio_strength <= 1.0,
            formula=(
                f"N_u = 0.9(fcd·Ap + fy·As') = "
                f"{N_u_pile:,.0f} kN"
            ),
            note=f"配筋率按 0.6% 估算",
        ))

        # ⑧ 沉降
        settlement = self._settlement_pile(d, L, Q_uk, n, spacing)

        checks.append(FoundationCheck(
            name="桩基沉降",
            demand=round(settlement["total"], 1),
            capacity=settlement["limit"],
            unit="mm",
            ratio=settlement["total"] / settlement["limit"]
                  if settlement["limit"] > 0 else 0,
            passed=settlement["total"] <= settlement["limit"],
            formula=settlement["formula"],
            note=settlement["note"],
        ))

        return {
            "summary": {
                "type": "pile",
                "typeName": "桩基础",
                "pileDiameter": d,
                "pileLength": L,
                "pileCount": n,
                "pileSpacing": round(spacing, 2),
                "singleCapacity": round(Q_uk, 1),
                "singleSideResistance": round(Q_sk, 1),
                "singleTipResistance": round(Q_pk, 1),
                "groupEfficiency": round(eta_group, 3),
                "groupCapacity": round(Q_group, 1),
                "maxPileReaction": round(N_max, 1),
                "minPileReaction": round(N_min, 1),
                "settlement": round(settlement["total"], 1),
                "maxRatio": round(max(c.ratio for c in checks), 4),
                "passed": all(c.passed for c in checks),
            },
            "checks": [c.to_dict() for c in checks],
            "sideDetail": side_detail,
            "layout": {
                "longitudinal": n_long,
                "transverse": n_trans,
                "spacing": round(spacing, 2),
            },
            "tipLayer": {
                "name": tip_layer.name if tip_layer else "—",
                "type": tip_layer.soilType.value if tip_layer else "—",
                "qpk": q_pk,
            },
        }

    def _pile_side_resistance(self, d: float, L: float) -> tuple:
        """
        桩侧摩阻力

        Q_sk = u · Σ(q_sik · l_i)

        注：qsik 随深度增长的效应已在勘察值中体现，
        本实现直接用勘察提供的分层值。
        """
        u = math.pi * d
        total = 0.0
        detail = []
        acc = 0.0

        for layer in self.soil.layers:
            if acc >= L:
                break
            h = min(layer.thickness, L - acc)
            if h <= 0:
                acc += layer.thickness
                continue

            qsik = layer.pileSideResistance
            contrib = u * qsik * h
            total += contrib
            detail.append({
                "layer": layer.name,
                "depth": round(acc, 2),
                "thickness": round(h, 2),
                "qsik": qsik,
                "resistance": round(contrib, 1),
            })
            acc += layer.thickness

        return total, detail

    def _group_efficiency(self, n: int, d: float, spacing: float) -> float:
        """
        群桩效率系数

        按 Converse-Labarre 公式：
            η = 1 - θ/(90°·m·n) · [(m-1)n + (n-1)m]
        """
        if n <= 1:
            return 1.0

        s_d = spacing / d if d > 0 else 3.0
        if s_d < 1.5:
            s_d = 1.5

        theta = math.degrees(math.atan(d / spacing)) if spacing > 0 else 18.4

        # 按方阵近似
        m = math.ceil(math.sqrt(n))
        nn = math.ceil(n / m)

        eta = 1.0 - theta / (90.0 * m * nn) * (
            (m - 1) * nn + (nn - 1) * m)

        return max(0.5, min(1.0, eta))

    @staticmethod
    def _parse_layout(layout: str, total: int) -> tuple:
        """解析桩位布置字符串 '2x3' → (2, 3)"""
        try:
            parts = layout.lower().replace("×", "x").split("x")
            a, b = int(parts[0]), int(parts[1])
            if a * b == total or a * b > 0:
                return a, b
        except (ValueError, IndexError):
            pass
        n = math.ceil(math.sqrt(total))
        return n, math.ceil(total / n)

    @staticmethod
    def _pile_offsets(count: int, spacing: float) -> List[float]:
        """桩位相对中心的偏移"""
        if count <= 1:
            return [0.0]
        return [(i - (count - 1) / 2.0) * spacing for i in range(count)]

    def _settlement_pile(self, d: float, L: float, Q_uk: float,
                         n: int, spacing: float) -> Dict[str, Any]:
        """
        桩基沉降（等效实体基础法）

        把群桩与桩间土视为实体基础，计算其下卧层沉降。
        """
        # 等效基础尺寸
        m = math.ceil(math.sqrt(n))
        B_eq = (m - 1) * spacing + d
        L_eq = B_eq

        # 桩端以下土层
        tip_layer = self.soil.layer_at_depth(L)
        Es = tip_layer.compressionModulus * 1000.0 if tip_layer else 10000.0

        # 桩端附加应力
        p_tip = self.N / (B_eq * L_eq) if B_eq * L_eq > 0 else 0
        # 扣除桩端以上土自重（即桩侧阻力承担的部分）
        sigma_self = self.soil.effective_weight_above(L)
        p_add = max(0.0, p_tip - sigma_self * 0.2)

        total = 0.0
        z = 0.0
        dz = 1.0
        max_z = 25.0

        while z < max_z:
            z_mid = z + dz / 2
            # 应力扩散
            b_eff = B_eq + z_mid
            p_z = p_add * (B_eq * L_eq) / (b_eff ** 2)
            total += p_z / Es * dz * 1000.0
            z += dz
            if p_z < 0.1 * p_add and z > 3.0:
                break

        limit = 100.0  # mm

        return {
            "total": round(total, 2),
            "limit": limit,
            "equivalentWidth": round(B_eq, 2),
            "compressionModulus": Es / 1000.0,
            "formula": (
                f"等效基础 B={B_eq:.1f}m，桩端附加应力 "
                f"{p_add:.1f} kPa，s = Σ(Δσ/Es)·h = {total:.2f} mm"
            ),
            "note": (
                f"计算沉降 {total:.1f} mm，容许 {limit} mm。"
                "按等效实体基础法，未计桩身压缩。"
            ),
        }

    # ══════════════════════════════════════════════════════════
    # C. 沉井
    # ══════════════════════════════════════════════════════════

    def _run_caisson(self) -> Dict[str, Any]:
        checks: List[FoundationCheck] = []

        D_outer = self.f.caissonOuterDiameter or 8.0
        t = self.f.caissonWallThickness
        L = self.f.pileLength  # 借用桩长字段表示沉井入土深度

        A_outer = math.pi * D_outer ** 2 / 4.0
        u = math.pi * D_outer

        # ① 井壁侧摩阻力
        friction = 0.0
        acc = 0.0
        for layer in self.soil.layers:
            if acc >= L:
                break
            h = min(layer.thickness, L - acc)
            fs = layer.pileSideResistance * 0.7  # 沉井侧阻折减
            friction += u * fs * h
            acc += layer.thickness

        # ② 刃脚端阻力
        tip_layer = self.soil.layer_at_depth(L)
        q_pk = tip_layer.pileEndResistance if tip_layer else 0.0
        A_ring = math.pi * (D_outer ** 2 - (D_outer - 2 * t) ** 2) / 4.0
        tip_resistance = q_pk * A_ring

        Q_uk = friction + tip_resistance

        ratio = self.N / Q_uk if Q_uk > 0 else 99

        checks.append(FoundationCheck(
            name="沉井竖向承载力",
            demand=round(self.N, 1),
            capacity=round(Q_uk, 1),
            unit="kN",
            ratio=ratio,
            passed=ratio <= 1.0,
            formula=(
                f"Q = 井壁摩阻 + 刃脚端阻 = {friction:,.0f} + "
                f"{tip_resistance:,.0f} = {Q_uk:,.0f} kN"
            ),
            note=f"沉井外径 {D_outer}m，壁厚 {t}m，入土 {L}m",
        ))

        # ③ 井壁抗压
        fcd = 13.8 * 1000.0  # C30
        A_wall = math.pi * (D_outer ** 2 - (D_outer - 2 * t) ** 2) / 4.0
        N_wall = fcd * A_wall
        ratio2 = self.N / N_wall if N_wall > 0 else 0

        checks.append(FoundationCheck(
            name="井壁抗压",
            demand=round(self.N, 1),
            capacity=round(N_wall, 1),
            unit="kN",
            ratio=ratio2,
            passed=ratio2 <= 1.0,
            formula=f"N_u = fcd·A_wall = {N_wall:,.0f} kN",
        ))

        return {
            "summary": {
                "type": "caisson",
                "typeName": "沉井基础",
                "outerDiameter": D_outer,
                "wallThickness": t,
                "embeddedDepth": L,
                "capacity": round(Q_uk, 1),
                "maxRatio": round(max(c.ratio for c in checks), 4),
                "passed": all(c.passed for c in checks),
            },
            "checks": [c.to_dict() for c in checks],
        }

    # ══════════════════════════════════════════════════════════
    # 承台
    # ══════════════════════════════════════════════════════════

    def _pile_cap_check(self) -> Dict[str, Any]:
        """
        承台验算

        ① 冲切承载力（柱对承台）
        ② 斜截面剪切
        ③ 配筋
        """
        checks = []

        a = self.f.capLength
        b = self.f.capWidth
        h = self.f.capThickness
        h0 = h - 0.15  # 有效高度

        # 承台自重
        W_cap = a * b * h * 25.0
        N_total = self.N + W_cap

        # ① 冲切（简化：柱周边冲切）
        ftd = 1.39 * 1000.0  # C30 抗拉设计值 kPa
        # 冲切周长（柱截面按 1.5m 方柱估算）
        col_w = 1.5
        u_m = 4 * (col_w + h0)
        F_lt = ftd * u_m * h0 * 1.0  # 系数取 1.0

        ratio_lt = N_total / F_lt if F_lt > 0 else 99

        checks.append(FoundationCheck(
            name="承台冲切承载力",
            demand=round(N_total, 1),
            capacity=round(F_lt, 1),
            unit="kN",
            ratio=ratio_lt,
            passed=ratio_lt <= 1.0,
            formula=(
                f"F_lt = ftd·u_m·h0 = {ftd/1000:.2f}MPa × "
                f"{u_m:.2f}m × {h0:.2f}m = {F_lt:,.0f} kN"
            ),
            note=f"冲切周长 u_m={u_m:.2f}m，有效高度 h0={h0:.2f}m",
        ))

        # ② 剪切
        # 简化：按梁式剪切
        ftd_shear = ftd * 0.7
        V_c = ftd_shear * b * h0

        ratio_v = N_total / V_c if V_c > 0 else 99

        checks.append(FoundationCheck(
            name="承台抗剪承载力",
            demand=round(N_total, 1),
            capacity=round(V_c, 1),
            unit="kN",
            ratio=ratio_v,
            passed=ratio_v <= 1.0,
            formula=f"V_c = 0.7·ftd·b·h0 = {V_c:,.0f} kN",
        ))

        # ③ 配筋估算
        # 按悬臂梁：M = N_max × (a - col_w)/2
        M_cap = N_total / 4.0 * (a - col_w) / 2.0  # 简化
        fy = 330000.0  # kPa
        As_req = M_cap / (0.9 * fy * h0) if fy * h0 > 0 else 0
        # 构造配筋 0.15%
        As_min = 0.0015 * b * h0
        As_final = max(As_req, As_min)

        checks.append(FoundationCheck(
            name="承台配筋",
            demand=round(As_req * 1e4, 1),
            capacity=round(As_final * 1e4, 1),
            unit="cm²",
            ratio=As_req / As_final if As_final > 0 else 0,
            passed=As_req <= As_final,
            formula=(
                f"As = M/(0.9·fy·h0) = {As_req*1e4:.1f} cm²，"
                f"构造配筋 {As_min*1e4:.1f} cm²，取大值"
            ),
            note=f"设计弯矩 M={M_cap:,.0f} kN·m",
        ))

        return {
            "summary": {
                "length": a,
                "width": b,
                "thickness": h,
                "effectiveDepth": round(h0, 2),
                "selfWeight": round(W_cap, 1),
                "punchingCapacity": round(F_lt, 1),
                "shearCapacity": round(V_c, 1),
                "rebarArea": round(As_final * 1e4, 1),
                "maxRatio": round(max(c.ratio for c in checks), 4),
                "passed": all(c.passed for c in checks),
            },
            "checks": [c.to_dict() for c in checks],
        }
