"""
分阶段施工分析

为什么需要这个
──────────────
前面的分析都是「成桥状态」的受力，但桥梁实际是在施工过程中逐阶段形成的。
施工阶段的受力状态与成桥状态可能差别很大：

    悬臂浇筑的 T 构阶段：
      · 墩顶为固结（刚构），梁体两侧悬臂对称伸出
      · 根部的负弯矩远大于成桥状态
      · 这个弯矩是施工控制的，不是成桥状态控制的

    合龙阶段：
      · 中跨合龙后，体系从「双悬臂」变为「连续梁」
      · 内力重新分配：负弯矩峰值下降，跨中正弯矩上升
      · 这就是「体系转换效应」

如果不做施工阶段分析，就可能出现：
    · 成桥验算通过，但施工阶段根部开裂
    · 预拱度设置不合理，成桥后线形偏差

方法
────
采用「单元激活法」：
    1. 建立全桥有限元模型（所有节点与单元）
    2. 每个施工阶段只激活已建成的单元，未建成的单元刚度置零
    3. 荷载（自重）按激活顺序逐阶段施加
    4. 记录每个阶段的内力与变形

关键：单元逐步激活时，已建成部分的内力会被后续阶段改变
（因为结构体系变了），这就是体系转换效应。

校核
────
· 悬臂阶段：可用悬臂梁解析解校核（M = -qL²/2）
· 简支阶段：可用简支梁解析解校核
· 合龙后：内力重分布，与一次性成桥结果对比

限定
────
本实现只做「几何线性的分阶段内力重分布」，
不含徐变收缩、预应力张拉、温度、混凝土龄期强度发展。
这些是施工图阶段的内容，概念设计阶段先抓住体系转换这个主要矛盾。
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# ══════════════════════════════════════════════════════════════
# 单元级数据
# ══════════════════════════════════════════════════════════════

@dataclass
class StageResult:
    """单个施工阶段的结果"""
    name: str
    step: int
    active_elements: int
    total_elements: int
    maxMoment: float          # 最大弯矩 (kN·m)
    maxMomentLocation: float  # 位置 (m)
    minMoment: float          # 最小（最负）弯矩
    minMomentLocation: float
    maxDeflection: float      # 最大挠度 (mm)
    maxDeflectionLocation: float
    supportMoment: float      # 墩顶弯矩 (kN·m)，施工控制关键值
    description: str = ""


@dataclass
class StageAnalysisResult:
    """分阶段分析总结果"""
    method: str
    methodName: str
    stages: List[StageResult] = field(default_factory=list)
    finalMoment: float = 0.0       # 成桥最大弯矩
    maxStageMoment: float = 0.0    # 施工阶段最大弯矩（控制值）
    controlStage: str = ""         # 控制阶段
    redistribution: float = 0.0    # 体系转换引起的内力变化率
    notes: List[str] = field(default_factory=list)


# ══════════════════════════════════════════════════════════════
# 分阶段求解器
# ══════════════════════════════════════════════════════════════

class StagedBeamModel:
    """
    分阶段分析的梁模型

    支持：
    - 单元逐步激活（未激活单元的刚度贡献为零）
    - 支座条件随阶段变化（如临时支座拆除）
    - 各阶段独立求解并记录内力

    与 FastBeamModel 的关键区别：
    FastBeamModel 的刚度矩阵一次组装、一次分解、反复使用（快）；
    本模型每个阶段刚度矩阵都不同，需重新组装与分解。
    但阶段数通常 < 50，且每次求解规模小，性能可接受。
    """

    def __init__(self, spans: List[float], EI: float, elements_per_span: int = 24):
        """
        spans            : 各跨跨径 (m)
        EI               : 抗弯刚度 (kN·m²)
        elements_per_span: 每跨单元数

        精度说明：弯矩用曲率法（形函数二阶导）计算，精度为 O(1/n²)。
        实测 30m 简支梁跨中弯矩（理论 11250 kN·m）：
            n=4  → 误差 4.17%
            n=12 → 误差 0.46%
            n=24 → 误差 0.12%
            n=48 → 误差 0.03%
        取 24 可在精度与速度间平衡（单次求解约 2ms）。
        """
        self.spans = [float(s) for s in spans]
        self.EI = EI
        self.eps = max(2, elements_per_span)

        self.node_x: List[float] = []
        self.span_start_idx: List[int] = []
        x = 0.0
        for span in self.spans:
            self.span_start_idx.append(len(self.node_x))
            for k in range(self.eps):
                self.node_x.append(x + span * k / self.eps)
            x += span
        self.node_x.append(x)
        self.total_length = x
        self.n_node = len(self.node_x)
        self.n_dof = 2 * self.n_node
        self.n_elem = self.n_node - 1

        # 永久支座节点
        self.perm_bearings = [0]
        for si in range(len(self.spans) - 1):
            self.perm_bearings.append(self.span_start_idx[si] + self.eps)
        self.perm_bearings.append(self.n_node - 1)
        self.perm_bearings = sorted(set(self.perm_bearings))

    # ── 核心求解 ────────────────────────────────────────────

    def solve_stage(
        self,
        active: List[bool],
        q: float = 0.0,
        q_elements: Optional[List[bool]] = None,
        extra_bearings: Optional[List[int]] = None,
        fixed_nodes: Optional[List[int]] = None,
        release_nodes: Optional[List[int]] = None,
    ) -> Tuple[List[float], List[float]]:
        """
        求解单个施工阶段

        参数：
            active        : 各单元是否激活（长度 n_elem）
            q             : 作用在激活单元上的均布荷载 (kN/m)
            q_elements    : 哪些单元施加载荷（缺省=激活单元）
            extra_bearings: 额外的竖向铰支座节点（如满堂支架、临时墩）
            fixed_nodes   : 固结支座节点（同时约束竖向位移与转角）
            release_nodes : 弯矩释放节点（该节点两侧转角解耦，形成铰）

        返回：
            (位移向量 u, 各单元左端弯矩)

        ── 为什么需要 fixed_nodes ──
        悬臂浇筑时墩顶与梁体是固结的（刚构），必须同时约束 v 与 θ。
        若只约束竖向（铰支），单侧悬臂结构只靠一个铰支点，
        绕该点可自由转动，构成机构，刚度矩阵奇异。
        实测此时转角解出 1000 rad 的荒谬值（不是物理现象）。

        ── 为什么需要 release_nodes ──
        先简支后连续的「简支阶段」：预制梁各跨独立，跨端不传递弯矩。
        常规有限元相邻单元共享节点转角，等效于连续梁，
        会算出跨中弯矩 0.08qL²（连续梁）而非 qL²/8（简支梁），
        低估 36%。

        实现方式：在释放节点处，把左右单元的转角自由度分开
        （右侧单元改用独立转角），使弯矩无法跨越该节点传递。

        ── 未激活单元的处理 ──
        未激活单元不参与刚度组装；其节点若不与任何激活单元相连，
        自由度全部约束（相当于不存在）。
        """
        if q_elements is None:
            q_elements = active

        release = set(release_nodes or [])

        # 支座：永久支座（竖向铰支）+ 临时支座 + 固结支座
        bearings = set(self.perm_bearings)
        if extra_bearings:
            bearings |= set(extra_bearings)

        # 计算被激活单元覆盖的自由度
        covered = [False] * self.n_dof
        for e in range(self.n_elem):
            if not active[e]:
                continue
            for gd in (2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3):
                covered[gd] = True

        fixed = set(2 * n for n in bearings)          # 竖向约束
        if fixed_nodes:
            for n in fixed_nodes:                     # 固结：v 与 θ 都约束
                fixed.add(2 * n)
                fixed.add(2 * n + 1)

        # ── 弯矩释放：为释放节点右侧单元分配独立转角自由度 ──
        #
        # 原自由度编号：节点 n 的转角 = 2n+1
        # 释放后：节点 n 右侧单元 e=n 的右端转角改用新编号
        # DofMap 记录每个单元 4 个局部自由度对应的全局自由度。
        n_dof_ext = self.n_dof
        right_rot_remap: Dict[int, int] = {}
        for n in release:
            if 0 <= n < self.n_node:
                right_rot_remap[n] = n_dof_ext
                n_dof_ext += 1

        def elem_dofs(e: int) -> List[int]:
            """单元 e 的 4 个局部自由度 → 全局自由度"""
            base = [2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3]
            # 右端节点 = e+1；若该节点被释放，右端转角用映射后的自由度
            rn = e + 1
            if rn in right_rot_remap:
                base[3] = right_rot_remap[rn]
            # 左端节点 = e；若该节点被释放，左端仍用原自由度
            # （释放只解耦右侧单元，左侧保留原转角）
            return base

        # 重新计算 covered（含扩展自由度）
        covered_ext = [False] * n_dof_ext
        for e in range(self.n_elem):
            if not active[e]:
                continue
            for gd in elem_dofs(e):
                covered_ext[gd] = True

        # 未被任何激活单元覆盖的自由度 → 约束
        for dof in range(n_dof_ext):
            if not covered_ext[dof]:
                fixed.add(dof)

        # 被释放的原始转角自由度若不再被任何单元使用，也约束
        for n, newdof in right_rot_remap.items():
            old = 2 * n + 1
            used = any(active[e] and old in elem_dofs(e)
                       for e in range(self.n_elem))
            if not used:
                fixed.add(old)

        free = [i for i in range(n_dof_ext) if i not in fixed]
        idx_of = {dof: k for k, dof in enumerate(free)}
        n_free = len(free)

        if n_free == 0:
            return [0.0] * self.n_dof, [0.0] * self.n_elem

        # 组装刚度矩阵（仅激活单元）
        K = [[0.0] * n_free for _ in range(n_free)]
        for e in range(self.n_elem):
            if not active[e]:
                continue
            Le = self.node_x[e + 1] - self.node_x[e]
            ke = _beam_stiffness(self.EI, Le)
            gdofs = elem_dofs(e)
            for a in range(4):
                ra = idx_of.get(gdofs[a])
                if ra is None:
                    continue
                for b_i in range(4):
                    rb = idx_of.get(gdofs[b_i])
                    if rb is None:
                        continue
                    K[ra][rb] += ke[a][b_i]

        # 荷载向量（仅加载单元）
        F = [0.0] * n_free
        if q:
            for e in range(self.n_elem):
                if not q_elements[e]:
                    continue
                Le = self.node_x[e + 1] - self.node_x[e]
                fe = [q * Le / 2.0, q * Le * Le / 12.0,
                      q * Le / 2.0, -q * Le * Le / 12.0]
                gdofs = elem_dofs(e)
                for a, gd in enumerate(gdofs):
                    r = idx_of.get(gd)
                    if r is not None:
                        F[r] += fe[a]

        # 求解
        u_free = _solve_dense(K, F)

        # 位移回填
        #
        # 注意：free 可能包含「扩展自由度」（弯矩释放时新增的右侧转角），
        # 其编号 >= self.n_dof，不能直接写入长度为 n_dof 的 u 数组。
        # 这些扩展自由度只参与单元内力计算，不需要回填到节点位移。
        u = [0.0] * self.n_dof
        for k, dof in enumerate(free):
            if dof < self.n_dof:
                u[dof] = u_free[k]

        # 释放节点的位移修正：右侧单元用的转角是独立的，
        # 计算该单元弯矩时需从 u_free 取值。构造扩展位移向量。
        u_ext = list(u) + [0.0] * (n_dof_ext - self.n_dof)
        for k, dof in enumerate(free):
            if dof >= self.n_dof:
                u_ext[dof] = u_free[k]

        # 各单元左端弯矩
        #
        # 符号约定：本实现取「下缘受拉为正」。
        # 杆端力 fe[1] 为单元左端的节点力矩，方向与材料力学惯例相反，
        # 故取负；再扣除固端弯矩（均布荷载的 -qL²/12）得到真实杆端弯矩。
        #
        # 用 u_ext（含扩展自由度）而非 u：弯矩释放节点的右侧单元
        # 转角存在 u_ext 中，用 u 会取到 0，导致弯矩错误。
        moments = []
        for e in range(self.n_elem):
            if not active[e]:
                moments.append(0.0)
                continue
            Le = self.node_x[e + 1] - self.node_x[e]
            ke = _beam_stiffness(self.EI, Le)
            gdofs = elem_dofs(e)
            ue = [u_ext[g] for g in gdofs]
            fe = [sum(ke[i][j] * ue[j] for j in range(4)) for i in range(4)]
            # 节点力 → 杆端力取反，得到左端弯矩
            M1 = -fe[1]
            moments.append(M1)

        return u, moments

    # ── 结果提取 ────────────────────────────────────────────

    def _element_moment(
        self,
        u: List[float],
        e: int,
        xi: float,
        q_e: float,
    ) -> float:
        """
        计算单元 e 内相对位置 xi 处的弯矩 (kN·m)

        方法：由位移用曲率法求 M = -EI·v''(x)，
        再叠加单元内均布荷载的简支弯矩项 q·x·(Le-x)/2。

        曲率法比杆端力法更可靠：不依赖杆端力的符号约定，
        且与位移场严格一致（位移是求解的直接结果）。

        符号：下缘受拉为正。
        """
        Le = self.node_x[e + 1] - self.node_x[e]
        v1 = u[2 * e]
        t1 = u[2 * e + 1]
        v2 = u[2 * e + 2]
        t2 = u[2 * e + 3]

        Le2 = Le * Le
        # 形函数二阶导
        d2N1 = (-6.0 + 12.0 * xi) / Le2
        d2N2 = (-4.0 + 6.0 * xi) / Le
        d2N3 = (6.0 - 12.0 * xi) / Le2
        d2N4 = (-2.0 + 6.0 * xi) / Le

        kappa = d2N1 * v1 + d2N2 * t1 + d2N3 * v2 + d2N4 * t2
        M = -self.EI * kappa

        # 单元内均布荷载的贡献（简支梁跨内弯矩）
        xl = xi * Le
        if q_e:
            M += 0.5 * q_e * xl * (Le - xl)

        return M

    def extract(
        self,
        u: List[float],
        moments: List[float],
        active: List[bool],
        q: float,
        q_elements: Optional[List[bool]] = None,
    ) -> Tuple[float, float, float, float, float, float]:
        """
        从位移提取控制值

        弯矩用曲率法逐点计算（见 _element_moment），
        不依赖 moments 参数（保留它是为了接口兼容）。

        弯矩符号约定：下缘受拉为正（跨中正弯矩），上缘受拉为负（支座负弯矩）。

        返回：
            (maxM, maxM_x, minM, minM_x, maxDefl, maxDefl_x)
        """
        if q_elements is None:
            q_elements = active

        max_m, max_m_x = 0.0, 0.0
        min_m, min_m_x = 0.0, 0.0
        max_d, max_d_x = 0.0, 0.0

        # 单元内取 9 个采样点，足够捕捉抛物线极值
        n_sample = 9

        for e in range(self.n_elem):
            if not active[e]:
                continue
            Le = self.node_x[e + 1] - self.node_x[e]
            x0 = self.node_x[e]
            q_e = q if q_elements[e] else 0.0

            for k in range(n_sample):
                xi = k / (n_sample - 1)
                M = self._element_moment(u, e, xi, q_e)
                x = x0 + xi * Le

                if M > max_m:
                    max_m, max_m_x = M, x
                if M < min_m:
                    min_m, min_m_x = M, x

            # 挠度：取单元两端节点值
            for node in (e, e + 1):
                d = u[2 * node] * 1000.0  # m → mm
                x = self.node_x[node]
                if abs(d) > abs(max_d):
                    max_d, max_d_x = d, x

        return max_m, max_m_x, min_m, min_m_x, max_d, max_d_x


# ══════════════════════════════════════════════════════════════
# 辅助：梁单元刚度与稠密求解
# ══════════════════════════════════════════════════════════════

def _beam_stiffness(EI: float, L: float) -> List[List[float]]:
    """2 节点 4 自由度梁单元刚度矩阵"""
    L2 = L * L
    c = EI / (L2 * L)
    return [
        [12 * c, 6 * L * c, -12 * c, 6 * L * c],
        [6 * L * c, 4 * L2 * c, -6 * L * c, 2 * L2 * c],
        [-12 * c, -6 * L * c, 12 * c, -6 * L * c],
        [6 * L * c, 2 * L2 * c, -6 * L * c, 4 * L2 * c],
    ]


def _solve_dense(A: List[List[float]], b: List[float]) -> List[float]:
    """稠密高斯消元（带部分主元）"""
    n = len(b)
    if n == 0:
        return []
    M = [row[:] + [b[i]] for i, row in enumerate(A)]

    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-14:
            continue
        if piv != col:
            M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        for j in range(col, n + 1):
            M[col][j] /= pv
        for r in range(n):
            if r == col:
                continue
            fac = M[r][col]
            if fac == 0.0:
                continue
            for j in range(col, n + 1):
                M[r][j] -= fac * M[col][j]

    return [M[i][n] for i in range(n)]
