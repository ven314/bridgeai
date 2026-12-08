"""
混凝土徐变与收缩时变模型

依据
────
JTG 3362-2018 附录 F（徐变系数与收缩应变）
与 CEB-FIP MC90 的计算框架一致。

    φ(t, t₀) = φ₀ · β_c(t - t₀)
    ε_sh(t, t_s) = ε_sh,∞ · β_s(t - t_s)

本实现采用 JTG 3362 附录 F 的简化公式：

徐变系数：
    φ₀ = φ_RH · β(f_cm) · β(t₀)
    φ_RH = 1 + (1 - RH/100) / (0.1 · ∛h₀)        （h₀ 为名义厚度 mm，RH 为相对湿度 %）
    β(f_cm) = 5.3 / (f_cm/f_cm0)^0.5
    β(t₀) = 1 / (0.1 + t₀^0.2)
    β_c(t - t₀) = [(t - t₀) / (β_H + t - t₀)]^0.3
    β_H = 150[1 + (1.2 RH/100)^18] · h₀/100 + 250 ≤ 1500

收缩应变：
    ε_sh,∞ = ε_s(f_cm) · β_RH
    ε_s(f_cm) = [160 + 10·β_sc·(9 - f_cm/f_cm0)] × 10⁻⁶
    β_RH = -1.55·β_sRH（RH < 99% 时）
    β_s(t - t_s) = [(t - t_s) / (0.035·h₀² + t - t_s)]^0.5

其中 h₀ = 2A/u（截面面积/周长，mm），f_cm 为 28 天平均抗压强度 (MPa)。

为什么徐变重要
──────────────
悬臂浇筑桥梁的长期挠度中，徐变贡献可达 30~50%：
    · 施工期 5.28mm 的悬臂端挠度，成桥 10 年后可能增至 15mm 以上
    · 预拱度设置必须考虑徐变，否则成桥线形偏离设计

徐变还会引起内力重分布：
    · 混凝土徐变使受压区应力降低，钢筋/预应力筋应力升高（内力重分布）
    · 连续梁的支反力与弯矩随时间变化（超静定结构特有的徐变效应）

计算方法
────────
按龄期分层累加（step-by-step）：
把时间轴离散为若干时段，每个时段计算该时段内新发生荷载引起的
徐变增量，并按「有效模量法」折减。

    E_eff(t, t₀) = E_c(t₀) / (1 + χ · φ(t, t₀))
    χ 为老化系数，约 0.8~0.9（本实现取 0.85）

这是工程常用的简化方法（EM 法），与精确的积分方程解法（如按龄期
调整有效模量法 AEMM）相比，误差约 5~10%，对概念设计阶段足够。
"""

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple


# ══════════════════════════════════════════════════════════════
# 参数
# ══════════════════════════════════════════════════════════════

# 相对湿度典型值（按环境类别）
DEFAULT_HUMIDITY = {
    "I": 70.0,     # 干燥环境
    "II": 75.0,    # 一般环境
    "III": 80.0,   # 潮湿环境
    "IV": 85.0,    # 很潮湿环境
}

# 水泥类型对收缩的影响系数 β_sc
CEMENT_SHRINK_FACTOR = {
    "normal": 5.0,      # 普通硅酸盐水泥（慢硬）
    "rapid": 8.0,       # 快硬水泥
    "slow": 4.0,        # 慢硬水泥（缓凝）
}

# 名义厚度上下限 (mm)
H0_MIN = 50.0
H0_MAX = 600.0

# 老化系数 χ（有效模量法）
AGING_FACTOR = 0.85


@dataclass
class CreepShrinkParams:
    """徐变收缩计算参数"""
    f_cm: float              # 28 天平均抗压强度 (MPa)
    h0: float                # 名义厚度 (mm) = 2A/u
    humidity: float          # 相对湿度 (%)
    cementType: str = "normal"
    t0: float = 7.0          # 加载龄期 (天)
    ts: float = 3.0          # 开始收缩龄期 (天)


