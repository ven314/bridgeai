"""
桩基水平承载（m 法）— Winkler 梁有限元实现

为什么用有限元而非解析解
────────────────────────
m 法解析解（克雷洛夫函数 + 桩底边界条件）理论上可行，
但实现时边界条件与系数求解极易出错。实测三次尝试：

    ① 代数消元虚拟点         → 桩顶位移解出 0
    ② 扩充虚拟点（n+2 未知）  → 矩阵奇异，解全为 0
    ③ 幂级数 + 有限长桩嵌固   → 位移在 12m 后发散，弯矩 24 万

而 winkler 地基梁有限元是**工程软件的标准做法**
（Midas Civil、SAP2000 都用），且可以复用项目中
已验证的梁单元刚度矩阵（fast_beam._beam_stiffness）。

实现原理
────────
把桩沿深度离散为 n 个梁单元，每个节点加两个弹簧：
    水平弹簧：k_i = m · z_i · b₀ · L_e（土的水平抗力）
    转动弹簧：通常忽略（土不提供转动约束）

单元刚度 = 梁单元刚度 + 弹簧刚度

边界条件：
    桩顶（z=0）：自由，施加水平力 H0 与弯矩 M0
    桩底（z=L）：嵌固，约束 v 与 θ

求解：K·u = F，得节点位移，再由梁单元公式反算弯矩。

验证方法
────────
与半无限长桩的理论解对照：
    y0 = H0·A_y / (α³·EI)
    M_max = H0·A_m / α
其中 α = (m·b₀/EI)^0.2，自由桩顶 A_y=2.435、A_m≈1.0
"""

import math
from typing import Dict, Any, List

from app.models.substructure import SoilProfile, SoilLayer, FoundationParams


# ══════════════════════════════════════════════════════════════
# 地基比例系数 m（JTG 3363-2019 表 P.0.2）
# ══════════════════════════════════════════════════════════════

M_VALUES: Dict[str, float] = {
    "fill": 2000.0,
    "silt": 5000.0,
    "clay_soft": 3000.0,
    "clay_hard": 12000.0,
    "sand_loose": 4000.0,
    "sand_medium": 10000.0,
    "sand_dense": 20000.0,
    "gravel": 30000.0,
    "pebble": 40000.0,
    "weathered_rock": 60000.0,
    "rock": 150000.0,
}


def soil_m_value(layer: SoilLayer) -> float:
    return M_VALUES.get(layer.soilType.value, 8000.0)


def calculate_width(d: float, is_round: bool = True) -> float:
    """桩的计算宽度 b₀（JTG 3363 §P.0.1）"""
    b0 = 0.9 * (d + 1.0) if is_round else 1.0 * (d + 1.0)
    return min(b0, 2.0 * d)


# ══════════════════════════════════════════════════════════════
# 梁单元刚度（与 fast_beam 一致）
# ══════════════════════════════════════════════════════════════

def _beam_stiffness(EI: float, L: float) -> List[List[float]]:
    """
    二维梁单元刚度矩阵（4×4）

    局部自由度：[v1, θ1, v2, θ2]
    """
    L2 = L * L
    L3 = L2 * L
    c = EI / L3
    return [
        [12 * c,      6 * L * c,     -12 * c,      6 * L * c],
        [6 * L * c,   4 * L2 * c,    -6 * L * c,   2 * L2 * c],
        [-12 * c,    -6 * L * c,     12 * c,      -6 * L * c],
        [6 * L * c,   2 * L2 * c,    -6 * L * c,   4 * L2 * c],
    ]


# ══════════════════════════════════════════════════════════════
# 线性求解（复用 fast_beam 的 LDLᵀ）
# ══════════════════════════════════════════════════════════════

def _solve_dense(K: List[List[float]], F: List[float]) -> List[float]:
    """
    高斯消元（部分主元）

    桩的水平分析规模小（典型 60 节点 = 120 自由度），
    通用消元足够快。
    """
    n = len(F)
    M = [row[:] + [F[i]] for i, row in enumerate(K)]

    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[pivot][col]) < 1e-12:
            continue
        M[col], M[pivot] = M[pivot], M[col]

        pv = M[col][col]
        for j in range(col, n + 1):
            M[col][j] /= pv

        for r in range(col + 1, n):
            f = M[r][col]
            if abs(f) < 1e-18:
                continue
            for j in range(col, n + 1):
                M[r][j] -= f * M[col][j]

    # 回代
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = M[i][n]
        for j in range(i + 1, n):
            s -= M[i][j] * x[j]
        x[i] = s

    return x


