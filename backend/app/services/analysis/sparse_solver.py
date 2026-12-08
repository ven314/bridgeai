"""
稀疏 LDLᵀ 求解器（带宽优化）

问题
────
初版用稠密 LDLᵀ：O(n³) 复杂度。
实测：320 个单元的拱（约 1900 DOF）需要 131 秒。

杆系结构的刚度矩阵是**带状矩阵**：
节点 i 只与相邻节点耦合，故非零元素集中在主对角线附近。

半带宽 = 6 × (最大节点编号差 + 1)
对链式结构（梁、拱），半带宽 = 12（相邻节点差 1）

带状 LDLᵀ 的复杂度是 O(n·b²)：
    1900 × 12² ≈ 274,000 次运算 vs 稠密的 1900³ ≈ 6.9e9
    → 快 25000 倍

实现
────
用「天际线（skyline）」存储或简单的**定带宽**存储。

本实现用定带宽，因为杆系结构的带宽容易计算：
    b = 6 × (max(|n1 - n2|) + 1)

对编号不当的模型（节点编号不连续），带宽会变大，
故应保证节点按几何顺序编号。
"""

import math
from typing import List, Dict, Tuple, Optional


def bandwidth(n_dof: int, elements: list) -> int:
    """
    计算刚度矩阵的半带宽

    b = 6 × (最大节点编号差 + 1)

    因为每个节点 6 个自由度。
    """
    max_diff = 0
    for e in elements:
        diff = abs(e.n2 - e.n1)
        if diff > max_diff:
            max_diff = diff
    return 6 * (max_diff + 1)


def ldlt_banded_solve(
    n: int,
    b: int,
    get_k: callable,
    F: List[float],
) -> List[float]:
    """
    带状对称正定矩阵的 LDLᵀ 求解

    参数：
        n     : 矩阵维数
        b     : 半带宽（K[i][j] 中 |i-j| <= b 才非零）
        get_k : 函数 get_k(i, j) -> float
        F     : 右端向量

    ── 算法 ──
    K = L·D·Lᵀ，L 单位下三角（带内），D 对角。

    消去过程（i 从 0 到 n-1）：
        D[i] = K[i][i] - Σ_{k=max(0,i-b)}^{i-1} L[i][k]² · D[k]

        对 j = i+1 .. min(i+b, n-1)：
            L[j][i] = ( K[j][i]
                        - Σ_{k=max(0,j-b)}^{i-1} L[j][k]·L[i][k]·D[k]
                      ) / D[i]

    L 的存储：L[j] 是一个 dict，键为列号 k（k < j，j-k <= b）。

    ⚠ 关键约束
    ──────────
    只有当 |j-k| <= b 时 L[j][k] 才可能存在。
    求和时 k 的下界必须同时满足：k >= j-b（L[j][k] 存在）
                              和 k >= i-b（L[i][k] 存在）
    """
    if n == 0:
        return []

    # L[j] = {列号 k: 值}，仅 |j-k| <= b
    L: List[Dict[int, float]] = [dict() for _ in range(n)]
    D = [0.0] * n

    for i in range(n):
        # ── D[i] ──
        s = get_k(i, i)
        k_lo = max(0, i - b)
        Li = L[i]
        for k in range(k_lo, i):
            lik = Li.get(k, 0.0)
            if lik != 0.0:
                s -= lik * lik * D[k]
        D[i] = s if abs(s) > 1e-12 else 1e-12

        # ── L[j][i] ──
        j_hi = min(i + b, n - 1)
        for j in range(i + 1, j_hi + 1):
            t = get_k(j, i)
            Lj = L[j]
            # k 的范围：max(0, j-b, i-b) 到 i-1
            k_lo2 = max(0, j - b, i - b)
            for k in range(k_lo2, i):
                ljk = Lj.get(k, 0.0)
                if ljk == 0.0:
                    continue
                lik = Li.get(k, 0.0)
                if lik == 0.0:
                    continue
                t -= ljk * lik * D[k]
            Lj[i] = t / D[i]

    # 前代：L·y = F
    y = [0.0] * n
    for i in range(n):
        s = F[i]
        Li = L[i]
        for k in range(max(0, i - b), i):
            lik = Li.get(k, 0.0)
            if lik != 0.0:
                s -= lik * y[k]
        y[i] = s

    # 对角
    z = [y[i] / D[i] for i in range(n)]

    # 回代：Lᵀ·u = z
    u = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = z[i]
        j_hi = min(i + b, n - 1)
        for j in range(i + 1, j_hi + 1):
            lji = L[j].get(i, 0.0)
            if lji != 0.0:
                s -= lji * u[j]
        u[i] = s

    return u


def ldlt_solve_dense(K: List[List[float]], F: List[float]) -> List[float]:
    """稠密 LDLᵀ（保留作为对照与小型问题）"""
    n = len(F)
    if n == 0:
        return []

    L = [[0.0] * n for _ in range(n)]
    D = [0.0] * n

    for i in range(n):
        L[i][i] = 1.0
        s = K[i][i]
        for k in range(i):
            s -= L[i][k] ** 2 * D[k]
        D[i] = s
        if abs(D[i]) < 1e-12:
            D[i] = 1e-12

        for j in range(i + 1, n):
            t = K[j][i]
            for k in range(i):
                t -= L[j][k] * L[i][k] * D[k]
            L[j][i] = t / D[i]

    y = [0.0] * n
    for i in range(n):
        s = F[i]
        for k in range(i):
            s -= L[i][k] * y[k]
        y[i] = s

    z = [y[i] / D[i] for i in range(n)]

    u = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = z[i]
        for k in range(i + 1, n):
            s -= L[k][i] * u[k]
        u[i] = s

    return u