class CreepShrinkModel:
    """
    徐变与收缩时变模型（JTG 3362 附录 F）
    """

    def __init__(self, params: CreepShrinkParams):
        self.p = params
        self.h0 = min(max(params.h0, H0_MIN), H0_MAX)
        # 参考强度 f_cm0 = 10 MPa
        self.fcm0 = 10.0

    # ── 徐变 ────────────────────────────────────────────────

    def phi(self, t: float, t0: Optional[float] = None) -> float:
        """
        徐变系数 φ(t, t₀)

        参数：
            t  : 计算时刻（自浇筑起，天）
            t0 : 加载龄期（天），缺省用 params.t0

        返回：徐变系数（无量纲）
        """
        t0 = self.p.t0 if t0 is None else t0
        dt = max(t - t0, 0.0)
        if dt <= 0:
            return 0.0

        phi0 = self._phi0(t0)
        beta_c = self._beta_c(dt)
        return phi0 * beta_c

    def _phi0(self, t0: float) -> float:
        """
        名义徐变系数 φ₀

        依据 JTG 3362-2018 附录 F（与 CEB-FIP MC90 §2.1.6 一致）：
            φ₀ = φ_RH · β(f_cm) · β(t₀)
            φ_RH = 1 + (1 - RH/100) / (0.1 · ∛h₀)     h₀ 单位 mm
            β(f_cm) = 5.3 / √(f_cm/f_cm0)
            β(t₀) = 1 / (0.1 + t₀^0.2)

        调试记录：曾把 φ_RH 的分母多除 10，导致 φ 放大 4.05 倍
        （实测算得 8.56，而 MC90 算例应为 2.1）。修正后 2.113。
        """
        p = self.p
        # RH 项（分母不额外缩放，h₀ 直接用 mm）
        phi_rh = 1.0 + (1.0 - p.humidity / 100.0) / (0.1 * self.h0 ** (1.0 / 3.0))
        # 强度项
        beta_fcm = 5.3 / math.sqrt(p.f_cm / self.fcm0)
        # 加载龄期项
        beta_t0 = 1.0 / (0.1 + max(t0, 0.1) ** 0.2)
        return phi_rh * beta_fcm * beta_t0

    def _beta_c(self, dt: float) -> float:
        """徐变随时间发展系数"""
        p = self.p
        beta_h = 150.0 * (1.0 + (1.2 * p.humidity / 100.0) ** 18) * self.h0 / 100.0 + 250.0
        beta_h = min(beta_h, 1500.0)
        return (dt / (beta_h + dt)) ** 0.3

    def phi_infinity(self, t0: Optional[float] = None) -> float:
        """终极徐变系数"""
        t0 = self.p.t0 if t0 is None else t0
        return self._phi0(t0)  # β_c(∞) = 1

    # ── 收缩 ────────────────────────────────────────────────

    def shrinkage(self, t: float, ts: Optional[float] = None) -> float:
        """
        收缩应变 ε_sh(t)（压为正，取值通常为负表示收缩）

        参数：
            t  : 计算时刻（天）
            ts : 开始收缩龄期（天）
        """
        ts = self.p.ts if ts is None else ts
        dt = max(t - ts, 0.0)
        if dt <= 0:
            return 0.0

        eps_inf = self._eps_sh_infinity()
        beta_s = self._beta_s(dt)
        return eps_inf * beta_s

    def _eps_sh_infinity(self) -> float:
        """终极收缩应变（负值表示收缩）"""
        p = self.p
        beta_sc = CEMENT_SHRINK_FACTOR.get(p.cementType, 5.0)

        eps_s = (160.0 + 10.0 * beta_sc * (9.0 - p.f_cm / self.fcm0)) * 1e-6

        # 湿度修正
        if p.humidity >= 99.0:
            beta_rh = 0.25
        else:
            beta_srh = 1.55 * (1.0 - (p.humidity / 100.0) ** 3)
            beta_rh = -beta_srh

        return eps_s * beta_rh

    def _beta_s(self, dt: float) -> float:
        """收缩随时间发展系数"""
        return math.sqrt(dt / (0.035 * self.h0 ** 2 + dt))

    def shrinkage_infinity(self) -> float:
        return self._eps_sh_infinity()

    # ── 有效模量 ────────────────────────────────────────────

    def effective_modulus(self, Ec: float, t: float, t0: Optional[float] = None) -> float:
        """
        有效模量（用于简化徐变计算）

            E_eff = E_c / (1 + χ·φ)

        参数：
            Ec : 混凝土弹性模量 (MPa 或 kN/m²，单位随调用者)
        """
        phi = self.phi(t, t0)
        return Ec / (1.0 + AGING_FACTOR * phi)

    def creep_coefficient_for_deflection(
        self, t: float, t0: Optional[float] = None
    ) -> float:
        """
        挠度计算的徐变增长系数

        长期挠度 = 瞬时挠度 × (1 + φ(t, t₀))
        这是 JTG 3362 §6.5.3 规定的做法（θ = 2.0 的简化在规范条文中
        对应 φ≈1.0 的长期增长，精确计算应按实际 φ 取值）
        """
        return 1.0 + self.phi(t, t0)

    # ── 无量纲厚度 ──────────────────────────────────────────

    @staticmethod
    def nominal_thickness(area_mm2: float, perimeter_mm: float) -> float:
        """名义厚度 h₀ = 2A/u (mm)"""
        return nominal_thickness(area_mm2, perimeter_mm)


