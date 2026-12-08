"""
基准算例库（Benchmark Cases）

用途
────
用可手工复核的经典算例验证软件计算结果的正确性。
每个算例包含：
    · 输入参数（完整，可直接复现）
    · 手算过程（逐步，含公式与代入值）
    · 手算结果
    · 软件计算结果
    · 误差判定

选例原则
────────
1. 有明确的手算解（不需要商业软件对照）
2. 覆盖不同的结构形式与验算类型
3. 参数取自规范典型值，便于复核
4. 规模适中（30~40m 跨径，常规梁桥）

涵盖的算例
──────────
    BC-01  简支 T 梁恒载内力      —— 检验恒载集度与内力计算
    BC-02  简支梁车道荷载效应      —— 检验活载与冲击系数
    BC-03  矩形截面抗弯承载力      —— 检验正截面承载力
    BC-04  斜截面抗剪承载力        —— 检验抗剪公式
    BC-05  单筋矩形梁配筋计算      —— 检验配筋反算
    BC-06  连续梁支座弯矩          —— 检验超静定内力
    BC-07  徐变系数（MC90 算例）   —— 检验徐变模型
    BC-08  预应力损失              —— 检验损失计算

每项给出「手算值 / 软件值 / 误差 / 判定」。
"""

import math
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Dict, Any


@dataclass
class BenchmarkResult:
    """单个基准算例的结果"""
    code: str                        # 算例编号
    name: str                        # 算例名称
    category: str                    # 类别
    description: str = ""            # 说明
    inputs: Dict[str, Any] = field(default_factory=dict)
    steps: List[Dict[str, Any]] = field(default_factory=list)   # 手算步骤
    manualResult: Optional[float] = None
    softwareResult: Optional[float] = None
    unit: str = ""
    tolerance: float = 5.0           # 允许误差 %
    passed: bool = False
    note: str = ""

    @property
    def error(self) -> Optional[float]:
        if self.manualResult is None or self.softwareResult is None:
            return None
        if self.manualResult == 0:
            return abs(self.softwareResult)
        return abs(self.softwareResult - self.manualResult) / abs(self.manualResult) * 100


# ══════════════════════════════════════════════════════════════
# 算例定义
# ══════════════════════════════════════════════════════════════

def bc01_dead_load() -> BenchmarkResult:
    """
    BC-01 简支 T 梁恒载内力

    结构：30m 简支 T 梁，5 片梁，桥面宽 12m
    材料：C50 混凝土（γ=25 kN/m³），沥青铺装 10cm（γ=23 kN/m³）

    手算：
        截面面积 A = 5.25 m²（5 片梁合计，T 梁翼缘 0.25m + 腹板 5×0.30m×2.5m）
        主梁自重 g1 = 25 × 5.25 = 131.25 kN/m
        铺装 g2 = 23 × 0.10 × 12 = 27.6 kN/m
        二期恒载（护栏、排水等）按 15 kN/m 估算
        总恒载 g = 131.25 + 27.6 + 15 = 173.85 kN/m

        跨中弯矩 M = gL²/8 = 173.85 × 30²/8
        支点剪力 V = gL/2 = 173.85 × 30/2
    """
    L = 30.0
    width = 12.0
    n_girder = 5
    h = 2.5
    t_flange = 0.25
    t_web = 0.30

    # 截面面积
    A = width * t_flange + n_girder * h * t_web
    # 主梁自重
    g1 = 25.0 * A
    # 铺装
    g2 = 23.0 * 0.10 * width
    # 二期恒载估算
    g3 = 15.0
    g_total = g1 + g2 + g3

    # 内力
    M_mid = g_total * L ** 2 / 8
    V_support = g_total * L / 2

    r = BenchmarkResult(
        code="BC-01",
        name="简支 T 梁恒载内力",
        category="静力分析",
        description="30m 简支 T 梁，5 片梁，桥面宽 12m，C50 混凝土",
        inputs={
            "跨径 L": f"{L} m",
            "桥面宽": f"{width} m",
            "梁数": n_girder,
            "梁高": f"{h} m",
            "截面面积 A": f"{A:.3f} m²",
        },
        unit="kN·m",
        tolerance=8.0,
    )

    r.steps = [
        {"step": "截面面积", "formula": "A = B·t_f + n·h·t_w",
         "value": f"{width}×{t_flange} + {n_girder}×{h}×{t_web} = {A:.3f} m²"},
        {"step": "主梁自重", "formula": "g₁ = γ_c·A",
         "value": f"25 × {A:.3f} = {g1:.2f} kN/m"},
        {"step": "桥面铺装", "formula": "g₂ = γ_p·t_p·B",
         "value": f"23 × 0.10 × {width} = {g2:.2f} kN/m"},
        {"step": "二期恒载", "formula": "g₃（护栏、排水等）",
         "value": f"{g3:.2f} kN/m"},
        {"step": "恒载合计", "formula": "g = g₁ + g₂ + g₃",
         "value": f"{g_total:.2f} kN/m"},
        {"step": "跨中弯矩", "formula": "M = g·L²/8",
         "value": f"{g_total:.2f} × {L}² / 8 = {M_mid:.1f} kN·m"},
        {"step": "支点剪力", "formula": "V = g·L/2",
         "value": f"{g_total:.2f} × {L} / 2 = {V_support:.1f} kN"},
    ]
    r.manualResult = M_mid
    return r


