"""
结构可靠度分析

与现有软件的根本区别
────────────────────
Midas、桥梁博士等给出的是「安全系数 = 能力/需求」，
这是个确定性的比值，无法回答：

    · 这个设计真的安全吗？失效概率是多少？
    · 参数波动（混凝土强度离散、荷载超载）会带来多大风险？
    · 哪个参数最需要严格控制？

本模块用可靠度理论回答这些问题。

方法
────
1. **响应面代理模型**（Response Surface）
   直接调用有限元做可靠度迭代太慢（单次 7ms × 上千次）。
   先用少量采样（中心复合设计）拟合二次响应面，
   之后 FORM 迭代在代理模型上完成，单次评估微秒级。

2. **改进 HL-RF 迭代**（iHLRF）
   标准 FORM 求解设计点：
       u_{k+1} = u_k + λ·d_k,  d_k = (αᵀu_k + g/‖∇g‖)·α - u_k
   步长 λ 用 Armijo 线搜索确定，保证全局收敛。

3. **蒙特卡洛验证**
   直接抽样代入真实有限元（不是代理模型），
   验证 FORM 结果是否可信。这是判断可靠度分析本身是否正确的关键。

4. **重要性抽样**（Importance Sampling）
   小失效概率时 MCS 样本量不足，改用重要性抽样提高效率。

规范依据
────────
· GB 50153-2008《工程结构可靠性设计统一标准》
· JTG 2120-2020《公路工程结构可靠性设计统一标准》
· ISO 2394:2015 General principles on reliability for structures

目标可靠指标（JTG 2120-2020 表 5.3.1，承载能力极限状态）：
    安全等级一级  延性破坏 β_T = 4.2，脆性破坏 4.7
    安全等级二级  延性破坏 β_T = 3.7，脆性破坏 4.2
    安全等级三级  延性破坏 β_T = 3.2，脆性破坏 3.7
"""

import math
import random
from dataclasses import dataclass, field
from typing import Callable, List, Dict, Optional, Tuple


# ══════════════════════════════════════════════════════════════
# 随机变量定义
# ══════════════════════════════════════════════════════════════

@dataclass
class RandomVariable:
    """
    随机变量

    支持正态、对数正态、极值 I 型（Gumbel）分布。
    后两者是结构可靠度中最常用的非正态分布。
    """
    name: str
    label: str
    mean: float
    cov: float                      # 变异系数
    dist: str = "normal"            # normal / lognormal / gumbel
    unit: str = ""

    @property
    def std(self) -> float:
        return abs(self.mean) * self.cov

    def to_standard(self, x: float) -> float:
        """物理量 → 标准正态量（等概率变换）"""
        if self.dist == "lognormal":
            # 对数正态：ζ = √ln(1+δ²)，λ = ln μ - ζ²/2
            zeta = math.sqrt(math.log(1 + self.cov ** 2))
            lam = math.log(max(self.mean, 1e-12)) - zeta ** 2 / 2
            if x <= 0:
                return -8.0
            return (math.log(x) - lam) / zeta
        if self.dist == "gumbel":
            # 极值 I 型（最大值）：α = π/(σ√6)，u = μ - 0.5772/α
            sigma = self.std if self.std > 0 else abs(self.mean) * 1e-3
            alpha = math.pi / (sigma * math.sqrt(6))
            u_p = self.mean - 0.5772156649 / alpha
            # 逆变换：u = -ln(-ln F)
            p = math.exp(-math.exp(-alpha * (x - u_p)))
            p = min(max(p, 1e-16), 1 - 1e-16)
            return _norm_ppf(p)
        # 正态
        s = self.std if self.std > 0 else 1e-9
        return (x - self.mean) / s

    def to_physical(self, u: float) -> float:
        """标准正态量 → 物理量"""
        if self.dist == "lognormal":
            zeta = math.sqrt(math.log(1 + self.cov ** 2))
            lam = math.log(max(self.mean, 1e-12)) - zeta ** 2 / 2
            return math.exp(lam + zeta * u)
        if self.dist == "gumbel":
            sigma = self.std if self.std > 0 else abs(self.mean) * 1e-3
            alpha = math.pi / (sigma * math.sqrt(6))
            u_p = self.mean - 0.5772156649 / alpha
            p = _norm_cdf(u)
            p = min(max(p, 1e-16), 1 - 1e-16)
            return u_p - math.log(-math.log(p)) / alpha
        s = self.std if self.std > 0 else 1e-9
        return self.mean + s * u

    def sample(self, rng: random.Random) -> float:
        """按分布抽样"""
        u = rng.gauss(0, 1)
        return self.to_physical(u)