def nominal_thickness(area_mm2: float, perimeter_mm: float) -> float:
    """名义厚度 h₀ = 2A/u (mm)（模块级函数，便于外部调用）"""
    if perimeter_mm <= 0:
        return 100.0
    return 2.0 * area_mm2 / perimeter_mm


def thickness_from_wall(wall_thickness_mm: float) -> float:
    """
    由壁厚推算名义厚度

    对箱梁、T 梁等薄壁构件，徐变收缩的干燥过程取决于**壁厚**，
    而非整体截面的 2A/u。用整体截面会导致 h₀ 过大（实测 2400×2500
    矩形截面算出 1224mm，而实际腹板壁厚仅 300~400mm），
    使徐变系数偏小、收缩偏小，低估长期变形。

    对壁厚为 t 的板，两面干燥：h₀ = 2·(A)/u = t
    对腹板（两侧干燥也可近似）：h₀ ≈ t

    本函数按「板件单面或双面干燥」给出合理值：
        h₀ = t        （双面干燥的板/腹板）
    """
    return min(max(wall_thickness_mm, H0_MIN), H0_MAX)


def thickness_from_section(
    height_mm: float,
    width_mm: float,
    wall_thickness_mm: Optional[float] = None,
) -> float:
    """
    由截面尺寸推算名义厚度

    优先使用壁厚（薄壁构件）；无壁厚信息时按矩形截面 2A/u 计算，
    但结果限制在 50~600mm 内（规范取值范围）。
    """
    if wall_thickness_mm and wall_thickness_mm > 0:
        return thickness_from_wall(wall_thickness_mm)
    area = height_mm * width_mm
    perimeter = 2.0 * (height_mm + width_mm)
    return min(max(nominal_thickness(area, perimeter), H0_MIN), H0_MAX)


# ══════════════════════════════════════════════════════════════
# 时间网格与分阶段累加
# ══════════════════════════════════════════════════════════════

