"""
荷载横向分布系数

为什么需要这个
──────────────
前面用影响线算出的是「整座桥的活载总效应」。但多梁式桥是由若干片
主梁并排组成的，每片梁实际分担的份额并不相同：

    · 偏心加载时，靠外侧的梁分担得多
    · 梁间距、横隔板刚度、桥宽/跨径比都影响分配

不做横向分布，就无法知道单片梁的内力，也就无法按单梁配筋。
这是中小跨径梁桥设计的核心环节，也是此前模型缺失的一块。

本模块实现三种方法
──────────────────
1. 杠杆原理法（Lever Rule）
   适用于支点截面、铰接板梁。假定桥面板在支座处铰接，
   按静力平衡求分配。最简单的几何法。

2. 偏心压力法（刚性横梁法）
   适用于宽跨比 B/L ≤ 0.5、横隔板刚度较大的桥。
   假定横截面在荷载下保持平面（刚体转动）：

       η_i = 1/n ± e·a_i / Σa_j²

   n    梁数
   e    荷载偏心距
   a_i  第 i 片梁至桥中心线的距离

3. 刚接板梁法
   考虑横隔板刚度有限时的修正，退化为偏心压力法的改进。

规范依据
────────
· JTG D60-2015 §4.3.1（车辆荷载横向布置）
· 《公路桥梁设计手册》桥梁横向分布系数计算
· 姚玲森《桥梁工程》第 2 篇
"""

import math
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class TransverseDistribution:
    """横向分布系数计算结果"""
    method: str
    girderCount: int
    spacing: float
    coefficients: List[float]       # 各片梁的分布系数
    maxCoefficient: float           # 最大系数（用于设计）
    maxGirderIndex: int             # 控制梁编号
    note: str


def _girder_positions(n: int, spacing: float) -> List[float]:
    """
    各片梁相对桥中心线的位置

    对称布置，中心线为 0。
    n 为奇数时有一片梁在中心线上；偶数时对称分布于两侧。
    """
    total = (n - 1) * spacing
    return [-total / 2.0 + i * spacing for i in range(n)]


def lever_method(n: int, spacing: float, load_offset: float = 0.0,
                 n_lane: int = 1) -> TransverseDistribution:
    """
    杠杆原理法

    原理：把桥面板视为铰接于各梁顶的简支板。当车辆荷载作用在
    某一片梁附近时，一部分轮载直接由该梁承担，另一部分通过桥面板
    按简支板支反力关系传给相邻梁。

    对作用在第 i 片梁与第 i+1 片梁之间、距第 i 片梁 a 处的单位荷载：
        第 i 片梁分配  R_i  = (d - a) / d
        第 i+1 片梁分配 R_{i+1} = a / d
        其余梁均不参与

    设计时取「某片梁在所有车道布置下可能得到的最大分配」：

        η_i = max over 车道位置 Σ 轮载 × 分配

    本实现按最不利车道布置计算：把 N 个车道的轮载尽量布置在
    使第 i 片梁分配最大的位置。

    参数：
        n_lane: 车道数（每个车道 2 个轮，横向间距 1.8m）

    结果比偏心压力法偏大（保守），符合规范对该方法的定位。
    """
    pos = _girder_positions(n, spacing)
    wheel_spacing = 1.8      # 同一车辆两轮横向间距 (m)
    lane_width = 3.5         # 标准车道宽 (m)
    n_lane = max(1, n_lane)

    def share_to_girder(x: float, i: int) -> float:
        """
        单位轮载作用在绝对位置 x 时，第 i 片梁分得的份额

        按桥面板简支假定：落在相邻两梁间时线性插值；
        落在外侧悬臂时全部由边梁承担。
        """
        # 落在梁间
        for j in range(n - 1):
            if pos[j] <= x <= pos[j + 1]:
                d = pos[j + 1] - pos[j]
                a = x - pos[j]
                if j == i:
                    return (d - a) / d
                if j + 1 == i:
                    return a / d
                return 0.0
        # 外侧悬臂
        if x < pos[0]:
            return 1.0 if i == 0 else 0.0
        if x > pos[-1]:
            return 1.0 if i == n - 1 else 0.0
        return 0.0

    def lane_effect(i: int, start: float) -> float:
        """第 i 片梁在「车道起始于 start」时的分配（单车道总重记为 1）"""
        total = 0.0
        for w in range(2):
            x = start + w * wheel_spacing
            total += 0.5 * share_to_girder(x, i)
        return total

    coeffs = []
    for i in range(n):
        best = 0.0
        # 在梁位置附近扫车道起始位置，取使第 i 片梁分配最大的布置
        base = pos[i] - lane_width / 2.0
        for k in range(-20, 21):
            start = base + k * 0.15
            # 多车道：各车道依次向同侧偏移一个车道宽
            total = sum(lane_effect(i, start + m * lane_width) for m in range(n_lane))
            if total > best:
                best = total
        coeffs.append(max(best, 0.0))

    coeffs = _clip_and_normalize(coeffs)

    return TransverseDistribution(
        method="杠杆原理法",
        girderCount=n,
        spacing=spacing,
        coefficients=[round(c, 4) for c in coeffs],
        maxCoefficient=round(max(coeffs), 4),
        maxGirderIndex=coeffs.index(max(coeffs)),
        note=(
            f"按桥面板铰接假定，{n_lane} 车道最不利布置。"
            "适用于支点截面与铰接板梁；结果较偏心压力法保守。"
        ),
    )