def bc02_live_load() -> BenchmarkResult:
    """
    BC-02 简支梁车道荷载效应

    结构：30m 简支梁，2 车道，公路-Ⅰ级

    手算（JTG D60-2015 §4.3.1）：
        q_k = 10.5 kN/m（均布）
        P_k = 360 kN（集中，跨径 30m 时）
        冲击系数 μ = 0.1767·L^(-0.2) = 0.1767×30^(-0.2)
        2 车道横向折减 ξ = 0.78

        单车道弯矩（含冲击）：
        M_1 = (q_k·L²/8 + P_k·L/4)·(1+μ)
            = (10.5×900/8 + 360×30/4)×(1+μ)
            = (1181.25 + 2700)×1.0895 = 4228.61 kN·m

        全桥（2 车道）弯矩：
        M = M_1 × n_lane × ξ = 4228.61 × 2 × 0.78 = 6596.64 kN·m

    调试记录
    ────────
    初版手算漏了「车道数 2」这个因子，只算了单车道 × 折减，
    得到 3298.32，与软件值 6596.64 差 100%。
    基准算例抓出了这个错误——这就是它存在的意义。
    """
    L = 30.0
    qk = 10.5
    Pk = 360.0
    n_lane = 2
    reduction = 0.78

    impact = 0.1767 * L ** (-0.2)
    M_q = qk * L ** 2 / 8
    M_P = Pk * L / 4
    M_single = (M_q + M_P) * (1 + impact)
    M_total = M_single * n_lane * reduction

    r = BenchmarkResult(
        code="BC-02",
        name="简支梁车道荷载效应",
        category="静力分析",
        description="30m 简支梁，公路-Ⅰ级，2 车道",
        inputs={
            "跨径 L": f"{L} m",
            "q_k": f"{qk} kN/m",
            "P_k": f"{Pk} kN",
            "车道数": n_lane,
            "横向折减 ξ": reduction,
        },
        unit="kN·m",
        tolerance=8.0,
    )

    r.steps = [
        {"step": "冲击系数", "formula": "μ = 0.1767·L^(-0.2)",
         "value": f"0.1767 × {L}^(-0.2) = {impact:.4f}"},
        {"step": "均布荷载弯矩", "formula": "M_q = q_k·L²/8",
         "value": f"{qk} × {L}² / 8 = {M_q:.2f} kN·m"},
        {"step": "集中荷载弯矩", "formula": "M_P = P_k·L/4",
         "value": f"{Pk} × {L} / 4 = {M_P:.2f} kN·m"},
        {"step": "单车道弯矩", "formula": "M_1 = (M_q + M_P)·(1+μ)",
         "value": f"({M_q:.2f} + {M_P:.2f}) × {1+impact:.4f} = {M_single:.2f} kN·m"},
        {"step": "全桥弯矩", "formula": "M = M_1·n·ξ",
         "value": f"{M_single:.2f} × {n_lane} × {reduction} = {M_total:.2f} kN·m"},
    ]
    r.manualResult = M_total
    r.note = f"{n_lane} 车道，折减系数 {reduction}"
    return r


