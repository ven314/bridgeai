"""
杆系结构求解器（框架）

功能
────
    ① 节点与单元管理
    ② 整体刚度矩阵组装（含坐标变换）
    ③ 边界条件处理（约束位移）
    ④ 荷载施加（节点力、单元均布荷载）
    ⑤ LDLᵀ 求解
    ⑥ 单元内力恢复（端力法）
    ⑦ 支座反力计算

坐标约定
────────
    整体坐标：x（纵桥向）、y（横桥向）、z（竖向，向上为正）
    每个节点 6 个自由度：[ux, uy, uz, θx, θy, θz]

边界条件
────────
    用「置大数法」还是「消行消列法」？
    本实现用**消行消列法**（精度更高）：
        把受约束的自由度从方程组中移除，
        解完后再回填为 0（或指定位移）。

求解器
──────
    对对称正定矩阵用 LDLᵀ 分解。
    规模：n_dof 通常 < 500，稠密存储足够（内存 < 2MB）。
"""

import math
from typing import List, Tuple, Optional, Dict, Any
from dataclasses import dataclass, field

from app.services.analysis.fem3d import (
    beam_stiffness_3d, beam_consistent_load_3d,
    transformation_matrix, mat_mul, transpose, mat_vec,
)


# ══════════════════════════════════════════════════════════════
# 节点与单元
# ══════════════════════════════════════════════════════════════

@dataclass
class Node:
    """结构节点"""
    x: float
    y: float
    z: float
    # 约束标志（True = 该方向固定）
    fix: List[bool] = field(default_factory=lambda: [False] * 6)
    # 施加的荷载
    load: List[float] = field(default_factory=lambda: [0.0] * 6)
    # 求解后位移
    disp: List[float] = field(default_factory=lambda: [0.0] * 6)


@dataclass
class Element:
    """梁单元"""
    n1: int          # 起始节点索引
    n2: int          # 结束节点索引
    E: float
    A: float
    G: float
    J: float
    Iy: float
    Iz: float
    # 分布荷载（整体坐标）：qx, qy, qz
    q: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    # 参考向量（定义局部 y 轴）
    ref: Tuple[float, float, float] = (0.0, 1.0, 0.0)
    # 结果
    endForces: List[float] = field(default_factory=lambda: [0.0] * 12)


# ══════════════════════════════════════════════════════════════
# LDLᵀ 求解器
# ══════════════════════════════════════════════════════════════

def ldlt_solve(K: List[List[float]], F: List[float]) -> List[float]:
    """
    对称正定矩阵的 LDLᵀ 分解求解

    K = L·D·Lᵀ，其中 L 为单位下三角，D 为对角阵。

    然后：
        L·y = F       （前代）
        D·z = y       （对角）
        Lᵀ·u = z      （回代）

    比通用高斯消元快一倍（利用对称性），且数值稳定。
    """
    n = len(F)
    if n == 0:
        return []

    L = [[0.0] * n for _ in range(n)]
    D = [0.0] * n

    for i in range(n):
        L[i][i] = 1.0

        # D[i] = K[i][i] - Σ(L[i][k]²·D[k])
        s = K[i][i]
        for k in range(i):
            s -= L[i][k] ** 2 * D[k]
        D[i] = s

        if abs(D[i]) < 1e-12:
            D[i] = 1e-12   # 防止除零（病态矩阵）

        # L[j][i] = (K[j][i] - Σ(L[j][k]·L[i][k]·D[k])) / D[i]
        for j in range(i + 1, n):
            t = K[j][i]
            for k in range(i):
                t -= L[j][k] * L[i][k] * D[k]
            L[j][i] = t / D[i]

    # 前代：L·y = F
    y = [0.0] * n
    for i in range(n):
        s = F[i]
        for k in range(i):
            s -= L[i][k] * y[k]
        y[i] = s

    # 对角：D·z = y
    z = [y[i] / D[i] for i in range(n)]

    # 回代：Lᵀ·u = z
    u = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = z[i]
        for k in range(i + 1, n):
            s -= L[k][i] * u[k]
        u[i] = s

    return u