def eccentric_compression(
    n: int,
    spacing: float,
    load_eccentricity: Optional[float] = None,
) -> TransverseDistribution:
    """
    偏心压力法（刚性横梁法）

    假定横隔板刚度足够大，横截面在偏心荷载下保持平面（刚体转动），
    由此得到经典的「偏心受压」分配公式：

        η_i = 1/n + e·a_i / Σa_j²

    其中 e 为荷载合力至桥中心线的偏心距，a_i 为第 i 片梁的位置。

    该式有两项物理意义：
        1/n            —— 荷载平均分配（轴心部分）
        e·a_i/Σa_j²    —— 偏心引起的线性增减（转动部分）

    **关于负系数**
    ──────────────
    当偏心足够大时，远离荷载侧的外边梁会算出负值，物理含义是该梁
    受拉（被翘起）。这在理论上允许（铰接板梁确实如此），但：
      · 实际桥梁有横隔板连接，梁不能与桥面分离，负份额不存在
      · 负系数会让"Ση=1"的守恒性掩盖真实分配关系

    因此本实现把负系数截断为 0，并重新分配（把负值部分按比例
    分摊给正系数梁），保证：
      · 所有 η ≥ 0（物理可行）
      · Ση = 1（力平衡）

    这是《公路桥梁设计手册》处理该情况的标准做法。

    规范建议宽跨比 B/L ≤ 0.5 时使用。
    """
    pos = _girder_positions(n, spacing)
    sum_a2 = sum(a * a for a in pos)

    # 缺省偏心：最不利，荷载位于最外侧车道中心
    if load_eccentricity is None:
        half_width = (n - 1) * spacing / 2.0
        load_eccentricity = max(half_width - 1.75, 0.0)

    raw = []
    for i in range(n):
        eta = 1.0 / n + load_eccentricity * pos[i] / sum_a2 if sum_a2 > 0 else 1.0 / n
        raw.append(eta)

    # 负值截断并重新归一
    coeffs = _clip_and_normalize(raw)
    clipped = any(c < 0 for c in raw)

    return TransverseDistribution(
        method="偏心压力法（刚性横梁法）",
        girderCount=n,
        spacing=spacing,
        coefficients=[round(c, 4) for c in coeffs],
        maxCoefficient=round(max(coeffs), 4),
        maxGirderIndex=coeffs.index(max(coeffs)),
        note=(
            f"偏心距 e = {load_eccentricity:.2f} m。"
            "假定横隔板刚接、横截面保持平面，适用于宽跨比 ≤ 0.5 的桥。"
            + ("已对负份额（受拉侧边梁）截断归零并重新分配。" if clipped else "")
        ),
    )


def _clip_and_normalize(raw: List[float]) -> List[float]:
    """
    把负系数截断为 0，并把减少的量按正系数比例补回去

    保证：所有系数 ≥ 0 且 Ση = 1
    """
    clipped = [max(0.0, c) for c in raw]
    total = sum(clipped)
    if total <= 1e-12:
        # 全部为零（异常情形），退回均分
        k = len(raw)
        return [1.0 / k] * k
    # 归一化到总和 1
    return [c / total for c in clipped]


