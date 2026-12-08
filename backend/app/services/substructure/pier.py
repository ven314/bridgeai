"""
桥墩验算

计算内容
────────
    ① 墩身承载力（偏心受压）
    ② 稳定性（纵向弯曲 / 整体稳定）
    ③ 裂缝宽度
    ④ 墩顶位移（用于支座选型）
    ⑤ 基础顶面反力

规范依据
────────
    JTG 3362-2018 §5.3  偏心受压构件承载力
    JTG 3362-2018 §6.4  裂缝宽度
    JTG D60-2015 §4.2   汽车制动力等水平力
    JTG 3363-2019 §5    墩台稳定性

设计思路
────────
桥墩是偏心受压构件，核心是：
    N ≤ Nu（轴压承载力）
    M ≤ Mu（受弯承载力）

但墩高较大时，二阶效应（P-Δ）不可忽略：
    M_设计 = M + N × Δ
其中 Δ 为墩顶位移。

稳定性验算：
    · 纵向弯曲：λ = l0/i，超过限值时折减
    · 抗倾覆：M_稳定 / M_倾覆 ≥ 1.3（仅独立墩身）
"""

import math
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from app.models.substructure import (
    PierParams, PierShape, SubstructureLoad, SoilProfile,
    FoundationParams, FoundationType,
)
from app.data.standards.parameters import CONCRETE_STRENGTH


# ══════════════════════════════════════════════════════════════
# 材料
# ══════════════════════════════════════════════════════════════

# 钢筋强度（MPa）
REBAR_STRENGTH = {
    "HPB300": {"fy": 270, "fyk": 300},
    "HRB400": {"fy": 330, "fyk": 400},
    "HRB500": {"fy": 415, "fyk": 500},
}

# 混凝土轴心抗压/抗拉设计值（MPa）
CONCRETE_DESIGN = {
    "C25": {"fcd": 11.5, "ftd": 1.23, "Ec": 28000},
    "C30": {"fcd": 13.8, "ftd": 1.39, "Ec": 30000},
    "C35": {"fcd": 16.1, "ftd": 1.52, "Ec": 31500},
    "C40": {"fcd": 18.4, "ftd": 1.65, "Ec": 32500},
    "C45": {"fcd": 20.5, "ftd": 1.74, "Ec": 33500},
    "C50": {"fcd": 22.4, "ftd": 1.83, "Ec": 34500},
    "C55": {"fcd": 24.4, "ftd": 1.89, "Ec": 35500},
    "C60": {"fcd": 26.5, "ftd": 1.96, "Ec": 36000},
}


# ══════════════════════════════════════════════════════════════
# 结果
# ══════════════════════════════════════════════════════════════

@dataclass
class CheckItem:
    """单项验算结果"""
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
# 桥墩验算服务
# ══════════════════════════════════════════════════════════════