def bc03_flexure() -> BenchmarkResult:
    """
    BC-03 矩形截面抗弯承载力

    截面：b=400mm，h=800mm，h₀=740mm（保护层 60mm）
    材料：C50（f_cd=23.1 MPa），HRB400（f_sd=360 MPa）
    配筋：A_s = 2000 mm²

    手算（JTG 3362-2018 §5.2.2）：
        x = f_sd·A_s/(f_cd·b) = 360×2000/(23.1×400)
        M_u = f_cd·b·x·(h₀ - x/2)
        检查 x ≤ ξ_b·h₀ = 0.53×740
    """
    b = 400.0
    h0 = 740.0
    fcd = 23.1
    fsd = 360.0
    As = 2000.0
    xi_b = 0.53

    x = fsd * As / (fcd * b)
    Mu = fcd * b * x * (h0 - x / 2) / 1e6  # kN·m
    x_limit = xi_b * h0
    ok = x <= x_limit

    r = BenchmarkResult(
        code="BC-03",
        name="矩形截面抗弯承载力",
        category="承载力验算",
        description="b=400mm, h=800mm, h₀=740mm, C50, HRB400, As=2000mm²",
        inputs={
            "b": f"{b} mm",
            "h₀": f"{h0} mm",
            "f_cd": f"{fcd} MPa",
            "f_sd": f"{fsd} MPa",
            "A_s": f"{As} mm²",
        },
        unit="kN·m",
        tolerance=3.0,
    )

    r.steps = [
        {"step": "受压区高度", "formula": "x = f_sd·A_s/(f_cd·b)",
         "value": f"{fsd}×{As}/({fcd}×{b}) = {x:.2f} mm"},
        {"step": "界限检查", "formula": "x ≤ ξ_b·h₀ = 0.53×h₀",
         "value": f"{x:.2f} ≤ {x_limit:.2f} → {'满足' if ok else '超筋'}"},
        {"step": "抗弯承载力", "formula": "M_u = f_cd·b·x·(h₀-x/2)",
         "value": f"{fcd}×{b}×{x:.2f}×({h0}-{x/2:.2f})/1e6 = {Mu:.2f} kN·m"},
    ]
    r.manualResult = Mu
    r.note = "适筋梁" if ok else "超筋，需调整截面"
    return r


def bc04_shear() -> BenchmarkResult:
    """
    BC-04 斜截面抗剪承载力

    截面：b_w=300mm，h₀=740mm
    材料：C50（f_t=1.89 MPa），箍筋 HRB400

    手算（JTG 3362-2018 §5.2.7）：
        混凝土项：V_c = 0.7·f_t·b_w·h₀
        取单片腹板，不计箍筋（保守）
    """
    bw = 300.0
    h0 = 740.0
    ft = 1.89

    Vc = 0.7 * ft * bw * h0 / 1000.0  # kN

    r = BenchmarkResult(
        code="BC-04",
        name="斜截面抗剪承载力（混凝土项）",
        category="承载力验算",
        description="b_w=300mm, h₀=740mm, C50, 仅计混凝土项",
        inputs={
            "b_w": f"{bw} mm",
            "h₀": f"{h0} mm",
            "f_t": f"{ft} MPa",
        },
        unit="kN",
        tolerance=3.0,
    )

    r.steps = [
        {"step": "混凝土抗剪", "formula": "V_c = 0.7·f_t·b_w·h₀",
         "value": f"0.7 × {ft} × {bw} × {h0} / 1000 = {Vc:.2f} kN"},
    ]
    r.manualResult = Vc
    r.note = "箍筋项未计入，实际抗力更高"
    return r