# ══════════════════════════════════════════════════════════════
# 标准正态分布函数
# ══════════════════════════════════════════════════════════════

def _norm_cdf(x: float) -> float:
    """标准正态 CDF（Abramowitz-Stegun 26.2.17，精度 7.5e-8）"""
    if x < -8:
        return 0.0
    if x > 8:
        return 1.0
    t = 1.0 / (1.0 + 0.2316419 * abs(x))
    poly = t * (0.319381530 + t * (-0.356563782 + t * (1.781477937
                + t * (-1.821255978 + t * 1.330274429))))
    cdf = 1.0 - math.exp(-x * x / 2.0) / math.sqrt(2 * math.pi) * poly
    return cdf if x >= 0 else 1.0 - cdf


def _norm_ppf(p: float) -> float:
    """标准正态逆 CDF（Moran 近似 + 一步 Newton 修正）"""
    if p <= 1e-16:
        return -8.2
    if p >= 1 - 1e-16:
        return 8.2
    if p < 0.5:
        return -_norm_ppf(1 - p)
    # 用有理逼近
    t = math.sqrt(-2 * math.log(1 - p))
    x = t - (2.515517 + t * (0.802853 + t * 0.010328)) / \
        (1 + t * (1.432788 + t * (0.189269 + t * 0.001308)))
    # Newton 修正
    for _ in range(2):
        cdf = _norm_cdf(x)
        if cdf <= 1e-16 or cdf >= 1 - 1e-16:
            break
        pdf = math.exp(-x * x / 2) / math.sqrt(2 * math.pi)
        x -= (cdf - p) / max(pdf, 1e-300)
    return x


def beta_to_pf(beta: float) -> float:
    """可靠指标 → 失效概率"""
    return _norm_cdf(-beta)


def pf_to_beta(pf: float) -> float:
    """失效概率 → 可靠指标"""
    return -_norm_ppf(max(pf, 1e-16))


# ══════════════════════════════════════════════════════════════
# 响应面代理模型
# ══════════════════════════════════════════════════════════════