class PierDesignService:
    """桥墩设计验算"""

    def __init__(self, pier: PierParams, load: SubstructureLoad,
                 seismic_intensity: str = "7"):
        self.p = pier
        self.load = load
        self.intensity = seismic_intensity

        mat = CONCRETE_DESIGN.get(pier.concreteGrade, CONCRETE_DESIGN["C40"])
        self.fcd = mat["fcd"]
        self.ftd = mat["ftd"]
        self.Ec = mat["Ec"] * 1000.0  # MPa → kPa
        self.fy = REBAR_STRENGTH.get(
            pier.rebarGrade, REBAR_STRENGTH["HRB400"])["fy"]

        # 几何
        self.A = pier.section_area()
        self.h = pier.height
        self.b = pier.longitudinalWidth
        self.d = pier.transverseWidth

    # ── 主入口 ────────────────────────────────────────────────

    def run(self) -> Dict[str, Any]:
        checks: List[CheckItem] = []

        # ① 墩身自重
        self_weight = 25.0 * self.A * self.h  # kN

        # ② 墩顶位移与二阶效应
        self.second_order = self._second_order_effect()

        # ③ 偏心受压承载力
        checks.append(self._axial_flexural_capacity())

        # ④ 稳定性（纵向弯曲）
        checks.extend(self._stability_checks())

        # ⑤ 裂缝宽度
        checks.append(self._crack_width())

        # ⑥ 抗倾覆（独立墩）
        checks.append(self._overturning())

        # ⑦ 墩顶位移（支座选型依据）
        checks.append(self._displacement_check())

        passed = all(c.passed for c in checks)
        max_ratio = max((c.ratio for c in checks), default=0.0)

        return {
            "summary": {
                "sectionArea": round(self.A, 3),
                "pierHeight": self.h,
                "selfWeight": round(self_weight, 1),
                "totalVertical": round(self.load.total_vertical() + self_weight, 1),
                "maxRatio": round(max_ratio, 4),
                "passed": passed,
                "checkCount": len(checks),
            },
            "secondOrder": self.second_order,
            "checks": [c.to_dict() for c in checks],
            "geometry": {
                "shape": self.p.shape.value,
                "longitudinalWidth": self.b,
                "transverseWidth": self.d,
                "height": self.h,
                "isHollow": self.p.isHollow,
                "slenderness": round(self.second_order["slenderness"], 2),
            },
            "note": (
                "桥墩按偏心受压构件验算。二阶效应按 P-Δ 简化法计算，"
                "大柔度墩建议用有限元复核。"
            ),
            "limitations": [
                "未计入温度梯度引起的墩身内力。",
                "未进行墩身塑性铰能力验算（抗震细则要求）。",
                "未考虑基础变形引起的附加弯矩。",
            ],
        }

    # ── 二阶效应 ──────────────────────────────────────────────

    def _second_order_effect(self) -> Dict[str, Any]:
        """
        二阶效应（P-Δ）

        墩顶位移由三部分组成：
            Δ1 = 水平力引起的弯曲位移
            Δ2 = 墩身自重 + 墩顶荷载的 P-Δ 放大
            Δ3 = 基础转动引起的刚体位移（本实现未含）

        简化方法（JTG 3362-2018 §5.3.4）：
            M_放大 = M × η
            η = 1 / (1 - N/N_cr)
            N_cr = π²EI / (l0)²
        """
        # 水平力（取控制方向）
        H = max(abs(self.load.horizontalLongitudinal),
                abs(self.load.horizontalTransverse),
                abs(self.load.seismicLongitudinal) * 1.0,
                abs(self.load.seismicTransverse) * 1.0)

        # 墩身惯性矩（取较弱方向）
        I1 = self.p.moment_of_inertia("transverse")
        I2 = self.p.moment_of_inertia("longitudinal")
        I = min(I1, I2)

        # 悬臂墩的等效长度（墩顶自由、墩底固结）
        l0 = 2.0 * self.h

        # 欧拉临界力
        N_cr = math.pi ** 2 * self.Ec * I / (l0 ** 2)

        N = self.load.total_vertical() + 25.0 * self.A * self.h

        # 放大系数
        if N_cr > 0 and N < N_cr:
            eta = 1.0 / (1.0 - N / N_cr)
        else:
            eta = 10.0  # 接近失稳，给一个大放大系数

        # 一阶位移（悬臂端受集中力）
        EI = self.Ec * I  # kPa·m⁴ = kN·m²
        delta1 = H * self.h ** 3 / (3.0 * EI) if EI > 0 else 0.0

        # 截面回转半径与长细比
        i_radius = math.sqrt(I / self.A) if self.A > 0 else 1.0
        slenderness = l0 / i_radius if i_radius > 0 else 0.0

        return {
            "horizontalForce": round(H, 1),
            "criticalLoad": round(N_cr, 0),
            "axialLoad": round(N, 0),
            "loadRatio": round(N / N_cr, 4) if N_cr > 0 else 0.0,
            "amplificationFactor": round(eta, 4),
            "firstOrderDisplacement": round(delta1 * 1000, 2),  # mm
            "effectiveLength": round(l0, 2),
            "slenderness": round(slenderness, 2),
            "momentOfInertia": round(I, 4),
            "note": (
                f"墩顶一阶位移 {delta1*1000:.2f} mm，"
                f"P-Δ 放大系数 η={eta:.3f}，"
                f"长细比 λ={slenderness:.1f}"
            ),
        }

    # ── 偏心受压承载力 ────────────────────────────────────────

    def _axial_flexural_capacity(self) -> CheckItem:
        """
        偏心受压承载力（JTG 3362-2018 §5.3.3 矩形截面）

        简化按大小偏心分界验算：
            N ≤ fcd·b·x + fy'·As'  （受压区）
            M ≤ fcd·b·x·(h0 - x/2) + ...（受弯）

        保守做法：分别验算轴压与受弯，取最不利。
        """
        N = self.load.total_vertical() + 25.0 * self.A * self.h
        M = max(abs(self.load.momentLongitudinal),
                abs(self.load.momentTransverse))

        # 二阶效应放大
        eta = self.second_order["amplificationFactor"]
        M_design = M * eta + N * self.second_order["firstOrderDisplacement"] / 1000.0

        # 轴压承载力（不考虑钢筋贡献，保守）
        N_u = self.fcd * 1000.0 * self.A  # fcd 是 MPa，A 是 m²

        # 受弯承载力（简化：矩形截面，按配筋率估算）
        h = self.d
        h0 = h - 0.08  # 保护层 + 半钢筋直径
        As = self.p.rebarRatio * self.A
        fcd_kn = self.fcd * 1000.0  # kPa
        fy_kpa = self.fy * 1000.0

        # 受压区高度
        x = fy_kpa * As / (fcd_kn * self.b) if fcd_kn * self.b > 0 else 0
        x = min(x, 0.55 * h0)  # 限制受压区高度
        M_u = fcd_kn * self.b * x * (h0 - x / 2.0)  # kN·m

        # 取控制项（用相对利用率）
        ratio_N = N / N_u if N_u > 0 else 99
        ratio_M = M_design / M_u if M_u > 0 else 99
        ratio = max(ratio_N, ratio_M)

        controlling = "轴压" if ratio_N >= ratio_M else "受弯"

        return CheckItem(
            name="墩身偏心受压承载力",
            demand=round(max(N / N_u, M_design / M_u) * 100, 1)
                    if max(N_u, M_u) > 0 else 0,
            capacity=100.0,
            unit="%",
            ratio=ratio,
            passed=ratio <= 1.0,
            formula=(
                f"N_u = fcd·A = {self.fcd}MPa × {self.A:.3f}m² = {N_u:,.0f} kN；"
                f"M_u = fcd·b·x·(h0-x/2) = {M_u:,.0f} kN·m"
            ),
            note=(
                f"控制项：{controlling}。"
                f"N={N:,.0f}kN（{ratio_N*100:.1f}%），"
                f"M={M_design:,.0f}kN·m（{ratio_M*100:.1f}%），"
                f"二阶放大 η={eta:.2f}"
            ),
        )

    # ── 稳定性 ────────────────────────────────────────────────

    def _stability_checks(self) -> List[CheckItem]:
        """稳定性验算"""
        out: List[CheckItem] = []

        lam = self.second_order["slenderness"]
        N_cr = self.second_order["criticalLoad"]
        N = self.second_order["axialLoad"]

        # ① 纵向弯曲稳定
        # 稳定系数 φ 按 λ 折减（简化：λ≤20 取 1.0，之后线性下降）
        if lam <= 20:
            phi = 1.0
        elif lam <= 60:
            phi = 1.0 - (lam - 20) / 40.0 * 0.35
        else:
            phi = max(0.35, 0.65 - (lam - 60) / 40.0 * 0.30)

        N_u_stable = phi * self.fcd * 1000.0 * self.A
        ratio = N / N_u_stable if N_u_stable > 0 else 99

        out.append(CheckItem(
            name="墩身纵向弯曲稳定",
            demand=round(N, 0),
            capacity=round(N_u_stable, 0),
            unit="kN",
            ratio=ratio,
            passed=ratio <= 1.0,
            formula=(
                f"N_u = φ·fcd·A，φ={phi:.3f}（λ={lam:.1f}）"
                f"→ {N_u_stable:,.0f} kN"
            ),
            note=f"长细比 λ={lam:.1f}，稳定系数 φ={phi:.3f}",
        ))

        # ② 欧拉临界力校核
        ratio2 = N / N_cr if N_cr > 0 else 99
        out.append(CheckItem(
            name="欧拉临界力校核",
            demand=round(N, 0),
            capacity=round(N_cr, 0),
            unit="kN",
            ratio=ratio2,
            passed=ratio2 <= 0.8,   # 留 20% 余量
            formula=f"N_cr = π²EI/l0² = {N_cr:,.0f} kN",
            note=f"轴力/临界力 = {ratio2*100:.1f}%，应 < 80%",
        ))

        return out

    # ── 裂缝宽度 ──────────────────────────────────────────────

    def _crack_width(self) -> CheckItem:
        """
        裂缝宽度（JTG 3362-2018 §6.4）

        W_fk = C1·C2·C3·σ_ss/Es·(30+d)/(0.28+10ρ)

        本实现按简化公式，裂缝限值 0.2mm（II 类环境）
        """
        # 名义拉应力
        N = self.load.total_vertical() + 25.0 * self.A * self.h
        M = max(abs(self.load.momentLongitudinal),
                abs(self.load.momentTransverse))
        eta = self.second_order["amplificationFactor"]
        W = self.p.section_modulus("transverse")
        sigma_c = (N / self.A + M * eta / W) / 1000.0  # MPa

        # 混凝土抗拉强度
        ft = self.ftd

        if sigma_c <= ft:
            # 不开裂
            return CheckItem(
                name="墩身裂缝宽度",
                demand=round(sigma_c, 2),
                capacity=round(ft, 2),
                unit="MPa",
                ratio=round(sigma_c / ft, 4) if ft > 0 else 0,
                passed=True,
                formula="σ_c ≤ ftd，全截面受压/未开裂",
                note=f"名义压应力 {sigma_c:.2f} MPa ≤ ftd {ft:.2f} MPa",
            )

        # 开裂后按简化公式
        rho = self.p.rebarRatio
        d_bar = 25.0  # 假定主筋直径
        Es = 200000.0  # MPa
        C1, C2, C3 = 1.0, 1.4, 1.15

        sigma_ss = (sigma_c - ft) * Es / self.Ec * 0.5
        w_fk = (C1 * C2 * C3 * sigma_ss / Es *
                (30 + d_bar) / (0.28 + 10 * rho))

        limit = 0.20  # mm
        ratio = w_fk / limit

        return CheckItem(
            name="墩身裂缝宽度",
            demand=round(w_fk, 4),
            capacity=limit,
            unit="mm",
            ratio=ratio,
            passed=ratio <= 1.0,
            formula=(
                f"W_fk = C1·C2·C3·σ_ss/Es·(30+d)/(0.28+10ρ)，"
                f"ρ={rho*100:.2f}%"
            ),
            note=f"裂缝宽度 {w_fk:.4f} mm，限值 {limit} mm（II 类环境）",
        )

    # ── 抗倾覆 ────────────────────────────────────────────────

    def _overturning(self) -> CheckItem:
        """
        抗倾覆稳定

        倾覆轴：墩底边缘
        M_稳定 = N × b/2（自重与竖向力）
        M_倾覆 = H × h + M（水平力与墩顶弯矩）
        """
        N = self.load.total_vertical() + 25.0 * self.A * 0.5 * self.h
        # 上部结构荷载作用点在墩顶，墩身自重作用点在 h/2
        N_upper = self.load.total_vertical()
        N_self = 25.0 * self.A * self.h

        M_stable = (N_upper * self.b / 2.0 +
                    N_self * self.b / 2.0)

        H = max(abs(self.load.horizontalLongitudinal),
                abs(self.load.horizontalTransverse))
        M_over = (H * self.h + abs(self.load.momentLongitudinal) +
                  abs(self.load.momentTransverse))

        sf = M_stable / M_over if M_over > 0 else 99.0
        limit = 1.3  # 抗倾覆安全系数

        return CheckItem(
            name="墩身抗倾覆",
            demand=round(M_over, 0),
            capacity=round(M_stable, 0),
            unit="kN·m",
            ratio=round(limit / sf, 4) if sf > 0 else 0,
            passed=sf >= limit,
            formula=(
                f"K = M_stable/M_over = {M_stable:,.0f}/{M_over:,.0f} "
                f"= {sf:.2f}"
            ),
            note=f"抗倾覆安全系数 K={sf:.2f}，要求 ≥ {limit}",
        )

    # ── 墩顶位移 ──────────────────────────────────────────────

    def _displacement_check(self) -> CheckItem:
        """
        墩顶位移（用于支座选型与行车舒适度）

        限值参考：
            · 一般桥梁：h/400
            · 斜拉桥/悬索桥：更严
        """
        d1 = self.second_order["firstOrderDisplacement"]
        eta = self.second_order["amplificationFactor"]
        # 简化：总位移取一阶位移（二阶已体现在弯矩放大）
        total = d1

        limit = self.h * 1000.0 / 400.0  # mm
        ratio = total / limit if limit > 0 else 0

        return CheckItem(
            name="墩顶位移",
            demand=round(total, 2),
            capacity=round(limit, 2),
            unit="mm",
            ratio=ratio,
            passed=ratio <= 1.0,
            formula=f"Δ = H·h³/(3EI) = {total:.2f} mm，限值 h/400 = {limit:.1f} mm",
            note=(
                f"位移 {total:.2f} mm。"
                "支座选型时应考虑此位移，避免支座剪切超限。"
            ),
        )

    # ── 基础顶面反力 ──────────────────────────────────────────

    def base_reaction(self) -> Dict[str, float]:
        """传给基础的荷载"""
        N = self.load.total_vertical() + 25.0 * self.A * self.h
        H_l = self.load.horizontalLongitudinal + self.load.seismicLongitudinal
        H_t = self.load.horizontalTransverse + self.load.seismicTransverse
        M_l = (self.load.momentLongitudinal +
               self.load.horizontalLongitudinal * self.h)
        M_t = (self.load.momentTransverse +
               self.load.horizontalTransverse * self.h)

        return {
            "N": round(N, 1),
            "H_longitudinal": round(H_l, 1),
            "H_transverse": round(H_t, 1),
            "M_longitudinal": round(M_l, 1),
            "M_transverse": round(M_t, 1),
        }