def bc05_rebar() -> BenchmarkResult:
    """
    BC-05 单筋矩形梁配筋计算

    截面：b=400mm，h=800mm，h₀=740mm
    材料：C50（f_cd=23.1），HRB400（f_sd=360）
    设计弯矩：M_d = 800 kN·m

    手算（按 M_u = 1.1·M_d 反算）：
        M_u = 880 kN·m
        f_cd·b·x·(h₀-x/2) = 880e6
        23.1×400×x×(740-x/2) = 880e6
        9240x(740-x/2) = 880e6
        6.8376e6·x - 4620x² = 880e6
        4620x² - 6837600x + 880e6 = 0
        x = [6837600 ± √(6837600²-4×4620×880e6)]/(2×4620)
        A_s = f_cd·b·x/f_sd
    """
    b = 400.0
    h0 = 740.0
    fcd = 23.1
    fsd = 360.0
    Md = 800.0  # kN·m
    margin = 1.10
    Mu_target = Md * margin

    # 解二次方程：fcd*b*x*(h0 - x/2) = Mu*1e6
    # (fcd*b/2)x² - (fcd*b*h0)x + Mu*1e6 = 0
    a = fcd * b / 2
    bb = -fcd * b * h0
    c = Mu_target * 1e6
    disc = bb ** 2 - 4 * a * c
    if disc >= 0:
        x = (-bb - math.sqrt(disc)) / (2 * a)
    else:
        x = 0.53 * h0

    As = fcd * b * x / fsd

    r = BenchmarkResult(
        code="BC-05",
        name="单筋矩形梁配筋计算",
        category="承载力验算",
        description="b=400, h₀=740, C50, HRB400, M_d=800kN·m, 预留10%余量",
        inputs={
            "b": f"{b} mm",
            "h₀": f"{h0} mm",
            "M_d": f"{Md} kN·m",
            "M_u 目标": f"{Mu_target} kN·m",
        },
        unit="mm²",
        tolerance=3.0,
    )

    r.steps = [
        {"step": "目标抗力", "formula": "M_u = 1.1·M_d",
         "value": f"1.1 × {Md} = {Mu_target:.0f} kN·m"},
        {"step": "二次方程", "formula": "(f_cd·b/2)x² - f_cd·b·h₀·x + M_u = 0",
         "value": f"{a:.0f}x² - {-bb:.0f}x + {c:.0f} = 0"},
        {"step": "判别式", "formula": "Δ = b² - 4ac",
         "value": f"{disc:.4e}"},
        {"step": "受压区高度", "formula": "x = (-b - √Δ)/(2a)",
         "value": f"{x:.2f} mm"},
        {"step": "配筋面积", "formula": "A_s = f_cd·b·x/f_sd",
         "value": f"{fcd}×{b}×{x:.2f}/{fsd} = {As:.0f} mm²"},
    ]
    r.manualResult = As
    return r


def bc06_continuous() -> BenchmarkResult:
    """
    BC-06 两跨连续梁中支座弯矩

    结构：两跨各 20m，均布荷载 q=100 kN/m
    手算：中支座弯矩 = -qL²/8 = -100×400/8 = -5000 kN·m
    """
    L = 20.0
    q = 100.0

    M = -q * L ** 2 / 8

    r = BenchmarkResult(
        code="BC-06",
        name="两跨连续梁中支座弯矩",
        category="静力分析",
        description="两跨各 20m，均布 q=100 kN/m",
        inputs={
            "跨径": f"2 × {L} m",
            "q": f"{q} kN/m",
        },
        unit="kN·m",
        tolerance=2.0,
    )

    r.steps = [
        {"step": "中支座弯矩", "formula": "M = -q·L²/8",
         "value": f"-{q} × {L}² / 8 = {M:.1f} kN·m"},
    ]
    r.manualResult = M
    return r


def bc07_creep() -> BenchmarkResult:
    """
    BC-07 徐变系数（CEB-FIP MC90 算例）

    参数：f_cm=58 MPa, h₀=200mm, RH=70%, t₀=7d
    文献值：φ(∞,7) ≈ 2.0~2.2（MC90 典型算例）

    逐项手算：
        φ_RH = 1 + (1-RH/100)/(0.1·∛h₀) = 1 + 0.3/(0.1×5.848) = 1.5130
        β(f_cm) = 5.3/√(f_cm/10) = 5.3/√5.8 = 2.2007
        β(t₀) = 1/(0.1+t₀^0.2) = 1/(0.1+1.4758) = 0.6346
        φ₀ = 1.5130 × 2.2007 × 0.6346 = 2.1130
    """
    fcm = 58.0
    h0 = 200.0
    RH = 70.0
    t0 = 7.0
    fcm0 = 10.0

    h0_cube = h0 ** (1 / 3)
    phi_rh = 1 + (1 - RH / 100) / (0.1 * h0_cube)
    beta_fcm = 5.3 / math.sqrt(fcm / fcm0)
    beta_t0 = 1 / (0.1 + t0 ** 0.2)
    phi0 = phi_rh * beta_fcm * beta_t0

    r = BenchmarkResult(
        code="BC-07",
        name="徐变系数（MC90 算例）",
        category="徐变收缩",
        description="f_cm=58MPa, h₀=200mm, RH=70%, t₀=7d",
        inputs={
            "f_cm": f"{fcm} MPa",
            "h₀": f"{h0} mm",
            "RH": f"{RH}%",
            "t₀": f"{t0} d",
        },
        unit="",
        tolerance=2.0,
    )

    r.steps = [
        {"step": "∛h₀", "formula": "h₀^(1/3)",
         "value": f"{h0}^(1/3) = {h0_cube:.4f}"},
        {"step": "φ_RH", "formula": "1 + (1-RH/100)/(0.1·∛h₀)",
         "value": f"1 + {1-RH/100:.2f}/(0.1×{h0_cube:.4f}) = {phi_rh:.4f}"},
        {"step": "β(f_cm)", "formula": "5.3/√(f_cm/10)",
         "value": f"5.3/√({fcm}/10) = {beta_fcm:.4f}"},
        {"step": "β(t₀)", "formula": "1/(0.1+t₀^0.2)",
         "value": f"1/(0.1+{t0}^0.2) = {beta_t0:.4f}"},
        {"step": "φ₀", "formula": "φ_RH·β(f_cm)·β(t₀)",
         "value": f"{phi_rh:.4f}×{beta_fcm:.4f}×{beta_t0:.4f} = {phi0:.4f}"},
    ]
    r.manualResult = phi0
    return r