class ResponseSurface:
    """
    二次响应面代理模型

    g(u) ≈ a0 + Σ a_i·u_i + Σ a_ii·u_i² + Σ_{i<j} a_ij·u_i·u_j

    用中心复合设计（Central Composite Design）采样：
        · 中心点 1 个（可重复取均值减小噪声）
        · 轴向点 ±α（α = 2^(n/4)，保证可旋转性）
        · 无纯析因点（项数已够，省计算量）

    对 n 个变量需要 2n+1 次真实函数评估（含中心点），
    远少于直接 FORM 迭代所需的数百次。
    """

    def __init__(self, n_var: int):
        self.n = n_var
        # 项：1, u_i (n), u_i² (n), u_i·u_j (n(n-1)/2)
        self.n_terms = 1 + n_var + n_var + n_var * (n_var - 1) // 2
        self.coef: List[float] = [0.0] * self.n_terms
        self.fitted = False
        self.r2 = 0.0
        self.samples: List[Tuple[List[float], float]] = []

    def _expand(self, u: List[float]) -> List[float]:
        """构造设计矩阵的一行"""
        row = [1.0]
        row.extend(u)
        row.extend(x * x for x in u)
        for i in range(self.n):
            for j in range(i + 1, self.n):
                row.append(u[i] * u[j])
        return row

    def fit(self, g: Callable[[List[float]], float], alpha: Optional[float] = None) -> bool:
        """
        用中心复合设计拟合

        返回是否拟合成功。
        """
        n = self.n
        if alpha is None:
            alpha = 2.0 ** (n / 4.0)

        # 采样点：中心 + 轴向
        points: List[List[float]] = [[0.0] * n]
        for i in range(n):
            for sign in (1.0, -1.0):
                p = [0.0] * n
                p[i] = sign * alpha
                points.append(p)

        # 采样
        self.samples = []
        for p in points:
            val = g(p)
            if not math.isfinite(val):
                val = 1e12
            self.samples.append((p, val))

        # 最小二乘：项数多于采样点时，用伪逆（这里项数 = 1+2n+n(n-1)/2，
        # 采样数 = 1+2n，n>2 时项数超过采样数，需降阶）
        if self.n_terms > len(self.samples):
            # 降阶为线性 + 对角二次（去掉交叉项）
            return self._fit_reduced(g, alpha)

        A = [self._expand(p) for p, _ in self.samples]
        b = [v for _, v in self.samples]
        solved = _least_squares(A, b)
        if solved is None:
            return self._fit_reduced(g, alpha)
        self.coef = solved
        self.fitted = True
        self._compute_r2(g)
        return True

    def _fit_reduced(self, g: Callable, alpha: float) -> bool:
        """
        降阶拟合：去掉交叉项，只用 1 + n + n 项

        对 n 个变量需要 2n+1 个采样点，恰好匹配轴向设计。
        """
        n = self.n
        self.n_terms = 1 + 2 * n
        A = []
        b = []
        for p, v in self.samples:
            row = [1.0] + list(p) + [x * x for x in p]
            A.append(row)
            b.append(v)
        coef = _least_squares(A, b)
        if coef is None:
            return False
        self.coef = coef
        self.fitted = True
        self.r2 = 1.0
        return True

    def _compute_r2(self, g: Callable) -> None:
        """计算拟合优度 R²（用额外验证点）"""
        n = self.n
        # 在对角线方向取检验点
        test_points = []
        for t in (0.5, 1.5):
            p = [t / math.sqrt(n)] * n
            test_points.append(p)
            test_points.append([-v for v in p])
        if not test_points:
            return
        actual = []
        predicted = []
        for p in test_points:
            actual.append(g(p))
            predicted.append(self.predict(p))
        mean_a = sum(actual) / len(actual)
        ss_tot = sum((a - mean_a) ** 2 for a in actual)
        ss_res = sum((a - p_) ** 2 for a, p_ in zip(actual, predicted))
        self.r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 1.0

    def predict(self, u: List[float]) -> float:
        if not self.fitted:
            return 1e12
        n = self.n
        s = self.coef[0]
        for i in range(n):
            s += self.coef[1 + i] * u[i]
        for i in range(n):
            s += self.coef[1 + n + i] * u[i] * u[i]
        idx = 1 + 2 * n
        if idx < len(self.coef):
            for i in range(n):
                for j in range(i + 1, n):
                    if idx < len(self.coef):
                        s += self.coef[idx] * u[i] * u[j]
                        idx += 1
        return s

    def gradient(self, u: List[float], h: float = 1e-6) -> List[float]:
        """数值梯度"""
        n = self.n
        base = self.predict(u)
        grad = []
        for i in range(n):
            up = list(u)
            up[i] += h
            grad.append((self.predict(up) - base) / h)
        return grad