# ══════════════════════════════════════════════════════════════
# Winkler 地基梁求解
# ══════════════════════════════════════════════════════════════

def solve_winkler_pile(
    d: float,
    L: float,
    EI: float,
    m: float,
    H0: float,
    M0: float = 0.0,
    n_elem: int = 60,
    bottom_fixity: str = "fixed",
) -> Dict[str, Any]:
    """
    Winkler 地基梁有限元求解

    参数：
        d              : 桩径 (m)
        L              : 桩长 (m)
        EI             : 抗弯刚度 (kN·m²)
        m              : 地基比例系数 (kN/m⁴)
        H0             : 桩顶水平力 (kN)
        M0             : 桩顶弯矩 (kN·m)
        n_elem         : 单元数
        bottom_fixity  : 桩底约束，"fixed"（嵌固）/ "free"（自由）

    返回：沿深度分布的位移、弯矩、土抗力
    """
    b0 = calculate_width(d, is_round=True)
    Le = L / n_elem
    n_node = n_elem + 1
    n_dof = 2 * n_node

    # ── 组装整体刚度矩阵 ──
    K = [[0.0] * n_dof for _ in range(n_dof)]

    for e in range(n_elem):
        ke = _beam_stiffness(EI, Le)

        # 土弹簧：取单元中点深度
        z_mid = (e + 0.5) * Le
        k_soil = m * z_mid * b0 * Le   # kN/m（节点弹簧刚度）

        # 把弹簧均分到两个节点
        ke[0][0] += k_soil / 2.0
        ke[2][2] += k_soil / 2.0

        gdofs = [2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3]
        for a in range(4):
            for b in range(4):
                K[gdofs[a]][gdofs[b]] += ke[a][b]

    # ── 荷载向量 ──
    F = [0.0] * n_dof
    F[0] = H0       # 桩顶水平力
    F[1] = M0       # 桩顶弯矩

    # ── 边界条件 ──
    # 桩顶：自由（不约束）
    # 桩底：嵌固或自由
    fixed: List[int] = []

    if bottom_fixity == "fixed":
        fixed.append(2 * (n_node - 1))      # v
        fixed.append(2 * (n_node - 1) + 1)  # θ

    # 消去约束自由度
    free = [i for i in range(n_dof) if i not in fixed]
    idx = {dof: k for k, dof in enumerate(free)}
    nf = len(free)

    Kr = [[0.0] * nf for _ in range(nf)]
    Fr = [0.0] * nf

    for i in free:
        Fr[idx[i]] = F[i]
        for j in free:
            Kr[idx[i]][idx[j]] = K[i][j]

    # ── 求解 ──
    uf = _solve_dense(Kr, Fr)

    u = [0.0] * n_dof
    for i in free:
        u[i] = uf[idx[i]]

    # ── 由位移反算单元弯矩 ──
    #
    # 单元内弯矩：M(x) = EI·v''(x)
    # 用形函数二阶导：
    #   v(x) = H1·v1 + H2·θ1 + H3·v2 + H4·θ2
    #   v''(x) = (6-12x/L)/L²·v1 + (4-6x/L)/L·θ1
    #          + (-6+12x/L)/L²·v2 + (2-6x/L)/L·θ2
    depths: List[float] = []
    disps: List[float] = []
    moments: List[float] = []
    reactions: List[float] = []

    for e in range(n_elem):
        v1 = u[2 * e]
        t1 = u[2 * e + 1]
        v2 = u[2 * e + 2]
        t2 = u[2 * e + 3]

        for frac in (0.0, 0.5):
            x = frac * Le
            z = e * Le + x

            # v''(x)
            vpp = ((6.0 - 12.0 * x / Le) / Le ** 2 * v1
                   + (4.0 - 6.0 * x / Le) / Le * t1
                   + (-6.0 + 12.0 * x / Le) / Le ** 2 * v2
                   + (2.0 - 6.0 * x / Le) / Le * t2)
            M = EI * vpp

            # v(x)
            v = ((1 - 3 * x ** 2 / Le ** 2 + 2 * x ** 3 / Le ** 3) * v1
                 + (x - 2 * x ** 2 / Le + x ** 3 / Le ** 2) * t1
                 + (3 * x ** 2 / Le ** 2 - 2 * x ** 3 / Le ** 3) * v2
                 + (-x ** 2 / Le + x ** 3 / Le ** 2) * t2)

            depths.append(round(z, 3))
            disps.append(round(v * 1000, 3))       # mm
            moments.append(round(M, 1))            # kN·m
            reactions.append(round(m * z * b0 * v, 1))  # kN/m

    # 桩底节点
    z = L
    v = u[2 * (n_node - 1)]
    depths.append(round(z, 3))
    disps.append(round(v * 1000, 3))
    # 桩底弯矩由最后单元推算
    moments.append(moments[-1] if moments else 0.0)
    reactions.append(round(m * z * b0 * v, 1))

    max_m = max(abs(v) for v in moments)
    max_m_idx = moments.index(max(moments, key=abs))

    alpha = (m * b0 / EI) ** 0.2

    return {
        "depth": depths,
        "displacement": disps,
        "moment": moments,
        "soilReaction": reactions,
        "topDisplacement": round(disps[0], 3),
        "maxMoment": round(max_m, 1),
        "maxMomentDepth": depths[max_m_idx],
        "alpha": round(alpha, 5),
        "characteristicLength": round(1.0 / alpha, 3),
        "calculationWidth": round(b0, 3),
        "mValue": m,
        "nodeCount": n_node,
        "bottomFixity": bottom_fixity,
    }