def rigid_jointed(
    n: int,
    spacing: float,
    deck_width: float,
    span: float,
    load_eccentricity: Optional[float] = None,
) -> TransverseDistribution:
    """
    刚接板梁法（考虑横隔板刚度有限）

    偏心压力法假定横梁无限刚，实际横隔板有变形，
    使分配比刚性假定更均匀（边梁不吃那么多）。

    修正思路：引入刚度折减系数 ζ，
        η_i = 1/n + ζ·e·a_i / Σa_j²
    ζ 随宽跨比 B/L 增大而减小（桥越宽，横梁相对越柔）。

    经验关系（据《公路桥梁设计手册》）：
        ζ = 1 / (1 + (B/L)²·k)，k ≈ 3.0

    当 B/L → 0 时 ζ → 1，退化为偏心压力法。
    """
    pos = _girder_positions(n, spacing)
    sum_a2 = sum(a * a for a in pos)

    if load_eccentricity is None:
        half_width = (n - 1) * spacing / 2.0
        load_eccentricity = max(half_width - 1.75, 0.0)

    b_over_l = deck_width / span if span > 0 else 0.0
    zeta = 1.0 / (1.0 + (b_over_l ** 2) * 3.0)
    zeta = max(0.35, min(zeta, 1.0))

    coeffs_raw = []
    for i in range(n):
        eta = (1.0 / n
               + zeta * load_eccentricity * pos[i] / sum_a2) if sum_a2 > 0 else 1.0 / n
        coeffs_raw.append(eta)

    coeffs = _clip_and_normalize(coeffs_raw)
    clipped = any(c < 0 for c in coeffs_raw)

    return TransverseDistribution(
        method="刚接板梁法",
        girderCount=n,
        spacing=spacing,
        coefficients=[round(c, 4) for c in coeffs],
        maxCoefficient=round(max(coeffs), 4),
        maxGirderIndex=coeffs.index(max(coeffs)),
        note=(
            f"宽跨比 B/L = {b_over_l:.3f}，刚度折减 ζ = {zeta:.3f}。"
            "考虑横隔板变形，分配较刚性假定更均匀。"
            + ("已对负份额截断归零并重新分配。" if clipped else "")
        ),
    )


def select_method(
    bridge_type: str,
    girder_type: str,
    deck_width: float,
    span: float,
    position: str = "midspan",
) -> str:
    """
    按规范推荐选择横向分布计算方法

    position: midspan（跨中）/ support（支点）

    依据：
    · 支点截面           → 杠杆原理法（横隔板影响小，以支座反力为准）
    · 铰接板梁（无横隔板） → 杠杆原理法
    · 宽跨比 B/L ≤ 0.5   → 偏心压力法
    · 宽跨比 B/L > 0.5   → 刚接板梁法
    """
    if position == "support":
        return "lever"
    if girder_type in ("T_BEAM", "I_BEAM"):
        # 装配式 T 梁一般设有横隔板，宽跨比小时用偏心压力法
        b_over_l = deck_width / span if span > 0 else 0.0
        return "eccentric" if b_over_l <= 0.5 else "rigid"
    if girder_type.startswith("BOX"):
        # 箱梁整体受力，不存在梁间分配
        return "none"
    b_over_l = deck_width / span if span > 0 else 0.0
    return "eccentric" if b_over_l <= 0.5 else "rigid"


def compute(
    n_girder: int,
    spacing: float,
    deck_width: float,
    span: float,
    girder_type: str,
    position: str = "midspan",
    n_lane: int = 2,
) -> TransverseDistribution:
    """
    统一入口：按桥型自动选方法并计算

    返回各片梁的分布系数。
    """
    method = select_method(
        bridge_type="", girder_type=girder_type,
        deck_width=deck_width, span=span, position=position,
    )

    if method == "none":
        return TransverseDistribution(
            method="不适用（整体箱梁）",
            girderCount=1,
            spacing=deck_width,
            coefficients=[1.0],
            maxCoefficient=1.0,
            maxGirderIndex=0,
            note="箱梁为整体截面，荷载由全截面共同承担，无需梁间分配。",
        )
    if method == "lever":
        return lever_method(n_girder, spacing, 0.0, n_lane)
    if method == "rigid":
        return rigid_jointed(n_girder, spacing, deck_width, span)
    return eccentric_compression(n_girder, spacing)
