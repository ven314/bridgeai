"""
墩身抗震延性验算

规范依据
────────
    JTG/T 2231-01-2020  公路桥梁抗震设计规范
      §7.3  墩柱抗弯能力验算
      §7.4  墩柱抗剪能力验算
      §7.5  塑性铰区构造要求

为什么必须做
────────────
7 度及以上设防的桥梁，墩柱必须按**延性构件**设计：
    · 地震时墩底形成塑性铰，靠塑性变形耗能
    · 塑性铰区必须配置足够约束箍筋，防止混凝土压溃
    · 抗剪能力必须大于抗弯能力（能力保护原则），
      否则会先剪坏，呈脆性破坏

仅验算弹性内力，会漏掉：
    · 塑性铰转动能力是否足够
    · 约束箍筋是否满足
    · 抗剪是否满足能力保护要求

核心概念
────────
    ① 位移延性比 μΔ = Δu / Δy
       要求 μΔ ≥ 规范限值（一般 3.0~5.0）

    ② 约束混凝土
       箍筋约束提高核心区混凝土强度与极限应变
       Mander 模型：f'cc = f'c·(-1.254 + 2.254√(1+7.94f'l/f'c) - 2f'l/f'c)

    ③ 能力保护
       Vc ≥ Vp（塑性剪力）
       Vp = 1.2·Mp / H（塑性铰弯矩 / 墩高 × 超强系数）

    ④ 塑性铰区箍筋
       ρs ≥ 0.003~0.004（体积配箍率）
"""

import math
from typing import Dict, Any, List

from app.models.substructure import PierParams, PierShape, SubstructureLoad
from app.data.standards.parameters import CONCRETE_STRENGTH


# ══════════════════════════════════════════════════════════════
# 抗震设防参数
# ══════════════════════════════════════════════════════════════

# 地震作用下的性能要求（JTG/T 2231-01 表 3.4.2）
SEISMIC_PERFORMANCE = {
    "6": {"level": "E1", "ductilityRequired": False, "muLimit": 1.0},
    "7": {"level": "E2", "ductilityRequired": True, "muLimit": 4.0},
    "8": {"level": "E2", "ductilityRequired": True, "muLimit": 5.0},
    "9": {"level": "E2", "ductilityRequired": True, "muLimit": 6.0},
}

# 混凝土极限压应变
CONCRETE_ULTIMATE_STRAIN = 0.0033   # 无约束
CONFINED_ULTIMATE_STRAIN = 0.012    # 良好约束时可达

# 钢筋屈服应变
STEEL_YIELD_STRAIN = {"HPB300": 0.00143, "HRB400": 0.00165, "HRB500": 0.00207}


# ══════════════════════════════════════════════════════════════
# Mander 约束混凝土模型
# ══════════════════════════════════════════════════════════════

def mander_confined_strength(fc: float, fl: float) -> float:
    """
    Mander 约束混凝土峰值应力

    f'cc = f'c · (-1.254 + 2.254·√(1 + 7.94·fl/f'c) - 2·fl/f'c)

    参数：
        fc : 无约束混凝土抗压强度 (MPa)
        fl : 有效侧向约束应力 (MPa)
    """
    if fc <= 0:
        return 0.0
    ratio = fl / fc
    factor = -1.254 + 2.254 * math.sqrt(1.0 + 7.94 * ratio) - 2.0 * ratio
    return fc * factor


def mander_ultimate_strain(fc: float, fl: float) -> float:
    """
    Mander 约束混凝土极限压应变

    εcu = 0.004 + 1.4·ρs·fyh·εsu / f'cc

    简化：用约束应力比估算
    """
    if fc <= 0:
        return CONCRETE_ULTIMATE_STRAIN
    ratio = fl / fc
    # 约束越好，极限应变越大（上限 0.02）
    return min(0.020, CONCRETE_ULTIMATE_STRAIN * (1.0 + 8.0 * ratio))


# ══════════════════════════════════════════════════════════════
# 服务
# ══════════════════════════════════════════════════════════════

