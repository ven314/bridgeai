"""
预应力张拉与损失计算

依据
────
JTG 3362-2018 §6.2（预应力损失）与 §6.1（张拉控制应力）

六项损失
────────
    σ_l1  锚具变形与钢筋回缩         σ_l1 = E_p · Δl / l
    σ_l2  管道摩擦                   σ_l2 = σ_con(1 - e^(-(μθ + kx)))
    σ_l3  钢筋与台座温差              （先张法，后张法为 0）
    σ_l4  混凝土弹性压缩              σ_l4 = α_EP · Δσ_pc
    σ_l5  钢筋应力松弛                σ_l5 = ψ · σ_con
    σ_l6  混凝土收缩徐变              σ_l6 = (σ_pc · φ + E_p·ε_sh) / (1 + ...)

有效预应力
──────────
    σ_pe = σ_con - Σσ_li

  张拉控制应力上限（JTG 3362 §6.1.3）：
    钢绞线：σ_con ≤ 0.75 f_pk
    钢丝：  σ_con ≤ 0.75 f_pk
    精轧螺纹钢筋：σ_con ≤ 0.90 f_pk

为什么重要
──────────
预应力损失通常占总预加力的 15~25%：
    · 低估损失 → 有效预应力不足 → 抗裂与挠度不满足
    · 高估损失 → 钢束用量过多 → 浪费且锚下应力过大

其中管道摩擦（σ_l2）在长束、弯曲束中可达 10~15%，
收缩徐变（σ_l6）随时间发展，是长期预应力损失的主体。

等效荷载
────────
预应力对结构的作用可用等效荷载表达（便于与梁单元结合）：

    直线束：      q_v = 8·P·e/L² （等效竖向均布荷载）
    抛物线束：    q_v = 8·P·f/L² （f 为矢高）
    端部：        M_end = P·e（偏心弯矩），N = P（轴压）

这样预应力就可以作为外荷载施加到分阶段模型中。
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional


# ══════════════════════════════════════════════════════════════
# 材料参数
# ══════════════════════════════════════════════════════════════

# 预应力钢材（fpk = 抗拉强度标准值 MPa，Ep = 弹性模量 MPa）
STRAND_PROPERTIES = {
    "1860": {"fpk": 1860.0, "Ep": 195000.0, "relaxation": 0.025, "name": "1×7 标准型钢绞线"},
    "1770": {"fpk": 1770.0, "Ep": 195000.0, "relaxation": 0.025, "name": "1×7 标准型钢绞线"},
    "1670": {"fpk": 1670.0, "Ep": 200000.0, "relaxation": 0.030, "name": "钢丝"},
    "1570": {"fpk": 1570.0, "Ep": 200000.0, "relaxation": 0.030, "name": "钢丝"},
    "930":  {"fpk": 930.0,  "Ep": 200000.0, "relaxation": 0.020, "name": "精轧螺纹钢筋"},
}

# 张拉控制应力上限系数（JTG 3362 §6.1.3）
CON_STRESS_RATIO = {
    "strand": 0.75,
    "wire": 0.75,
    "bar": 0.90,
}

# 常用钢绞线公称面积 (mm²)
STRAND_AREA = {
    "15.2": 140.0,   # φs15.2，最常用
    "15.24": 140.0,
    "12.7": 98.7,
    "12.9": 100.0,
    "21.6": 285.0,
}

# 锚具变形与回缩值 (mm)（JTG 3362 表 6.2.3）
ANCHOR_SLIP = {
    "support": 4.0,      # 支承式锚具
    "wedge": 6.0,        # 夹片式锚具（钢绞线常用）
    "cone": 5.0,         # 锥塞式
}

# 管道摩擦系数（JTG 3362 表 6.2.2）
FRICTION_COEFF = {
    "metal_rigid": {"mu": 0.20, "k": 0.0015, "name": "预埋金属波纹管（刚性）"},
    "metal_flex":  {"mu": 0.25, "k": 0.0015, "name": "预埋金属波纹管（柔性）"},
    "plastic":     {"mu": 0.17, "k": 0.0015, "name": "预埋塑料波纹管"},
    "rubber":      {"mu": 0.35, "k": 0.0030, "name": "抽芯成形（橡胶管）"},
}

# 松弛系数 ψ（按 σ_con/f_pk 查表，JTG 3362 表 6.2.5）
def relaxation_factor(ratio: float, is_low_relax: bool = True) -> float:
    """
    钢筋应力松弛系数 ψ

    参数：
        ratio        : σ_con / f_pk
        is_low_relax : 是否低松弛钢绞线
    """
    if is_low_relax:
        table = [(0.50, 0.0), (0.60, 0.012), (0.70, 0.020), (0.80, 0.030), (0.90, 0.045)]
    else:
        table = [(0.50, 0.0), (0.60, 0.035), (0.70, 0.060), (0.80, 0.090), (0.90, 0.125)]

    if ratio <= table[0][0]:
        return 0.0
    if ratio >= table[-1][0]:
        return table[-1][1]
    for i in range(len(table) - 1):
        x0, y0 = table[i]
        x1, y1 = table[i + 1]
        if x0 <= ratio <= x1:
            return y0 + (y1 - y0) * (ratio - x0) / (x1 - x0)
    return 0.0


# ══════════════════════════════════════════════════════════════
# 数据类
# ══════════════════════════════════════════════════════════════

@dataclass
class TendonSpec:
    """单束预应力钢束"""
    name: str
    strandCount: int                # 钢绞线根数（如 15-12 表示 12 根 φs15.2）
    strandSpec: str = "15.2"        # 钢绞线规格
    grade: str = "1860"             # 抗拉强度等级
    anchorType: str = "wedge"       # 锚具类型
    ductType: str = "metal_flex"    # 管道类型
    length: float = 0.0             # 钢束长度 (m)
    curvatureAngle: float = 0.0     # 弯曲角度总和 (rad)
    isLowRelax: bool = True         # 低松弛

    @property
    def area(self) -> float:
        """总截面积 (mm²)"""
        return self.strandCount * STRAND_AREA.get(self.strandSpec, 140.0)

    @property
    def fpk(self) -> float:
        return STRAND_PROPERTIES.get(self.grade, STRAND_PROPERTIES["1860"])["fpk"]

    @property
    def Ep(self) -> float:
        return STRAND_PROPERTIES.get(self.grade, STRAND_PROPERTIES["1860"])["Ep"]


@dataclass
class LossItem:
    """单项预应力损失"""
    key: str
    name: str
    value: float          # MPa
    formula: str
    note: str = ""


@dataclass
class PrestressResult:
    """预应力计算结果"""
    tendonName: str
    conStress: float                 # 张拉控制应力 (MPa)
    conForce: float                  # 张拉控制力 (kN)
    losses: List[LossItem] = field(default_factory=list)
    totalLoss: float = 0.0           # 总损失 (MPa)
    effectiveStress: float = 0.0     # 有效预应力 (MPa)
    effectiveForce: float = 0.0      # 有效预加力 (kN)
    lossRatio: float = 0.0           # 损失率 (%)
    area: float = 0.0
    notes: List[str] = field(default_factory=list)


# ══════════════════════════════════════════════════════════════
# 计算服务
# ══════════════════════════════════════════════════════════════

class PrestressService:
    """
    预应力张拉与损失计算
    """

    def __init__(
        self,
        concreteEc: float = 34500.0,     # 混凝土弹性模量 MPa
        concreteFck: float = 50.0,       # 混凝土抗压强度标准值 MPa
        creepPhi: float = 2.0,           # 徐变系数终值
        shrinkStrain: float = -300e-6,   # 收缩应变终值
    ):
        self.Ec = concreteEc
        self.fck = concreteFck
        self.phi = creepPhi
        self.eps_sh = shrinkStrain

        # 混凝土拉应力（用于判断开裂后弹性压缩）
        self.ft = 0.5 * math.sqrt(concreteFck * 1.2) * 1.2

    # ── 单束计算 ────────────────────────────────────────────

    def analyze_tendon(
        self,
        spec: TendonSpec,
        conRatio: Optional[float] = None,
        concreteStressAtTendon: float = 0.0,   # 张拉时钢束重心处混凝土应力 (MPa, 压为正)
    ) -> PrestressResult:
        """
        计算单束预应力损失与有效预应力

        参数：
            spec                   : 钢束参数
            conRatio               : 张拉控制应力比 σ_con/f_pk，缺省取规范上限
            concreteStressAtTendon : 钢束重心处混凝土预压应力 (MPa)
        """
        kind = "strand" if spec.grade in ("1860", "1770") else "wire"
        if spec.grade == "930":
            kind = "bar"

        max_ratio = CON_STRESS_RATIO.get(kind, 0.75)
        ratio = conRatio if conRatio is not None else max_ratio
        ratio = min(ratio, max_ratio)

        sigma_con = ratio * spec.fpk
        area = spec.area
        con_force = sigma_con * area / 1000.0  # kN

        losses: List[LossItem] = []

        # ── σ_l1 锚具变形与回缩 ──
        slip = ANCHOR_SLIP.get(spec.anchorType, 6.0)
        L_mm = max(spec.length, 1.0) * 1000.0
        sigma_l1 = spec.Ep * slip / L_mm
        losses.append(LossItem(
            key="sl1",
            name="锚具变形与钢筋回缩",
            value=sigma_l1,
            formula="σ_l1 = E_p · Δl / l",
            note=f"Δl={slip}mm（{spec.anchorType}），l={spec.length:.1f}m",
        ))

        # ── σ_l2 管道摩擦 ──
        fr = FRICTION_COEFF.get(spec.ductType, FRICTION_COEFF["metal_flex"])
        mu, k = fr["mu"], fr["k"]
        theta = spec.curvatureAngle
        x_m = spec.length
        exponent = mu * theta + k * x_m
        sigma_l2 = sigma_con * (1.0 - math.exp(-exponent))
        losses.append(LossItem(
            key="sl2",
            name="管道摩擦",
            value=sigma_l2,
            formula="σ_l2 = σ_con (1 - e^-(μθ+kx))",
            note=f"μ={mu}，k={k}，θ={math.degrees(theta):.1f}°，x={x_m:.1f}m",
        ))

        # ── σ_l4 混凝土弹性压缩 ──
        alpha_ep = spec.Ep / self.Ec
        sigma_l4 = alpha_ep * max(concreteStressAtTendon, 0.0)
        losses.append(LossItem(
            key="sl4",
            name="混凝土弹性压缩",
            value=sigma_l4,
            formula="σ_l4 = α_EP · σ_pc",
            note=f"α_EP={alpha_ep:.2f}，σ_pc={concreteStressAtTendon:.1f} MPa",
        ))

        # ── σ_l5 钢筋应力松弛 ──
        psi = relaxation_factor(ratio, spec.isLowRelax)
        sigma_l5 = psi * sigma_con
        losses.append(LossItem(
            key="sl5",
            name="钢筋应力松弛",
            value=sigma_l5,
            formula="σ_l5 = ψ · σ_con",
            note=f"ψ={psi:.4f}（σ_con/f_pk={ratio:.2f}，"
                 f"{'低松弛' if spec.isLowRelax else '普通松弛'}）",
        ))

        # ── σ_l6 混凝土收缩徐变 ──
        #
        # JTG 3362 §6.2.7：
        #   σ_l6 = (σ_pc · φ(t,t₀) + E_p · ε_sh(t,t₀)) / (1 + 15ρ_ps)
        # 简化取 ρ_ps ≈ 0（配筋率修正项影响较小，且此处无配筋率信息）
        sigma_pc = max(concreteStressAtTendon, 0.0)
        sigma_l6 = sigma_pc * self.phi + spec.Ep * abs(self.eps_sh)
        losses.append(LossItem(
            key="sl6",
            name="混凝土收缩徐变",
            value=sigma_l6,
            formula="σ_l6 = σ_pc·φ + E_p·ε_sh",
            note=f"φ={self.phi:.2f}，ε_sh={self.eps_sh*1e6:.1f}με",
        ))

        total_loss = sum(item.value for item in losses)
        sigma_pe = sigma_con - total_loss
        eff_force = sigma_pe * area / 1000.0

        notes = []
        if sigma_pe <= 0:
            notes.append("有效预应力为负，参数不合理，请检查管道弯曲角度与钢束长度。")
        if spec.length > 60:
            notes.append(
                f"钢束长度 {spec.length:.1f}m 较长，管道摩擦损失显著，"
                "建议分段张拉或采用两端张拉。"
            )
        if math.degrees(theta) > 30:
            notes.append(
                f"弯曲角度 {math.degrees(theta):.0f}° 较大，摩擦损失高，"
                "建议优化束形或增大管道直径。"
            )

        return PrestressResult(
            tendonName=spec.name,
            conStress=round(sigma_con, 1),
            conForce=round(con_force, 1),
            losses=[LossItem(**{**l.__dict__, "value": round(l.value, 1)}) for l in losses],
            totalLoss=round(total_loss, 1),
            effectiveStress=round(sigma_pe, 1),
            effectiveForce=round(eff_force, 1),
            lossRatio=round(total_loss / sigma_con * 100, 1) if sigma_con > 0 else 0,
            area=round(area, 1),
            notes=notes,
        )

    # ── 等效荷载 ────────────────────────────────────────────

    def equivalent_load(
        self,
        effectiveForce: float,     # 有效预加力 (kN)
        eccentricity: float,       # 钢束在跨中的偏心距 (m)
        span: float,               # 跨径 (m)
        tendonType: str = "parabolic",
    ) -> dict:
        """
        预应力等效荷载

        参数：
            effectiveForce : 有效预加力 P (kN)
            eccentricity   : 跨中偏心距 e (m)
            span           : 跨径 L (m)
            tendonType     : parabolic（抛物线束）/ straight（直线束）

        返回：
            equivalentLoad  等效竖向均布荷载 (kN/m，向上为正)
            endMoment       端部偏心弯矩 (kN·m)
            axialForce      轴向压力 (kN)

        公式推导：
            抛物线束 f = e，等效均布荷载 q = 8Pf/L²（向上）
            直线束偏心 e，等效为端弯矩 M = P·e，无竖向荷载
        """
        P = effectiveForce
        e = eccentricity
        L = max(span, 1.0)

        if tendonType == "parabolic":
            q = 8.0 * P * e / (L * L)
        else:
            q = 0.0

        return {
            "equivalentLoad": round(q, 2),
            "equivalentLoadDirection": "向上" if q > 0 else "向下",
            "endMoment": round(P * e, 1),
            "axialForce": round(P, 1),
            "eccentricity": round(e, 3),
            "span": round(L, 2),
            "note": (
                f"P={P:.0f} kN，e={e:.3f} m，L={L:.1f} m；"
                f"等效竖向荷载 {q:.2f} kN/m（向上），端弯矩 {P*e:.0f} kN·m"
            ),
        }

    # ── 批量计算 ────────────────────────────────────────────

    def analyze_batch(
        self,
        tendons: List[TendonSpec],
        concreteStressAtTendon: float = 0.0,
    ) -> dict:
        """多束预应力计算与汇总"""
        results = [self.analyze_tendon(t, concreteStressAtTendon=concreteStressAtTendon)
                   for t in tendons]

        total_con = sum(r.conForce for r in results)
        total_eff = sum(r.effectiveForce for r in results)
        total_area = sum(r.area for r in results)

        # 各损失项的平均值
        loss_summary = {}
        for key, name in (
            ("sl1", "锚具变形与回缩"),
            ("sl2", "管道摩擦"),
            ("sl4", "混凝土弹性压缩"),
            ("sl5", "钢筋应力松弛"),
            ("sl6", "混凝土收缩徐变"),
        ):
            vals = []
            for r in results:
                for l in r.losses:
                    if l.key == key:
                        vals.append(l.value)
            if vals:
                loss_summary[key] = {
                    "name": name,
                    "average": round(sum(vals) / len(vals), 1),
                    "max": round(max(vals), 1),
                }

        return {
            "tendons": [
                {
                    "name": r.tendonName,
                    "area": r.area,
                    "conStress": r.conStress,
                    "conForce": r.conForce,
                    "totalLoss": r.totalLoss,
                    "effectiveStress": r.effectiveStress,
                    "effectiveForce": r.effectiveForce,
                    "lossRatio": r.lossRatio,
                    "losses": [
                        {"key": l.key, "name": l.name, "value": l.value,
                         "formula": l.formula, "note": l.note}
                        for l in r.losses
                    ],
                    "notes": r.notes,
                }
                for r in results
            ],
            "summary": {
                "tendonCount": len(results),
                "totalArea": round(total_area, 0),
                "totalConForce": round(total_con, 1),
                "totalEffectiveForce": round(total_eff, 1),
                "averageLossRatio": round(
                    sum(r.lossRatio for r in results) / len(results), 1
                ) if results else 0,
            },
            "lossSummary": loss_summary,
        }