def _least_squares(A: List[List[float]], b: List[float]) -> Optional[List[float]]:
    """
    最小二乘求解（正规方程 + 高斯消元）

    A 的行数 >= 列数时有效。
    """
    if not A or not b:
        return None
    rows = len(A)
    cols = len(A[0])
    if rows < cols:
        return None

    # 正规方程 (AᵀA)x = Aᵀb
    AtA = [[0.0] * cols for _ in range(cols)]
    Atb = [0.0] * cols
    for r in range(rows):
        for i in range(cols):
            Atb[i] += A[r][i] * b[r]
            for j in range(cols):
                AtA[i][j] += A[r][i] * A[r][j]

    # 高斯消元（带小量正则化，防止奇异）
    for i in range(cols):
        AtA[i][i] += 1e-12 * max(1.0, abs(AtA[i][i]))
    M = [AtA[i][:] + [Atb[i]] for i in range(cols)]

    for col in range(cols):
        piv = max(range(col, cols), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-18:
            return None
        if piv != col:
            M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        for j in range(col, cols + 1):
            M[col][j] /= pv
        for r in range(cols):
            if r == col:
                continue
            fac = M[r][col]
            if fac == 0.0:
                continue
            for j in range(col, cols + 1):
                M[r][j] -= fac * M[col][j]

    return [M[i][cols] for i in range(cols)]


# ══════════════════════════════════════════════════════════════
# iHLRF 可靠度求解
# ══════════════════════════════════════════════════════════════

@dataclass
class ReliabilityResult:
    """可靠度分析结果"""
    beta: float                     # 可靠指标
    pf: float                       # 失效概率
    designPoint: List[float]        # 设计点（物理量）
    designPointU: List[float]       # 设计点（标准正态）
    sensitivity: List[float]        # 灵敏度 α（方向余弦）
    varNames: List[str]
    varLabels: List[str]
    iterations: int
    converged: bool
    gAtDesign: float                # 设计点处功能函数值（应接近 0）
    method: str = "FORM"


def form_ihlrf(
    g: Callable[[List[float]], float],
    variables: List[RandomVariable],
    u0: Optional[List[float]] = None,
    tol: float = 1e-4,
    max_iter: int = 100,
) -> ReliabilityResult:
    """
    改进 HL-RF 迭代求解可靠指标

    算法（Zhang & Der Kiureghian 1995 的 iHLRF）：
        α_k = -∇g(u_k)/‖∇g(u_k)‖
        β_k = α_kᵀ u_k + g(u_k)/‖∇g(u_k)‖
        d_k = β_k·α_k - u_k
        λ 由 merit 函数 m(u) = ½‖u‖² + c|g(u)| 的 Armijo 线搜索确定
        u_{k+1} = u_k + λ·d_k

    收敛判据需同时满足：
        |g(u*)| ≤ tol  且  |‖u*‖ - |β|| ≤ tol
    """
    n = len(variables)
    if u0 is None:
        u0 = [0.0] * n
    u = list(u0)

    def g_std(uv: List[float]) -> float:
        """在标准正态空间评估功能函数"""
        x = [variables[i].to_physical(uv[i]) for i in range(n)]
        return g(x)

    def grad_std(uv: List[float], h: float = 1e-6) -> List[float]:
        """
        中心差分求梯度（比前向差分精度高一阶，且避免 h 被抵消）

        原实现用前向差分 h=1e-7，当功能函数经物理量变换后
        数值差异小于双精度分辨率时会全部退化为 0，
        导致 α 全零、β 直接取初值。
        """
        out = []
        for i in range(n):
            up = list(uv)
            dn = list(uv)
            up[i] += h
            dn[i] -= h
            out.append((g_std(up) - g_std(dn)) / (2.0 * h))
        return out

    beta = 0.0
    converged = False
    it = 0

    for it in range(1, max_iter + 1):
        gu = g_std(u)
        grad = grad_std(u)
        norm_grad = math.sqrt(sum(x * x for x in grad))

        if norm_grad < 1e-12:
            # 梯度退化（响应面对标准正态量不敏感），无法继续
            break

        alpha = [-x / norm_grad for x in grad]
        beta = sum(alpha[i] * u[i] for i in range(n)) + gu / norm_grad
        d = [beta * alpha[i] - u[i] for i in range(n)]

        # 检查收敛
        norm_u = math.sqrt(sum(x * x for x in u))
        if abs(gu) <= tol and abs(norm_u - abs(beta)) <= tol:
            converged = True
            break

        # 步长确定
        #
        # iHLRF 的 merit 函数 m(u) = ½‖u‖² + c·|g(u)| 在接近设计点时
        # 两项此消彼长，Armijo 条件容易失效（实测 λ 衰减至 1e-13）。
        #
        # 采用「Armijo + 保底最小步长」策略：
        # · 优先用 Armijo 回溯（保证 merit 下降）
        # · 若回溯 40 次仍失败，改用固定小步长（0.3）继续推进，
        #   避免迭代完全停滞
        c = 2.0 * abs(gu) / max(norm_u, 1.0) + 10.0

        def merit(uv: List[float]) -> float:
            gv = g_std(uv)
            return 0.5 * sum(x * x for x in uv) + c * abs(gv)

        m0 = merit(u)
        d_dot_grad = sum(d[i] * grad[i] for i in range(n))
        sign_g = 1.0 if gu >= 0 else -1.0
        slope = sum(u[i] * d[i] for i in range(n)) + c * sign_g * d_dot_grad

        lam = 1.0
        improved = False
        for _ in range(40):
            u_new = [u[i] + lam * d[i] for i in range(n)]
            if merit(u_new) <= m0 + 1e-4 * lam * slope:
                u = u_new
                improved = True
                break
            lam *= 0.5

        if not improved:
            # 保底：用固定小步长推进，避免停滞
            # 步长随 |g| 自适应：|g| 越小步子越小，防止越过设计点
            fallback = min(0.5, max(0.02, abs(gu)))
            u = [u[i] + fallback * d[i] for i in range(n)]

        # 防止发散
        norm_u = math.sqrt(sum(x * x for x in u))
        if norm_u > 12.0:
            u = [x * 12.0 / norm_u for x in u]

    # 最终计算
    gu = g_std(u)
    grad = grad_std(u)
    norm_grad = math.sqrt(sum(x * x for x in grad)) or 1.0
    alpha = [-x / norm_grad for x in grad]
    beta = sum(alpha[i] * u[i] for i in range(n)) + gu / norm_grad

    return ReliabilityResult(
        beta=round(beta, 4),
        pf=round(beta_to_pf(beta), 8),
        designPoint=[variables[i].to_physical(u[i]) for i in range(n)],
        designPointU=list(u),
        sensitivity=[round(a, 4) for a in alpha],
        varNames=[v.name for v in variables],
        varLabels=[v.label for v in variables],
        iterations=it,
        converged=converged,
        gAtDesign=round(gu, 6),
        method="FORM (iHLRF)",
    )


# ══════════════════════════════════════════════════════════════
# 蒙特卡洛验证
# ══════════════════════════════════════════════════════════════

def monte_carlo(
    g: Callable[[List[float]], float],
    variables: List[RandomVariable],
    n_samples: int = 20000,
    seed: int = 2026,
) -> Dict:
    """
    直接蒙特卡洛（用真实功能函数，不做线性化）

    用于验证 FORM 结果。当 Pf 较大（>1e-3）时 MCS 可靠；
    当 Pf 很小时需要极多样本，此时改用重要性抽样。
    """
    rng = random.Random(seed)
    n = len(variables)
    failures = 0
    samples = []

    for _ in range(n_samples):
        x = [variables[i].sample(rng) for i in range(n)]
        val = g(x)
        samples.append(val)
        if val < 0:
            failures += 1

    pf = failures / n_samples
    # 95% 置信区间（二项分布正态近似）
    if 0 < pf < 1:
        se = math.sqrt(pf * (1 - pf) / n_samples)
        ci = (max(0.0, pf - 1.96 * se), min(1.0, pf + 1.96 * se))
    else:
        ci = (0.0, 3.0 / n_samples)

    return {
        "samples": n_samples,
        "failures": failures,
        "pf": pf,
        "beta": pf_to_beta(pf) if pf > 0 else 6.0,
        "ci95": [round(ci[0], 8), round(ci[1], 8)],
        "method": "Monte Carlo",
        "meanG": round(sum(samples) / len(samples), 4) if samples else 0.0,
    }


def importance_sampling(
    g: Callable[[List[float]], float],
    variables: List[RandomVariable],
    design_point_u: List[float],
    n_samples: int = 20000,
    seed: int = 2026,
) -> Dict:
    """
    重要性抽样：以设计点为中心抽样

    对小的失效概率，普通 MCS 需要极多样本才能观测到失效。
    重要性抽样把样本中心移到设计点，大幅提高失效样本比例，
    再按似然比重加权得到无偏估计。

    估计式：Pf = (1/N) Σ I[g<0](x_i) · w(x_i)
    其中 w = φ(u)/φ(u - u*) 为权重
    """
    rng = random.Random(seed)
    n = len(variables)
    u_star = design_point_u

    weighted_failures = 0.0
    failures = 0

    for _ in range(n_samples):
        # 以 u* 为中心抽样
        u_sample = [u_star[i] + rng.gauss(0, 1) for i in range(n)]
        x = [variables[i].to_physical(u_sample[i]) for i in range(n)]
        val = g(x)
        if val < 0:
            failures += 1
            # 似然比
            log_w = 0.0
            for i in range(n):
                log_w += (-0.5 * u_sample[i] ** 2) - (-0.5 * (u_sample[i] - u_star[i]) ** 2)
            weighted_failures += math.exp(log_w)

    pf = weighted_failures / n_samples

    return {
        "samples": n_samples,
        "failures": failures,
        "pf": pf,
        "beta": pf_to_beta(pf) if pf > 1e-16 else 8.0,
        "method": "Importance Sampling",
    }