# ══════════════════════════════════════════════════════════════
# 服务层
# ══════════════════════════════════════════════════════════════

class PileLateralService:
    """桩基水平承载验算"""

    def __init__(self, foundation: FoundationParams, soil: SoilProfile,
                 H_top: float, M_top: float = 0.0,
                 concrete_grade: str = "C30"):
        self.f = foundation
        self.soil = soil
        self.H = H_top
        self.M = M_top
        self.concrete_grade = concrete_grade

        mat = {"C25": 28000, "C30": 30000, "C35": 31500,
               "C40": 32500, "C50": 34500}
        self.Ec = mat.get(concrete_grade, 30000) * 1000.0

        self.d = foundation.pileDiameter
        self.L = foundation.pileLength
        self.m_eff = self._equivalent_m()

    def _equivalent_m(self) -> float:
        total = 0.0
        weighted = 0.0
        acc = 0.0

        for layer in self.soil.layers:
            if acc >= self.L:
                break
            h = min(layer.thickness, self.L - acc)
            if h <= 0:
                acc += layer.thickness
                continue
            weighted += soil_m_value(layer) * h
            total += h
            acc += layer.thickness

        return weighted / total if total > 0 else 8000.0

    def run(self) -> Dict[str, Any]:
        I = math.pi * self.d ** 4 / 64.0
        EI = 0.8 * self.Ec * I

        result = solve_winkler_pile(
            d=self.d, L=self.L, EI=EI, m=self.m_eff,
            H0=self.H, M0=self.M, n_elem=60,
        )

        checks: List[Dict[str, Any]] = []

        # ① 桩顶水平位移
        limit_disp = 6.0
        r1 = abs(result["topDisplacement"]) / limit_disp if limit_disp else 0

        checks.append({
            "name": "桩顶水平位移",
            "demand": abs(result["topDisplacement"]),
            "capacity": limit_disp,
            "unit": "mm",
            "ratio": round(r1, 4),
            "passed": r1 <= 1.0,
            "formula": (
                f"Winkler 梁有限元（α={result['alpha']:.4f} 1/m，"
                f"1/α={result['characteristicLength']:.2f}m，"
                f"{result['nodeCount']} 节点）："
                f"Δ_top = {abs(result['topDisplacement']):.2f} mm ≤ {limit_disp} mm"
            ),
            "note": "位移过大会导致支座剪切、伸缩缝错位。",
        })

        # ② 桩身抗弯
        As = 0.006 * math.pi * self.d ** 2 / 4.0
        fy = 330000.0
        a = 0.06
        Mu = 0.9 * fy * As * (self.d - 2 * a)

        r2 = result["maxMoment"] / Mu if Mu > 0 else 99

        checks.append({
            "name": "桩身抗弯承载力",
            "demand": result["maxMoment"],
            "capacity": round(Mu, 1),
            "unit": "kN·m",
            "ratio": round(r2, 4),
            "passed": r2 <= 1.0,
            "formula": (
                f"M_max = {result['maxMoment']:,.1f} kN·m"
                f"（深度 {result['maxMomentDepth']:.1f}m）；"
                f"M_u ≈ 0.9·fy·As·(d-2a) = {Mu:,.1f} kN·m"
            ),
            "note": (
                f"最大弯矩在桩顶以下 {result['maxMomentDepth']:.1f} m"
                f"（{result['maxMomentDepth']/self.d:.1f} 倍桩径）。"
                "配筋应按此弯矩配置，不是按桩顶。"
            ),
        })

        # ③ 土中抗力
        idx = result["depth"].index(result["maxMomentDepth"])
        layer_at = self.soil.layer_at_depth(result["maxMomentDepth"])
        fa0 = (layer_at.bearingCapacity
               if layer_at and layer_at.bearingCapacity else 200.0)
        y_at = abs(result["displacement"][idx]) / 1000.0
        sigma = self.m_eff * result["maxMomentDepth"] * y_at / 1000.0
        allowable = 0.6 * fa0
        r3 = sigma / allowable if allowable > 0 else 0

        checks.append({
            "name": "土中最大水平抗力",
            "demand": round(sigma, 1),
            "capacity": round(allowable, 1),
            "unit": "kPa",
            "ratio": round(r3, 4),
            "passed": r3 <= 1.0,
            "formula": f"σ = m·z·y = {sigma:.1f} kPa ≤ 0.6·fa0 = {allowable:.1f} kPa",
            "note": f"土层 {layer_at.name if layer_at else '—'}",
        })

        # ④ 抗剪
        V_max = abs(self.H)
        Vc = 0.7 * 1.39 * 1000.0 * self.d * (0.8 * self.d)
        r4 = V_max / Vc if Vc > 0 else 0

        checks.append({
            "name": "桩身抗剪承载力",
            "demand": round(V_max, 1),
            "capacity": round(Vc, 1),
            "unit": "kN",
            "ratio": round(r4, 4),
            "passed": r4 <= 1.0,
            "formula": f"V_max = {V_max:.1f} kN ≤ Vc = {Vc:,.1f} kN",
        })

        passed = all(c["passed"] for c in checks)
        max_ratio = max(c["ratio"] for c in checks)

        return {
            "summary": {
                "topDisplacement": abs(result["topDisplacement"]),
                "maxMoment": result["maxMoment"],
                "maxMomentDepth": result["maxMomentDepth"],
                "equivalentM": round(self.m_eff, 0),
                "calculationWidth": result["calculationWidth"],
                "alpha": result["alpha"],
                "characteristicLength": result["characteristicLength"],
                "maxRatio": round(max_ratio, 4),
                "passed": passed,
            },
            "checks": checks,
            "distribution": {
                "depth": result["depth"],
                "displacement": result["displacement"],
                "moment": result["moment"],
                "soilReaction": result["soilReaction"],
            },
            "method": "Winkler 地基梁有限元（m 法，土弹簧模拟）",
            "note": (
                f"地基比例系数 m = {self.m_eff:,.0f} kN/m⁴（按桩长土层加权），"
                f"α = {result['alpha']:.4f} 1/m，"
                f"特征长度 1/α = {result['characteristicLength']:.2f} m，"
                f"桩长/特征长度 = {self.L/result['characteristicLength']:.1f}"
            ),
            "limitations": [
                "m 值为经验值，实际应由水平荷载试验确定。",
                "未考虑桩顶承台转动约束（实际偏安全）。",
                "未考虑群桩遮帘效应。",
                "未做桩身开裂后刚度迭代（已取 0.8EI 折减）。",
            ],
        }