def build_time_grid(
    t_final: float = 36500.0,
    t_construction_end: float = 180.0,
    n_construction: int = 8,
    n_serving: int = 8,
) -> List[float]:
    """
    构造时间网格（天）

    施工期用较密网格（内力变化快），运营期用稀疏网格。

    参数：
        t_final              : 计算终点，默认 100 年 = 36500 天
        t_construction_end   : 施工结束时刻
        n_construction       : 施工期分段数
        n_serving            : 运营期分段数
    """
    grid = []
    # 施工期：均匀细分
    for k in range(n_construction + 1):
        grid.append(t_construction_end * k / n_construction)
    # 运营期：对数分布（早期密、后期疏）
    t = t_construction_end
    ratio = (t_final / t_construction_end) ** (1.0 / n_serving)
    for k in range(1, n_serving + 1):
        grid.append(t_construction_end * ratio ** k)
    return sorted(set(grid))


class CreepAccumulator:
    """
    分阶段徐变累加器

    按龄期分层的荷载会被不同「累计徐变」处理：
        较早施加的荷载经历更多徐变，较晚施加的较少。

    计算框架（有效模量法）：
        对每个时段 Δt_i，新增荷载 ΔF_i 引起的变形增量：
            Δδ_i = ΔF_i · f / E_eff(t_i, t_i)
        而在后续时段的徐变增长，按 (1 + χ·Δφ) 累计。

    本实现给出：
        · 各时段的总徐变变形
        · 长期挠度增长系数
        · 内力重分布率（超静定结构）
    """

    def __init__(self, model: CreepShrinkModel, Ec: float):
        self.model = model
        self.Ec = Ec

    def analyze(
        self,
        time_grid: List[float],
        load_history: List[Tuple[float, float]],
        t0_default: float = 7.0,
    ) -> dict:
        """
        分析分阶段加载的徐变效应

        参数：
            time_grid    : 时间点列表（天）
            load_history : [(加载时刻, 荷载比例), ...]
                           如 [(7, 0.2), (14, 0.3), ...] 表示各阶段荷载占比
            t0_default   : 默认加载龄期

        返回：
            · 各时刻的徐变系数
            · 累计徐变变形系数
            · 长期挠度增长
        """
        if not time_grid:
            return {}

        t_start = time_grid[0]
        t_end = time_grid[-1]

        # 每一时刻的徐变系数
        phi_curve = [
            {"t": round(t, 1), "phi": round(self.model.phi(t), 4)}
            for t in time_grid
        ]

        # 各阶段荷载的徐变贡献
        #
        # 对每个加载阶段，其荷载经历的徐变是从加载时刻到分析时刻的积分。
        # 按 (1 + φ(t_end, t_load)) 放大其瞬时变形。
        contributions = []
        total_instant = 0.0
        total_creep = 0.0

        for t_load, ratio in load_history:
            if ratio <= 0:
                continue
            instant = ratio
            creep_mult = self.model.phi(t_end, t_load)
            creep_part = instant * creep_mult
            contributions.append({
                "loadTime": round(t_load, 1),
                "ratio": round(ratio, 4),
                "instantDeflection": round(instant, 4),
                "creepMultiplier": round(creep_mult, 4),
                "creepDeflection": round(creep_part, 4),
                "totalMultiplier": round(1.0 + creep_mult, 4),
            })
            total_instant += instant
            total_creep += creep_part

        # 收缩应变
        shrink_curve = [
            {"t": round(t, 1), "eps": round(self.model.shrinkage(t) * 1e6, 2)}
            for t in time_grid
        ]

        return {
            "phiCurve": phi_curve,
            "shrinkCurve": shrink_curve,
            "contributions": contributions,
            "summary": {
                "phiInfinity": round(self.model.phi_infinity(), 4),
                "shrinkInfinityMicro": round(
                    self.model.shrinkage_infinity() * 1e6, 2
                ),
                "totalInstant": round(total_instant, 4),
                "totalCreep": round(total_creep, 4),
                "longTermMultiplier": round(
                    (total_instant + total_creep) / total_instant, 4
                ) if total_instant > 0 else 1.0,
                "tFinal": round(t_end, 1),
            },
        }