# ══════════════════════════════════════════════════════════════
# 框架模型
# ══════════════════════════════════════════════════════════════

class FrameModel:
    """
    杆系结构有限元模型

    用法：
        m = FrameModel()
        m.add_node(0, 0, 0, fix=[True]*6)
        m.add_node(10, 0, 0)
        m.add_element(0, 1, E, A, G, J, Iy, Iz, q=(0,0,-20))
        m.solve()
        m.get_reactions()
    """

    def __init__(self):
        self.nodes: List[Node] = []
        self.elements: List[Element] = []
        self._solved = False

    # ── 建模 ────────────────────────────────────────────────

    def add_node(self, x: float, y: float, z: float,
                 fix: Optional[List[bool]] = None) -> int:
        """添加节点，返回索引"""
        n = Node(x=x, y=y, z=z)
        if fix:
            n.fix = list(fix)
        self.nodes.append(n)
        return len(self.nodes) - 1

    def add_element(self, n1: int, n2: int, E: float, A: float,
                    G: float, J: float, Iy: float, Iz: float,
                    q: Tuple[float, float, float] = (0.0, 0.0, 0.0),
                    ref: Tuple[float, float, float] = (0.0, 1.0, 0.0),
                    ) -> int:
        """添加单元，返回索引"""
        e = Element(n1=n1, n2=n2, E=E, A=A, G=G, J=J,
                    Iy=Iy, Iz=Iz, q=q, ref=ref)
        self.elements.append(e)
        return len(self.elements) - 1

    def add_node_load(self, node: int, load: List[float]) -> None:
        """施加节点荷载"""
        for i in range(6):
            self.nodes[node].load[i] += load[i]

    # ── 求解 ────────────────────────────────────────────────

    def solve(self) -> Dict[str, Any]:
        """求解，返回摘要"""
        n_node = len(self.nodes)
        n_dof = n_node * 6

        if n_dof == 0:
            return {"error": "空模型"}

        # ① 组装整体刚度矩阵
        K = [[0.0] * n_dof for _ in range(n_dof)]
        F = [0.0] * n_dof

        # 节点荷载
        for i, node in enumerate(self.nodes):
            for d in range(6):
                F[i * 6 + d] += node.load[d]

        # 单元贡献
        for elem in self.elements:
            n1, n2 = self.nodes[elem.n1], self.nodes[elem.n2]
            p1 = (n1.x, n1.y, n1.z)
            p2 = (n2.x, n2.y, n2.z)

            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            dz = p2[2] - p1[2]
            L = math.sqrt(dx*dx + dy*dy + dz*dz)
            if L < 1e-12:
                continue

            # 局部刚度
            kl = beam_stiffness_3d(elem.E, elem.A, elem.G,
                                   elem.J, elem.Iy, elem.Iz, L)

            # 坐标变换
            T = transformation_matrix(p1, p2, elem.ref)

            # 整体刚度：K = Tᵀ·k·T
            kt = mat_mul(transpose(T), mat_mul(kl, T))

            # 分布荷载 → 等效节点力（局部）
            fl = beam_consistent_load_3d(elem.q[0], elem.q[1],
                                         elem.q[2], L)
            ft = mat_vec(T, fl)   # 转换到整体坐标

            # 组装
            dofs = [elem.n1 * 6 + d for d in range(6)] + \
                   [elem.n2 * 6 + d for d in range(6)]

            for a in range(12):
                ia = dofs[a]
                F[ia] += ft[a]
                for b in range(12):
                    K[ia][dofs[b]] += kt[a][b]

        # ② 边界条件（消行消列）
        fixed = []
        for i, node in enumerate(self.nodes):
            for d in range(6):
                if node.fix[d]:
                    fixed.append(i * 6 + d)

        free = [i for i in range(n_dof) if i not in set(fixed)]

        if not free:
            return {"error": "所有自由度均被约束"}

        idx = {dof: k for k, dof in enumerate(free)}
        n_free = len(free)

        Kr = [[0.0] * n_free for _ in range(n_free)]
        Fr = [0.0] * n_free

        for i in free:
            Fr[idx[i]] = F[i]
            for j in free:
                Kr[idx[i]][idx[j]] = K[i][j]

        # ③ 求解
        #
        # 用带状 LDLᵀ（利用刚度矩阵的带状特性）
        #
        # 初版用稠密求解：O(n³)，320 单元（约 1900 DOF）需 131 秒。
        # 带状求解：O(n·b²)，半带宽 b=24，同样问题预计 < 1 秒。
        #
        # 前提：节点按几何顺序编号（相邻节点编号差小）。
        # 若编号混乱，带宽变大，性能下降但仍正确（回退稠密也保证正确）。
        from app.services.analysis.sparse_solver import (
            ldlt_banded_solve, ldlt_solve_dense,
        )

        # 带宽估计：6 × (最大节点编号差 + 1)，再加约束跳过带来的膨胀
        max_node_gap = max((abs(e.n2 - e.n1) for e in self.elements),
                           default=1)
        b_est = min(n_free - 1, 6 * (max_node_gap + 1) + 6)

        def get_kr(i: int, j: int) -> float:
            return Kr[i][j]

        # 先用带状求解；若结果异常（NaN/Inf）则回退稠密
        uf = None
        try:
            uf_try = ldlt_banded_solve(n_free, b_est, get_kr, Fr)
            if all(math.isfinite(v) for v in uf_try):
                uf = uf_try
        except Exception:
            uf = None

        if uf is None:
            uf = ldlt_solve_dense(Kr, Fr)

        u = [0.0] * n_dof
        for i in free:
            u[i] = uf[idx[i]]

        # 回填位移
        for i, node in enumerate(self.nodes):
            node.disp = [u[i * 6 + d] for d in range(6)]

        # ④ 单元内力恢复
        for elem in self.elements:
            n1, n2 = self.nodes[elem.n1], self.nodes[elem.n2]
            p1 = (n1.x, n1.y, n1.z)
            p2 = (n2.x, n2.y, n2.z)
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            dz = p2[2] - p1[2]
            L = math.sqrt(dx*dx + dy*dy + dz*dz)
            if L < 1e-12:
                continue

            kl = beam_stiffness_3d(elem.E, elem.A, elem.G,
                                   elem.J, elem.Iy, elem.Iz, L)
            T = transformation_matrix(p1, p2, elem.ref)

            # 整体位移 → 局部位移
            ue = [u[elem.n1 * 6 + d] for d in range(6)] + \
                 [u[elem.n2 * 6 + d] for d in range(6)]
            ul = mat_vec(T, ue)

            # 端力 = k_local·u_local - f_equivalent
            #
            # ⚠ 符号必须为「减」
            # ────────────────
            # 初版写成 `el[i] + fl[i]`（加），导致所有端力偏差 2·f_eq。
            # 实测简支梁支座反力 100（应 200），
            # 因单侧等效荷载 f_eq = -50，2×50 = 100 恰好是差值。
            #
            # 标准公式：
            #   单元节点力 f = k·u - f_eq
            # 其中 f_eq 为等效节点荷载（与荷载同向）。
            #
            # 物理解释：
            #   k·u   是「维持该变形所需的节点力」
            #   f_eq  是「外荷载等效到节点上的力」
            #   两者相减得到「结构内部传递的节点力」
            fl = beam_consistent_load_3d(elem.q[0], elem.q[1],
                                         elem.q[2], L)
            el = mat_vec(kl, ul)
            elem.endForces = [el[i] - fl[i] for i in range(12)]

        # ⑤ 支座反力
        #
        # 方法：端力法
        #   endForces = k·u - f_eq，已经减去了等效节点荷载，
        #   即为「结构内部传递的节点力」。
        #   节点反力 = -Σ(相连单元端力) + 该节点外荷载
        #
        # 验证（简支梁 4 单元）：每端得 qL/2 = 200 ✓
        reactions_by_node: Dict[int, List[float]] = {}

        for elem in self.elements:
            n1, n2 = self.nodes[elem.n1], self.nodes[elem.n2]
            p1 = (n1.x, n1.y, n1.z)
            p2 = (n2.x, n2.y, n2.z)
            T = transformation_matrix(p1, p2, elem.ref)
            fg = mat_vec(transpose(T), elem.endForces)

            for node_id, offset in ((elem.n1, 0), (elem.n2, 6)):
                if node_id not in reactions_by_node:
                    reactions_by_node[node_id] = [0.0] * 6
                for d in range(6):
                    reactions_by_node[node_id][d] -= fg[offset + d]

        # 节点外荷载
        for i, node in enumerate(self.nodes):
            if i in reactions_by_node:
                for d in range(6):
                    reactions_by_node[i][d] += node.load[d]

        reactions = []
        for i, node in enumerate(self.nodes):
            if not any(node.fix):
                continue
            r_all = reactions_by_node.get(i, [0.0] * 6)
            r = [r_all[d] if node.fix[d] else 0.0 for d in range(6)]
            reactions.append({"node": i, "reaction": r})

        self._solved = True

        # 最大位移
        max_disp = 0.0
        max_disp_node = -1
        for i, node in enumerate(self.nodes):
            mag = math.sqrt(node.disp[0]**2 + node.disp[1]**2 +
                            node.disp[2]**2)
            if mag > max_disp:
                max_disp = mag
                max_disp_node = i

        return {
            "nNode": n_node,
            "nDof": n_dof,
            "nFree": n_free,
            "nFixed": len(fixed),
            "maxDisplacement": round(max_disp, 6),
            "maxDisplacementNode": max_disp_node,
            "reactions": reactions,
        }

    # ── 结果提取 ────────────────────────────────────────────

    def node_displacement(self, node: int) -> List[float]:
        return self.nodes[node].disp if self._solved else [0.0] * 6

    def element_end_forces(self, elem: int) -> List[float]:
        """
        单元端力（局部坐标）

        返回 12 个分量：
            [N1, Vy1, Vz1, T1, My1, Mz1, N2, Vy2, Vz2, T2, My2, Mz2]

        约定：拉为正。
        """
        return self.elements[elem].endForces if self._solved else [0.0] * 12

    def element_axial(self, elem: int) -> float:
        """
        单元轴力（**拉为正**）

        端力约定
        ────────
        endForces 是「节点对单元的作用力」（局部坐标）。
        对受拉杆：
            · 左端节点把单元向右拉 → N1 为负（指向 -x）
            · 右端节点把单元向左拉 → N2 为正（指向 -x）
        故受拉时 N1 < 0，取 -N1 得到轴力正值。

        对受压杆：N1 > 0，取 -N1 为负值，表示压力。

        这里统一返回 -N1，即「拉为正」的轴力。
        """
        f = self.element_end_forces(elem)
        return -f[0]

    def element_moment_y(self, elem: int) -> Tuple[float, float]:
        """单元绕 y 轴的端弯矩（My1, My2）"""
        f = self.element_end_forces(elem)
        return f[4], f[10]

    def element_moment_z(self, elem: int) -> Tuple[float, float]:
        """单元绕 z 轴的端弯矩（Mz1, Mz2）"""
        f = self.element_end_forces(elem)
        return f[5], f[11]

    def element_shear_z(self, elem: int) -> Tuple[float, float]:
        """单元竖向剪力（Vz1, Vz2）"""
        f = self.element_end_forces(elem)
        return f[2], f[8]

    def summary(self) -> Dict[str, Any]:
        """结构内力摘要"""
        if not self._solved:
            return {"error": "未求解"}

        moments = []
        axials = []
        shears = []

        for i, elem in enumerate(self.elements):
            my1, my2 = self.element_moment_y(i)
            mz1, mz2 = self.element_moment_z(i)
            moments.extend([abs(my1), abs(my2), abs(mz1), abs(mz2)])
            axials.append(self.element_axial(i))
            vz1, vz2 = self.element_shear_z(i)
            shears.extend([abs(vz1), abs(vz2)])

        return {
            "maxMoment": round(max(moments) if moments else 0.0, 1),
            "maxAxial": round(max(abs(a) for a in axials) if axials else 0.0, 1),
            "maxShear": round(max(shears) if shears else 0.0, 1),
            "nElement": len(self.elements),
        }
