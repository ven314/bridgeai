"""
三维梁单元有限元求解器

为什么需要它
────────────
之前各桥型都用「特例公式」：
    · 简支梁：M = qL²/8
    · 拱桥：三铰拱公式 M = M_梁 - H·y
    · 刚构：温度力公式 H = 12EIΔ/h³
    · 斜拉/悬索：只能警告"模型不适用"

这种方式的根本问题：**每加一种结构就要一套假设**，无法通用。
且当结构复杂到没有闭式解时（如多跨刚构的空间作用），无解可套。

真正的解法是用**杆系有限元**：
    把结构离散成梁单元，组装整体刚度矩阵，解 K·u = F，
    再由位移反算内力。这对所有杆系结构都适用。

本模块实现
──────────
    ① 三维梁单元刚度矩阵（12×12 DOF）
    ② 坐标变换（局部 → 整体）
    ③ 框架组装与约束处理
    ④ LDLᵀ 稀疏求解
    ⑤ 单元内力恢复（端力法）

验证策略
────────
    与闭式解严格对照：
        · 简支梁跨中挠度 5qL⁴/(384EI)
        · 简支梁跨中弯矩 qL²/8
        · 悬臂梁端部挠度 PL³/(3EI)
        · 门式刚架（可用转角位移法手算）

规范依据
────────
    刚度矩阵为标准 Euler-Bernoulli 梁单元（含轴向、弯曲、扭转、剪切）。
    未含剪切变形修正（Timoshenko），对细长梁足够。
    对深梁应改用 Timoshenko 单元。
"""

import math
from typing import List, Tuple, Optional, Dict, Any
from dataclasses import dataclass, field


# ══════════════════════════════════════════════════════════════
# 三维梁单元刚度矩阵
# ══════════════════════════════════════════════════════════════
#
# 局部坐标系下，单元的 12 个自由度：
#   [u1, v1, w1, θx1, θy1, θz1, u2, v2, w2, θx2, θy2, θz2]
#
#   u : 轴向（x）
#   v : 横向（y）
#   w : 竖向（z）
#   θx: 扭转
#   θy: 绕 y 轴弯曲（对应 w）
#   θz: 绕 z 轴弯曲（对应 v）
#
# 刚度矩阵分块：
#   轴向：EA/L
#   扭转：GJ/L
#   弯曲（xy 平面，对应 v-θz）：EIz
#   弯曲（xz 平面，对应 w-θy）：EIy

def beam_stiffness_3d(
    E: float,      # 弹性模量 kPa
    A: float,      # 截面积 m²
    G: float,      # 剪切模量 kPa
    J: float,      # 扭转常数 m⁴
    Iy: float,     # 绕 y 轴惯性矩 m⁴
    Iz: float,     # 绕 z 轴惯性矩 m⁴
    L: float,      # 单元长度 m
) -> List[List[float]]:
    """
    三维梁单元刚度矩阵（12×12）

    局部坐标系：x 沿杆轴，y/z 为截面主轴。

    矩阵对称，直接构造完整 12×12。
    """
    if L <= 0:
        L = 1e-6

    k = [[0.0] * 12 for _ in range(12)]

    # ── 轴向刚度 ──
    ea = E * A / L
    k[0][0] = ea
    k[0][6] = -ea
    k[6][0] = -ea
    k[6][6] = ea

    # ── 扭转刚度 ──
    gj = G * J / L
    k[3][3] = gj
    k[3][9] = -gj
    k[9][3] = -gj
    k[9][9] = gj

    # ── xy 平面弯曲（v, θz），惯性矩 Iz ──
    #
    # 自由度索引：v1=1, θz1=5, v2=7, θz2=11
    c = E * Iz / L ** 3
    k[1][1] += 12 * c
    k[1][5] += 6 * L * c
    k[1][7] += -12 * c
    k[1][11] += 6 * L * c

    k[5][1] += 6 * L * c
    k[5][5] += 4 * L * L * c
    k[5][7] += -6 * L * c
    k[5][11] += 2 * L * L * c

    k[7][1] += -12 * c
    k[7][5] += -6 * L * c
    k[7][7] += 12 * c
    k[7][11] += -6 * L * c

    k[11][1] += 6 * L * c
    k[11][5] += 2 * L * L * c
    k[11][7] += -6 * L * c
    k[11][11] += 4 * L * L * c

    # ── xz 平面弯曲（w, θy），惯性矩 Iy ──
    #
    # 注意 θy 与 w 的关系符号相反（右手系）
    # 自由度索引：w1=2, θy1=4, w2=8, θy2=10
    c2 = E * Iy / L ** 3
    k[2][2] += 12 * c2
    k[2][4] += -6 * L * c2
    k[2][8] += -12 * c2
    k[2][10] += -6 * L * c2

    k[4][2] += -6 * L * c2
    k[4][4] += 4 * L * L * c2
    k[4][8] += 6 * L * c2
    k[4][10] += 2 * L * L * c2

    k[8][2] += -12 * c2
    k[8][4] += 6 * L * c2
    k[8][8] += 12 * c2
    k[8][10] += 6 * L * c2

    k[10][2] += -6 * L * c2
    k[10][4] += 2 * L * L * c2
    k[10][8] += 6 * L * c2
    k[10][10] += 4 * L * L * c2

    return k