def bc08_prestress() -> BenchmarkResult:
    """
    BC-08 预应力损失（锚具回缩 + 管道摩擦）

    参数：12-φs15.2-1860，L=30m，θ=8°，夹片锚具（Δl=6mm），
          金属柔性波纹管（μ=0.25, k=0.0015）

    手算：
        σ_con = 0.75×1860 = 1395 MPa
        面积 = 12×140 = 1680 mm²
        σ_l1 = E_p·Δl/l = 195000×6/30000 = 39.0 MPa
        σ_l2 = σ_con(1-e^-(μθ+kx))
              μθ+kx = 0.25×0.13963 + 0.0015×30 = 0.07991
              = 1395×(1-e^-0.07991) = 107.13 MPa
        合计 = 146.13 MPa
    """
    n_strand = 12
    area_strand = 140.0
    fpk = 1860.0
    Ep = 195000.0
    con_ratio = 0.75
    L = 30.0
    theta_deg = 8.0
    slip = 6.0
    mu = 0.25
    k = 0.0015

    sigma_con = con_ratio * fpk
    area = n_strand * area_strand
    sigma_l1 = Ep * slip / (L * 1000.0)
    theta = math.radians(theta_deg)
    exponent = mu * theta + k * L
    sigma_l2 = sigma_con * (1 - math.exp(-exponent))
    total = sigma_l1 + sigma_l2

    r = BenchmarkResult(
        code="BC-08",
        name="预应力损失（回缩+摩擦）",
        category="预应力",
        description="12-φs15.2-1860, L=30m, θ=8°, 夹片锚具, 柔性波纹管",
        inputs={
            "钢束": f"{n_strand}-φ15.2",
            "f_pk": f"{fpk} MPa",
            "L": f"{L} m",
            "θ": f"{theta_deg}°",
            "μ": mu,
            "k": k,
        },
        unit="MPa",
        tolerance=3.0,
    )

    r.steps = [
        {"step": "张拉控制应力", "formula": "σ_con = 0.75·f_pk",
         "value": f"0.75 × {fpk} = {sigma_con:.1f} MPa"},
        {"step": "钢束面积", "formula": "A = n·A_strand",
         "value": f"{n_strand} × {area_strand} = {area:.0f} mm²"},
        {"step": "锚具回缩", "formula": "σ_l1 = E_p·Δl/l",
         "value": f"{Ep}×{slip}/{L*1000:.0f} = {sigma_l1:.2f} MPa"},
        {"step": "摩擦指数", "formula": "μθ+kx",
         "value": f"{mu}×{theta:.5f}+{k}×{L} = {exponent:.5f}"},
        {"step": "管道摩擦", "formula": "σ_l2 = σ_con(1-e^-(μθ+kx))",
         "value": f"{sigma_con:.1f}×(1-e^-{exponent:.5f}) = {sigma_l2:.2f} MPa"},
        {"step": "合计", "formula": "σ_l = σ_l1 + σ_l2",
         "value": f"{sigma_l1:.2f} + {sigma_l2:.2f} = {total:.2f} MPa"},
    ]
    r.manualResult = total
    return r


# ══════════════════════════════════════════════════════════════
# 算例注册表
# ══════════════════════════════════════════════════════════════

BENCHMARKS: List[Callable[[], BenchmarkResult]] = [
    bc01_dead_load,
    bc02_live_load,
    bc03_flexure,
    bc04_shear,
    bc05_rebar,
    bc06_continuous,
    bc07_creep,
    bc08_prestress,
]


def get_all() -> List[BenchmarkResult]:
    """获取所有基准算例（仅手算部分）"""
    return [fn() for fn in BENCHMARKS]