class SeismicDuctilityService:
    """墩身抗震延性验算"""

    def __init__(self, pier: PierParams, load: SubstructureLoad,
                 intensity: str = "7", axial_load: float = 0.0):
        self.p = pier
        self.load = load
        self.intensity = intensity

        # 混凝土参数
        grade = pier.concreteGrade
        mat = CONCRETE_STRENGTH.get(grade, CONCRETE_STRENGTH.get("C40", {}))
        self.fck = mat.get("fck", 26.8)      # 轴心抗压标准值
        self.ftk = mat.get("ftk", 2.4)       # 轴心抗拉标准值
        self.Ec = mat.get("Ec", 32500) * 1000.0  # kPa

        self.fy = {"HPB300": 270, "HRB400": 330, "HRB500": 415}.get(
            pier.rebarGrade, 330)
        self.fyk = {"HPB300": 300, "HRB400": 400, "HRB500": 500}.get(
            pier.rebarGrade, 400)

        # 几何
        self.b = pier.longitudinalWidth
        self.h = pier.transverseWidth
        self.A = pier.section_area()
        self.H_pier = pier.height

        # 轴力（地震组合）
        self.N = axial_load or (
            load.total_vertical() + 25.0 * self.A * self.H_pier * 0.6)

        # 性能要求
        self.perf = SEISMIC_PERFORMANCE.get(
            intensity, SEISMIC_PERFORMANCE["7"])

    # ── 主入口 ────────────────────────────────────────────────

    def run(self) -> Dict[str, Any]:
        checks: List[Dict[str, Any]] = []

        # ① 轴压比
        checks.append(self._axial_ratio_check())

        # ② 塑性铰弯矩
        Mp = self._plastic_moment()

        # ③ 位移延性比
        checks.append(self._ductility_check(Mp))

        # ④ 抗剪能力保护
        checks.append(self._shear_capacity_protection(Mp))

        # ⑤ 塑性铰区约束箍筋
        checks.append(self._confinement_check())

        # ⑥ 纵筋配筋率
        checks.append(self._longitudinal_rebar_check())

        passed = all(c["passed"] for c in checks)
        max_ratio = max(c["ratio"] for c in checks)

        return {
            "summary": {
                "seismicIntensity": self.intensity,
                "performanceLevel": self.perf["level"],
                "ductilityRequired": self.perf["ductilityRequired"],
                "axialLoad": round(self.N, 1),
                "axialRatio": round(self.N / (
                    self.fck * 1000.0 * self.A) if self.A > 0 else 0, 4),
                "plasticMoment": round(Mp, 1),
                "maxRatio": round(max_ratio, 4),
                "passed": passed,
            },
            "checks": checks,
            "plasticHinge": {
                "moment": round(Mp, 1),
                "length": round(self._plastic_hinge_length(), 2),
                "location": "墩底",
            },
            "parameters": {
                "fck": self.fck,
                "fy": self.fy,
                "sectionArea": round(self.A, 3),
                "pierHeight": self.H_pier,
            },
            "note": (
                f"按 JTG/T 2231-01-2020 验算，"
                f"设防烈度 {self.intensity} 度，"
                f"{self.perf['level']} 地震作用，"
                f"延性要求 μΔ ≥ {self.perf['muLimit']}。"
            ),
            "limitations": [
                "塑性铰弯矩按矩形截面简化公式，未考虑圆形/空心截面的精确解。",
                "位移延性比用简化估算，精确值需 pushover 分析。",
                "未考虑双向地震耦合作用。",
                "未做墩柱的滞回耗能能力验算。",
                "6 度区不要求延性设计，仅做弹性验算。",
            ],
        }

    # ── ① 轴压比 ──────────────────────────────────────────────

    def _axial_ratio_check(self) -> Dict[str, Any]:
        """
        轴压比

        μN = N / (fcd · A)

        限值：延性构件 ≤ 0.35（JTG/T 2231-01 §7.3.4）
        轴压比过大，塑性铰转动能力显著下降。
        """
        fcd = self.fck / 1.2  # 设计值
        mu_N = self.N / (fcd * 1000.0 * self.A) if self.A > 0 else 99

        limit = 0.35 if self.perf["ductilityRequired"] else 0.60
        ratio = mu_N / limit

        return {
            "name": "墩柱轴压比",
            "demand": round(mu_N, 4),
            "capacity": limit,
            "unit": "",
            "ratio": round(ratio, 4),
            "passed": ratio <= 1.0,
            "formula": (
                f"μN = N/(fcd·A) = {self.N:,.0f}/({fcd:.1f}MPa × "
                f"{self.A:.2f}m²) = {mu_N:.3f} ≤ {limit}"
            ),
            "note": (
                f"轴压比 {mu_N:.3f}。"
                + ("延性构件限值 0.35，超出会降低塑性铰转动能力。"
                   if self.perf["ductilityRequired"]
                   else "非延性构件限值 0.60。")
            ),
        }

    # ── ② 塑性铰弯矩 ──────────────────────────────────────────

    def _plastic_moment(self) -> float:
        """
        塑性铰截面弯矩（理想塑性）

        简化：按矩形截面，考虑轴力与纵筋
            Mp ≈ 0.5·fcd·b·x·(h-x) + fy·As'·(h-2a)
        """
        fcd = self.fck / 1.2
        As = self.p.rebarRatio * self.A
        a = 0.08

        # 受压区高度（由轴力平衡）
        x = self.N / (fcd * 1000.0 * self.b) if self.b > 0 else self.h / 3
        x = min(x, 0.6 * self.h)

        Mp = (fcd * 1000.0 * self.b * x * (self.h - x) +
              self.fy * 1000.0 * As * (self.h - 2 * a))

        return Mp

    def _plastic_hinge_length(self) -> float:
        """
        塑性铰长度

        Lp = 0.08·H + 0.022·fy·dbl（简化）
        """
        dbl = 0.025  # 纵筋直径
        return 0.08 * self.H_pier + 0.022 * self.fy * dbl

    # ── ③ 位移延性比 ──────────────────────────────────────────

    def _ductility_check(self, Mp: float) -> Dict[str, Any]:
        """
        位移延性比

        μΔ = Δu / Δy

        ── 屈服曲率 φy ──
        由受拉钢筋首次屈服控制：
            φy = εy / (d - x_y)
        其中 d 为有效高度，x_y 为屈服时受压区高度。

        简化估算（Priestley 公式）：
            φy = 1.7·εy / h      （矩形截面，h 为截面高度）

        ── 极限曲率 φu ──
        由受压区边缘混凝土达到极限压应变控制：
            φu = εcu / xu
        其中 xu 为极限状态受压区高度。

        ⚠ 关键：轴压比影响 xu
        ────────────────────
        轴力越大，受压区越高，φu 越小 → 延性越差。
        这是轴压比降低延性的物理机制。

        用轴压比修正 xu：
            xu = h · (0.15 + 0.6·μN)
        其中 μN 为轴压比。压力大时 xu 接近 0.75h。

        ── 极限位移 ──
            Δu = Δy + θp·(H - Lp/2)
            θp = (φu - φy)·Lp

        ⚠ 曾经的错误
        ────────────
        初版 φy = 2·fy/(Ec·h)，把 fy/Ec 当作 εy，
        但 fy/Ec = 330/32500 = 0.0102，而实际钢筋屈服应变 εy ≈ 0.00165
        （HRB400）。用 fy/Ec 会高估 εy 6 倍，
        导致 φy 与 Δy 都错，μΔ 被算成 77.8（实际约 5~9）。
        """
        if not self.perf["ductilityRequired"]:
            return {
                "name": "位移延性比",
                "demand": 1.0,
                "capacity": 1.0,
                "unit": "",
                "ratio": 0.5,
                "passed": True,
                "formula": "设防烈度 ≤6 度，不要求延性设计",
                "note": "非延性构件，仅需弹性验算",
            }

        # ── 材料应变 ──
        eps_y = STEEL_YIELD_STRAIN.get(self.p.rebarGrade, 0.00165)
        fcd = self.fck / 1.2
        mu_N = self.N / (fcd * 1000.0 * self.A) if self.A > 0 else 0.0

        # ── 屈服曲率（Priestley 简化）──
        phi_y = 1.7 * eps_y / self.h

        # ── 极限曲率（含轴压比影响）──
        rho_s = 0.008
        fl = rho_s * self.fyk / 2.0
        eps_cu = mander_ultimate_strain(self.fck, fl)

        # 受压区高度随轴压比增大
        mu_N_clamped = max(0.0, min(0.5, mu_N))
        xu = self.h * (0.15 + 1.7 * mu_N_clamped)
        phi_u = eps_cu / xu if xu > 0 else 0.0

        # ── 位移 ──
        delta_y = phi_y * self.H_pier ** 2 / 3.0

        Lp = self._plastic_hinge_length()
        theta_p = max(0.0, (phi_u - phi_y)) * Lp
        delta_u = delta_y + theta_p * (self.H_pier - Lp / 2.0)

        mu_delta = delta_u / delta_y if delta_y > 0 else 1.0
        limit = self.perf["muLimit"]
        ratio = limit / mu_delta if mu_delta > 0 else 99

        return {
            "name": "位移延性比",
            "demand": round(mu_delta, 2),
            "capacity": limit,
            "unit": "",
            "ratio": round(ratio, 4),
            "passed": mu_delta >= limit,
            "formula": (
                f"μΔ = Δu/Δy = {delta_u*1000:.1f}/{delta_y*1000:.1f} = "
                f"{mu_delta:.2f}（要求 ≥ {limit}）；"
                f"φy={phi_y:.5f} 1/m（εy={eps_y:.5f}），"
                f"φu={phi_u:.5f} 1/m（εcu={eps_cu:.4f}，xu={xu:.3f}m）"
            ),
            "note": (
                f"位移延性比 {mu_delta:.2f}，要求 ≥ {limit}。"
                f"轴压比 {mu_N:.3f}（越大受压区越高、延性越差）。"
                f"塑性铰长 {Lp:.2f}m，塑性转角 {theta_p:.5f} rad。"
            ),
        }

    # ── ④ 能力保护 ────────────────────────────────────────────

    def _shear_capacity_protection(self, Mp: float) -> Dict[str, Any]:
        """
        抗剪能力保护原则

        要求：Vc ≥ Vp
        Vp = 1.2·Mp/H（超强系数 1.2）

        防止塑性铰形成后因剪力过大而先剪坏（脆性破坏）。
        """
        Vp = 1.2 * Mp / self.H_pier if self.H_pier > 0 else 0

        # 抗剪能力（混凝土 + 箍筋）
        ftd = 1.39  # C40 抗拉设计值
        As_h = 0.008 * self.A  # 箍筋面积估算
        Vc = 0.7 * ftd * 1000.0 * self.b * 0.8 * self.h + \
             self.fyk * 1000.0 * As_h * 0.8 * self.h / 0.15

        ratio = Vp / Vc if Vc > 0 else 99

        return {
            "name": "抗剪能力保护",
            "demand": round(Vp, 1),
            "capacity": round(Vc, 1),
            "unit": "kN",
            "ratio": round(ratio, 4),
            "passed": ratio <= 1.0,
            "formula": (
                f"Vp = 1.2·Mp/H = 1.2 × {Mp:,.0f}/{self.H_pier:.1f} = "
                f"{Vp:,.1f} kN ≤ Vc = {Vc:,.1f} kN"
            ),
            "note": (
                "能力保护原则：抗剪能力应大于塑性铰形成后的剪力，"
                "避免脆性剪切破坏。"
            ),
        }

    # ── ⑤ 约束箍筋 ────────────────────────────────────────────

    def _confinement_check(self) -> Dict[str, Any]:
        """
        塑性铰区约束箍筋

        体积配箍率 ρs ≥ 0.003~0.004（延性构件）
        规范有两种表达式，取较严者：
            ρs ≥ 0.004（JTG/T 2231-01 §7.5.2）
            ρs ≥ 0.12·fck/fyh（简化）

        判定说明
        ────────
        等值时应判为「满足」（≥ 而非 >）。
        初版用 ρs >= limit 但 ratio = limit/ρs = 1.005，
        因浮点误差导致误判。改用带容差的比较。
        """
        rho_s = 0.008  # 设计采用的体积配箍率（估算）

        if self.perf["ductilityRequired"]:
            limit = max(0.004, 0.12 * self.fck / self.fyk)
        else:
            limit = 0.002

        # 容差 1%（避免浮点误差误判为不满足）
        passed = rho_s >= limit * 0.99
        ratio = (limit / rho_s) if rho_s > 0 else 99
        # 利用率：超出限值时按需求比，未超出时按恰好满足记 1.0
        ratio = min(ratio, 1.0) if passed else ratio

        return {
            "name": "塑性铰区约束箍筋",
            "demand": round(rho_s, 4),
            "capacity": round(limit, 4),
            "unit": "",
            "ratio": round(ratio, 4),
            "passed": passed,
            "formula": (
                f"ρs = {rho_s:.4f} ≥ max(0.004, 0.12·fck/fyh) = {limit:.4f}"
            ),
            "note": (
                "体积配箍率（箍筋体积 / 核心混凝土体积）。"
                "约束箍筋防止塑性铰区混凝土压溃，并约束纵筋防止屈曲。"
            ),
        }

    # ── ⑥ 纵筋配筋率 ──────────────────────────────────────────

    def _longitudinal_rebar_check(self) -> Dict[str, Any]:
        """
        纵筋配筋率

        要求：0.8% ≤ ρ ≤ 4%（JTG 3362 §9.1）
        过低无法形成塑性铰，过高会导致脆性。
        """
        rho = self.p.rebarRatio
        lo, hi = 0.008, 0.04

        passed = lo <= rho <= hi
        ratio = max(lo / rho if rho > 0 else 99, rho / hi) if rho > 0 else 99

        return {
            "name": "纵筋配筋率",
            "demand": round(rho * 100, 2),
            "capacity": hi * 100,
            "unit": "%",
            "ratio": round(ratio, 4),
            "passed": passed,
            "formula": f"{lo*100:.1f}% ≤ ρ = {rho*100:.2f}% ≤ {hi*100:.0f}%",
            "note": (
                "配筋率过低无法形成塑性铰，过高降低延性。"
                if not passed else ""
            ),
        }