def beam_consistent_load_3d(
    qx: float, qy: float, qz: float, L: float,
) -> List[float]:
    """
    均布荷载的等效节点荷载（12 维）

    参数：
        qx : 轴向均布荷载 kN/m
        qy : 横向（y）均布荷载 kN/m
        qz : 竖向（z）均布荷载 kN/m
        L  : 单元长度

    竖向（qz）等效荷载（标准固端力取负）：
        Fz1 = -qz·L/2
        My1 =  qz·L²/12
        Fz2 = -qz·L/2
        My2 = -qz·L²/12

    横向（qy）：
        Fy1 = -qy·L/2
        Mz1 = -qy·L²/12
        Fy2 = -qy·L/2
        Mz2 =  qy·L²/12

    轴向（qx）：
        Fx1 = -qx·L/2
        Fx2 = -qx·L/2
    """
    f = [0.0] * 12

    # 轴向
    f[0] = -qx * L / 2.0
    f[6] = -qx * L / 2.0

    # 横向 y（v, θz）
    f[1] = -qy * L / 2.0
    f[5] = -qy * L * L / 12.0
    f[7] = -qy * L / 2.0
    f[11] = qy * L * L / 12.0

    # 竖向 z（w, θy）
    f[2] = -qz * L / 2.0
    f[4] = qz * L * L / 12.0
    f[8] = -qz * L / 2.0
    f[10] = -qz * L * L / 12.0

    return f


# ══════════════════════════════════════════════════════════════
# 坐标变换
# ══════════════════════════════════════════════════════════════

def transformation_matrix(
    p1: Tuple[float, float, float],
    p2: Tuple[float, float, float],
    ref_vector: Tuple[float, float, float] = (0.0, 1.0, 0.0),
) -> List[List[float]]:
    """
    三维梁单元的坐标变换矩阵（12×12）

    由单元的两个端点和「参考向量」（定义局部 y 轴方向）确定局部坐标系。

    局部 x 轴：沿杆轴 p1 → p2
    局部 y 轴：由参考向量投影得到（垂直于 x）
    局部 z 轴：x × y

    返回 12×12 块对角矩阵（4 个 3×3 旋转块）。
    """
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    dz = p2[2] - p1[2]
    L = math.sqrt(dx * dx + dy * dy + dz * dz)

    if L < 1e-12:
        L = 1e-12

    # 局部 x 轴
    ex = (dx / L, dy / L, dz / L)

    # 参考向量投影到垂直 x 的平面，得到局部 y 轴
    rx, ry, rz = ref_vector
    dot = rx * ex[0] + ry * ex[1] + rz * ex[2]
    vy = (rx - dot * ex[0], ry - dot * ex[1], rz - dot * ex[2])
    vn = math.sqrt(vy[0] ** 2 + vy[1] ** 2 + vy[2] ** 2)

    if vn < 1e-9:
        # 参考向量与杆轴平行，改用另一个方向
        alt = (1.0, 0.0, 0.0) if abs(ex[0]) < 0.9 else (0.0, 0.0, 1.0)
        dot2 = alt[0] * ex[0] + alt[1] * ex[1] + alt[2] * ex[2]
        vy = (alt[0] - dot2 * ex[0], alt[1] - dot2 * ex[1],
              alt[2] - dot2 * ex[2])
        vn = math.sqrt(vy[0] ** 2 + vy[1] ** 2 + vy[2] ** 2)

    ey = (vy[0] / vn, vy[1] / vn, vy[2] / vn)

    # 局部 z 轴 = x × y
    ez = (
        ex[1] * ey[2] - ex[2] * ey[1],
        ex[2] * ey[0] - ex[0] * ey[2],
        ex[0] * ey[1] - ex[1] * ey[0],
    )

    # 3×3 旋转矩阵（行向量为局部坐标轴在整体坐标下的分量）
    R = [
        [ex[0], ex[1], ex[2]],
        [ey[0], ey[1], ey[2]],
        [ez[0], ez[1], ez[2]],
    ]

    # 扩展到 12×12（4 个块）
    T = [[0.0] * 12 for _ in range(12)]
    for blk in range(4):
        for i in range(3):
            for j in range(3):
                T[blk * 3 + i][blk * 3 + j] = R[i][j]

    return T


def mat_mul(A: List[List[float]], B: List[List[float]]) -> List[List[float]]:
    """矩阵乘"""
    n = len(A)
    m = len(B[0])
    p = len(B)
    out = [[0.0] * m for _ in range(n)]
    for i in range(n):
        Ai = A[i]
        oi = out[i]
        for k in range(p):
            a = Ai[k]
            if a == 0.0:
                continue
            Bk = B[k]
            for j in range(m):
                oi[j] += a * Bk[j]
    return out


def transpose(A: List[List[float]]) -> List[List[float]]:
    return [list(r) for r in zip(*A)]


def mat_vec(A: List[List[float]], v: List[float]) -> List[float]:
    return [sum(a * b for a, b in zip(row, v)) for row in A]
