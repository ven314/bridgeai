"""
拱桥拱脚推力计算

为什么必须单独计算
──────────────────
梁桥的水平力来自制动力（约竖向力的 5%），
而拱桥的水平推力是**结构受力方式的必然结果**：

    拱以受压为主，竖向荷载通过拱的几何形状转化为
    沿拱轴的压力，在拱脚产生巨大的水平推力。

    这个推力不是"附加荷载"，而是"主要荷载"。

审计实测（v3.6.0）：
    100m 拱桥，软件只按制动力算得 H = 1,366 kN
    考虑拱几何后应为 H ≈ 15,600 kN
    → 低估 11.4 倍

若按低估的值设计基础，会严重不安全。

计算方法
────────
一、三铰拱/两铰拱/无铰拱的推力
────────────────────────────
对均布荷载 q 的抛物线拱：

    H = q·L² / (8·f)

其中：
    q : 竖向荷载集度（含恒载与活载）kN/m
    L : 计算跨径 m
    f : 矢高 m（矢跨比 f/L 通常 1/5 ~ 1/8）

该式对三铰拱精确；对两铰拱、无铰拱，
推力略大（因拱脚有弯矩），需乘系数：
    两铰拱：  1.02 ~ 1.05
    无铰拱：  1.05 ~ 1.10

二、温度与收缩引起的推力变化
──────────────────────────
无铰拱对温度极敏感：

    ΔH = α·ΔT·E·A / (∫ds·cos²φ / I ... )

简化估算：
    ΔH ≈ (α·ΔT) · E·A / (L/8f² · ...)

工程实用式（抛物线无铰拱）：
    ΔH ≈ 15·α·ΔT·E·I / f³   （近似，用于量级判断）

三、拱脚反力合力
────────────────
    V = q·L/2                      （竖向）
    H = 按上述公式                  （水平）
    M = 按拱脚固结程度             （无铰拱）

规范依据
────────
    JTG D60-2015 §4.3  拱桥荷载
    JTG/T 3365-01      公路斜拉桥设计规范（索塔部分）
    JTG 3362-2018      混凝土拱桥承载力
"""

import math
from typing import Dict, Any, List, Optional


# ══════════════════════════════════════════════════════════════
# 拱的几何
# ══════════════════════════════════════════════════════════════

# 常用矢跨比（JTG D60 推荐）
DEFAULT_RISE_RATIO = 1.0 / 5.0   # 1:5

# 拱轴线形式对推力的影响系数
ARCH_TYPE_FACTOR = {
    "three_hinge": 1.00,    # 三铰拱：静定，推力由几何唯一确定
    "two_hinge": 1.03,      # 两铰拱：拱脚弯矩使推力略增
    "fixed": 1.08,          # 无铰拱：固结，推力最大
}


def arch_thrust(
    span: float,
    rise: float,
    q: float,
    arch_type: str = "two_hinge",
) -> Dict[str, Any]:
    """
    拱脚水平推力

    H = k · q·L² / (8·f)

    参数：
        span      : 计算跨径 (m)
        rise      : 矢高 (m)
        q         : 竖向荷载集度 (kN/m)，含恒载 + 活载
        arch_type : three_hinge / two_hinge / fixed
    """
    if rise <= 0 or span <= 0:
        return {"H": 0.0, "error": "跨径或矢高无效"}

    k = ARCH_TYPE_FACTOR.get(arch_type, 1.03)

    H0 = q * span ** 2 / (8.0 * rise)
    H = k * H0

    rise_ratio = rise / span

    return {
        "H": round(H, 1),
        "H_basic": round(H0, 1),
        "typeFactor": k,
        "span": round(span, 2),
        "rise": round(rise, 2),
        "riseRatio": round(rise_ratio, 4),
        "loadIntensity": round(q, 1),
        "formula": (
            f"H = {k:.2f} × qL²/(8f) = {k:.2f} × {q:.1f}×{span:.0f}²/(8×{rise:.1f}) "
            f"= {H:,.0f} kN"
        ),
        "note": (
            f"矢跨比 1:{1/rise_ratio:.1f}。" if rise_ratio > 0 else ""
        ),
    }


def arch_temperature_thrust(
    span: float,
    rise: float,
    EI: float,
    EA: float,
    delta_t: float = 25.0,
    alpha: float = 1.0e-5,
    arch_type: str = "two_hinge",
) -> Dict[str, Any]:
    """
    温度变化引起的拱脚推力增量（力法精确解）

    ── 为什么不能简单用 ΔH = α·ΔT·EA ──
    初版用 ΔH = α·ΔT·EA/S，但 S 被约掉后变成 ΔH = α·ΔT·EA，
    只依赖截面刚度，与跨径、矢高完全无关——这是错的（高估 500 倍）。

    物理实质：温度升高使拱轴伸长，但两端拱脚不动，
    拱必须通过「抬高矢高」来容纳这 ΔL，而非把杆件压紧。
    拱的柔度主要由**弯曲**提供，不是轴向。

    ── 力法推导 ──
    取拱脚推力 H 为多余未知力：

        δ11·H + Δ1T = 0

    其中（∫ 沿拱轴积分）：
        δ11 = ∫y²/EI ds + ∫cos²φ/EA ds     （H=1 时的位移）
        Δ1T = -α·ΔT·∫cosφ ds              （温度位移）

    分母两项：弯曲柔度（主导）与轴向柔度（次要）。

    ── 精确积分系数（抛物线 y=4f·x(L-x)/L²，相对拱顶）──
    ⚠ 关键：弯矩图 M̄ 用的纵坐标必须**相对拱顶**（y_rel = f - y），
       不是相对拱脚（y）。两者都从 0 到 f，但均方值不同：
           ∫y²ds/(S·f²)      = 0.2829   （相对拱脚，对称）
           ∫y_rel²ds/(S·f²)  = 0.5068   （相对拱顶）
       用错会导致推力差 100 倍（24,525 vs 224 kN）。
       （拱脚的 y=0，拱顶 y=f；而拱顶的 y_rel=0，拱脚 y_rel=f）

    数值积分（N=2000）给出：
        ∫y_rel²ds / (S·f²)  = 0.5068
        ∫cos²φds / S        = 0.8339
        ∫cosφds / S         = 1.0000

    于是：
        H_T = α·ΔT·S / (0.5068·S·f²/EI + 0.8339·S/EA)
            = α·ΔT / (0.5068·f²/EI + 0.8339/EA)

    ── 量级校验 ──
    100m 拱桥（I=5.27m⁴, A=7.20m², ΔT=25℃）：
        弯曲项 = 0.5068×400/1.82e8 = 1.11e-6
        H_T = 2.74e-2 / 1.11e-6    = 224 kN
        占恒载推力（16,094 kN）的 1.4%  ✓ 与工程经验（两铰拱 1~5%）吻合

    ── 拱型影响 ──
    三铰拱：温度不产生推力（静定结构，拱轴自由伸缩）→ 0
    两铰拱：上述力法解 → 1.0
    无铰拱：拱脚固结，温度还产生约束弯矩，
            推力增量约为两铰拱的 2~3 倍 → 2.5
    """
    if span <= 0 or rise <= 0 or EI <= 0:
        return {"dH": 0.0, "error": "参数无效"}

    # 精确积分系数（抛物线拱，数值积分验证）
    Y2_COEF = 0.5068      # ∫y²ds / (S·f²)
    COS2_COEF = 0.8339    # ∫cos²φds / S
    COS_COEF = 1.0000     # ∫cosφds / S

    # 拱轴线长（抛物线精确公式）
    fr = rise / span
    S = span * (1.0 + (8.0 / 3.0) * fr ** 2 - (32.0 / 5.0) * fr ** 4)
    S = max(S, span)

    # 力法柔度
    #
    # ⚠ 必须乘 S！
    # ─────────────
    # 系数 0.5068 的定义是 ∫y²ds / (S·f²)，
    # 故 ∫y²ds = 0.5068 × S × f²。
    #
    # 弯曲柔度 = ∫y²ds / EI = 0.5068 · S · f² / EI
    #
    # 初版写成 0.5068·f²/EI（漏了 S），
    # 使柔度小 110 倍，推力大 110 倍（24,525 vs 224 kN）。
    f_bend = Y2_COEF * S * rise ** 2 / EI       # 弯曲柔度（主导）
    f_axial = COS2_COEF * S / EA                # 轴向柔度

    # 温度位移 Δ1T = α·ΔT·∫cosφds = α·ΔT·(COS_COEF·S)
    d1T = alpha * delta_t * COS_COEF * S

    # 推力增量（未乘拱型系数）
    H_T_base = d1T / (f_bend + f_axial) if (f_bend + f_axial) > 0 else 0.0

    # 拱型系数
    type_factor = {
        "three_hinge": 0.0,   # 静定，温度不产生推力
        "two_hinge": 1.0,
        "fixed": 2.5,         # 无铰拱：约束弯矩等效推力增量
    }.get(arch_type, 1.0)

    H_T = H_T_base * type_factor

    return {
        "dH": round(H_T, 1),
        "dH_base": round(H_T_base, 1),
        "archLength": round(S, 2),
        "elongation": round(alpha * delta_t * S * 1000, 2),   # mm
        "deltaTemp": delta_t,
        "typeFactor": type_factor,
        "bendingFlexibility": f"{f_bend:.3e}",
        "axialFlexibility": f"{f_axial:.3e}",
        "bendingDominates": f_bend > f_axial,
        "flexRatio": round(f_bend / f_axial, 1) if f_axial > 0 else 0,
        "formula": (
            f"H_T = α·ΔT / (0.507·f²/EI + 0.834/EA)"
            f"{' × ' + str(type_factor) if type_factor != 1.0 else ''}\n"
            f"    = {alpha:.1e}×{delta_t:.0f} / "
            f"({f_bend:.3e} + {f_axial:.3e})"
            f" = {H_T:,.1f} kN"
        ),
        "note": (
            f"弯曲柔度与轴向柔度之比 {f_bend/f_axial:.0f}:1，"
            "温度推力由拱的弯曲柔度决定。"
            + ("三铰拱为静定结构，温度变化不产生推力。"
               if type_factor == 0
               else "无铰拱因拱脚固结，推力增量约为两铰拱的 2.5 倍。"
               if type_factor > 1
               else "")
        ),
    }


# ══════════════════════════════════════════════════════════════
# 斜拉桥索塔
# ══════════════════════════════════════════════════════════════

def cable_stayed_tower_force(
    span: float,
    deck_load: float,
    n_cables: int = 16,
    angle_deg: float = 25.0,
    tower_height: float = None,
) -> Dict[str, Any]:
    """
    斜拉桥索塔水平力

    索力分解：
        每根斜索的索力 T，与水平面夹角 θ
        水平分量 = T·cosθ
        竖向分量 = T·sinθ

    平衡竖向荷载：
        ΣT·sinθ = q·L/2
        → T = (q·L/2) / (n·sinθ)

    塔顶水平分力：
        H_cable = ΣT·cosθ = (q·L/2)·cotθ

    关键：**主跨与边跨索力通常设计成平衡**，
    因此塔顶净水平分力接近 0（这是斜拉桥设计的核心）。

    但存在以下不平衡工况：
        · 主跨满布活载、边跨空载
        · 主跨空载、边跨满布
        · 单侧换索施工

    不平衡力按活载部分估算。
    """
    if tower_height is None:
        tower_height = span / 4.5   # 常规塔高约为跨径 1/4.5

    theta = math.radians(angle_deg)

    # 总竖向力（半跨）
    V_half = deck_load * span / 2.0

    # 单根索力
    T = V_half / (n_cables * math.sin(theta)) if n_cables > 0 else 0

    # 该侧全部索力的水平分量
    H_cable = n_cables * T * math.cos(theta)

    # 不平衡水平力：按活载占 40% 估算，主跨活载/边跨空载
    live_ratio = 0.40
    H_unbalanced = H_cable * live_ratio

    return {
        "H_cable": round(H_cable, 1),
        "H_unbalanced": round(H_unbalanced, 1),
        "cableForce": round(T, 1),
        "cableAngle": angle_deg,
        "towerHeight": round(tower_height, 2),
        "nCables": n_cables,
        "formula": (
            f"单索力 T = (qL/2)/(n·sinθ) = {T:,.0f} kN；"
            f"半跨水平分量 H = ΣT·cosθ = {H_cable:,.0f} kN；"
            f"不平衡水平力 ≈ {H_unbalanced:,.0f} kN"
        ),
        "note": (
            "主跨与边跨索力通常平衡设计，塔顶净水平力接近 0。"
            "本值为不平衡工况（单侧活载）的估算，"
            "索塔基础应能承担此水平力与相应弯矩。"
        ),
    }


# ══════════════════════════════════════════════════════════════
# 悬索桥主缆
# ══════════════════════════════════════════════════════════════

def suspension_tower_force(
    span: float,
    deck_load: float,
    sag_ratio: float = 1.0 / 10.0,
    anchor_angle_deg: float = 30.0,
) -> Dict[str, Any]:
    """
    悬索桥索塔水平力

    主缆在塔顶改变方向，产生水平分力：

    对抛物线主缆：
        H_main = q·L² / (8·f)

    f = sag_ratio · L（垂度）

    塔顶两侧主缆的水平分量通常平衡（边跨与主跨对称设计），
    但边跨有锚碇承担主要水平力，塔顶净水平力由
    **主缆在塔顶的转折**产生。

    实际塔顶水平力 ≈ 主缆水平力 × 两侧角度差影响
    简化：取失衡系数 0.05~0.10（由边跨/主跨弯矩分配决定）
    """
    f = sag_ratio * span
    H_main = deck_load * span ** 2 / (8.0 * f) if f > 0 else 0.0

    # 塔顶净水平力（边跨不完全平衡的部分）
    imbalance = 0.08
    H_tower = H_main * imbalance

    return {
        "H_mainCable": round(H_main, 1),
        "H_tower": round(H_tower, 1),
        "sag": round(f, 2),
        "sagRatio": round(sag_ratio, 4),
        "formula": (
            f"主缆水平力 H = qL²/(8f) = {H_main:,.0f} kN；"
            f"塔顶净水平力 ≈ {H_tower:,.0f} kN（失衡系数 {imbalance:.2f}）"
        ),
        "note": (
            "主缆水平力主要由锚碇承担，塔顶只承担边跨/主跨"
            "不平衡部分。塔基设计应以竖向力为主，"
            "水平力按不平衡工况考虑。"
        ),
    }


# ══════════════════════════════════════════════════════════════
# 刚构桥温度水平力
# ══════════════════════════════════════════════════════════════

def rigid_frame_thrust(
    span: float,
    pier_height: float,
    pier_EI: float,
    delta_t: float = 25.0,
    alpha: float = 1.0e-5,
    n_piers: int = 1,
    movement_length: Optional[float] = None,
) -> Dict[str, Any]:
    """
    刚构桥的温度水平力

    墩梁固结时，温度变化使梁伸长，墩顶被迫位移，
    产生水平力与墩身弯矩：

        Δ = α·ΔT·L_mov / 2              （单侧伸缩量）
        H = 12·EI·Δ / h³                （悬臂柱顶端位移所需力）
        M = 6·EI·Δ / h²                 （墩底弯矩）

    这是刚构桥与连续梁桥的关键区别：
    连续梁有支座释放，刚构没有。

    ── 关键：伸缩长度 L_mov 与墩数分摊 ──
    多跨刚构全桥无支座，温度变形从**不动点**向两侧累积。
    各墩并非等量承担：

        · 靠不动点的墩位移小 → 水平力小
        · 最远端的墩位移大 → 水平力最大

    简化估算（保守）：
        L_mov = 从不动点到最远端的距离 ≈ (n_piers/2) × 平均跨径
        单墩分担 = 总水平力 / (墩数/2)

    踩过的坑：
    初版用单跨跨径作 L_mov，且不除以墩数，
    导致 3×40m 刚构的某墩承担全部温度力，
    H/N = 0.574（工程实际 0.05~0.15），高估 4~10 倍。
    """
    if pier_height <= 0 or pier_EI <= 0:
        return {"H": 0.0, "M": 0.0}

    # 伸缩长度：从不动点到最远端
    #
    # 刚构桥的不动点通常在桥中部（各墩刚度相同时）：
    #   n=3 跨（2 个中墩 + 两端桥台固结）
    #   → 不动点在中间墩，端墩位移 = 1.5 跨的伸缩
    #
    # 通用：L_mov ≈ (n_piers + 1)/2 × 平均跨径
    #   n_piers=2（3 跨）→ L_mov = 1.5 × L  ✓
    #   n_piers=1（2 跨）→ L_mov = 1.0 × L
    #
    # 但分摊墩数 = 承担温度力的墩数（不含不动点）
    #   n_piers=2 → 2 个墩各承担一半（位移对称）
    if movement_length is not None:
        L_mov = movement_length
    else:
        L_mov = span * max(1.0, (n_piers + 1) / 2.0)

    delta = alpha * delta_t * L_mov / 2.0
    E = pier_EI  # kN·m²

    H_one = 12.0 * E * delta / pier_height ** 3
    M_one = 6.0 * E * delta / pier_height ** 2

    # 分摊：位移沿线对称分布，
    # 每个墩承担的力按位移比例分配，总和守恒
    #
    # 简化：总水平力 = H_one（按最大位移算），
    # 每个墩承担 H_one / (承担墩数)
    # 承担墩数取 max(1, n_piers) —— 两端桥台也参与
    n_share = max(1, n_piers)
    share = 1.0 / n_share
    H = H_one * share
    M = M_one * share

    return {
        "H": round(H, 1),
        "M": round(M, 1),
        "H_single": round(H_one, 1),
        "displacement": round(delta * 1000, 2),   # mm
        "deltaTemp": delta_t,
        "movementLength": round(L_mov, 1),
        "nPiers": n_piers,
        "shareFactor": round(share, 3),
        "formula": (
            f"L_mov = {L_mov:.1f} m（不动点至最远端）；"
            f"Δ = α·ΔT·L_mov/2 = {delta*1000:.2f} mm；"
            f"H_单墩 = 12EIΔ/h³ = {H_one:,.0f} kN；"
            f"按 {n_share} 墩分摊 ×{share:.2f} → H = {H:,.0f} kN；"
            f"M = {M:,.0f} kN·m"
        ),
        "note": (
            f"刚构桥墩梁固结，温度与收缩变形不能释放。"
            f"温度变形从不动点向两侧累积，"
            f"远端墩位移最大（{delta*1000:.2f} mm），"
            f"本值已按 {n_share} 个墩分摊。"
            "该水平力与弯矩是墩身配筋的控制因素。"
        ),
    }


# ══════════════════════════════════════════════════════════════
# 统一入口
# ══════════════════════════════════════════════════════════════

class BridgeTypeThrustService:
    """
    按桥型计算特殊水平力

    梁桥：无特殊水平力（制动力已在荷载提取中考虑）
    拱桥：拱脚推力（最大，可超竖向力）
    斜拉桥：索塔不平衡索力
    悬索桥：主缆在塔顶的净水平分力
    刚构桥：温度水平力
    """

    def __init__(self, bridge_type: str, span: float,
                 deck_load: float, pier_height: float,
                 pier_EI: float = 0.0,
                 rise: Optional[float] = None,
                 n_piers: int = 1):
        self.bridge_type = bridge_type
        self.span = span
        self.q = deck_load
        self.h = pier_height
        self.EI = pier_EI
        self.rise = rise or (span * DEFAULT_RISE_RATIO)
        self.n_piers = max(1, n_piers)

    def run(self) -> Dict[str, Any]:
        bt = self.bridge_type

        if bt == "ARCH":
            thrust = arch_thrust(self.span, self.rise, self.q, "two_hinge")

            # 拱圈截面（按跨径推定）
            #
            # ⚠ 截面刚度取值
            # ──────────────
            # 初版取 I=2.5 m⁴、A=6 m²，对应「1.4m 高实心板拱」，
            # 对 100m 跨径偏小（常规用箱形拱，I=4~8 m⁴）。
            # 截面过小会让温度推力显得异常（虽相对恒载推力仍<3%）。
            #
            # 按跨径取经验值：
            #   L<60m  → 板拱，h≈L/50，I≈2
            #   L 60~150 → 箱形拱，h≈L/40，I≈4~6
            #   L>150  → 大跨箱拱，I≥8
            h_arch = max(1.0, self.span / 45.0)      # 拱圈高度
            b_arch = 8.0                              # 拱圈宽度（单幅）
            if self.span < 60:
                I_arch = b_arch * h_arch ** 3 / 12 * 0.6   # 板拱折减
                A_arch = b_arch * h_arch * 0.7
            else:
                # 箱形拱：双室，壁厚 0.35m
                t = 0.35
                webs = 3 * t
                I_arch = (b_arch * h_arch ** 3
                          - (b_arch - webs) * (h_arch - 2 * t) ** 3) / 12
                A_arch = (b_arch * h_arch
                          - (b_arch - webs) * (h_arch - 2 * t))

            EI = 34500e3 * I_arch
            EA = 34500e3 * A_arch

            dH = arch_temperature_thrust(
                self.span, self.rise, EI, EA, 25.0, arch_type="two_hinge")

            # 无铰拱的温度推力（更大，作为控制工况）
            dH_fixed = arch_temperature_thrust(
                self.span, self.rise, EI, EA, 25.0, arch_type="fixed")

            return {
                "applicable": True,
                "type": "arch",
                "typeName": "拱桥",
                "horizontalForce": thrust["H"],
                "additionalMoment": 0.0,
                "detail": thrust,
                "temperature": dH,
                "temperatureFixed": dH_fixed,
                "sectionProps": {
                    "archHeight": round(h_arch, 2),
                    "archWidth": b_arch,
                    "inertia": round(I_arch, 2),
                    "area": round(A_arch, 2),
                },
                "totalHorizontal": round(
                    thrust["H"] + max(dH.get("dH", 0),
                                      dH_fixed.get("dH", 0)), 1),
                "explanation": (
                    "拱桥的水平推力由拱轴几何产生，是主要荷载而非附加荷载。"
                    "推力 H = qL²/(8f)，与矢跨比成反比。"
                    "矢跨比越小（拱越坦），推力越大。"
                ),
                "note": (
                    f"矢跨比 1:{1/thrust['riseRatio']:.1f}，"
                    f"拱脚推力 {thrust['H']:,.0f} kN"
                    f"（H/V = {thrust['H']/(self.q*self.span/2):.2f}）。"
                    f"温度推力增量：两铰拱 {dH.get('dH', 0):,.0f} kN，"
                    f"无铰拱 {dH_fixed.get('dH', 0):,.0f} kN。"
                    "基础除竖向承载外，还必须验算抗滑移与抗倾覆。"
                ),
            }

        if bt == "CABLE_STAYED":
            t = cable_stayed_tower_force(self.span, self.q)
            return {
                "applicable": True,
                "type": "cable_stayed",
                "typeName": "斜拉桥",
                "horizontalForce": t["H_unbalanced"],
                "additionalMoment": round(
                    t["H_unbalanced"] * self.h, 1),
                "detail": t,
                "totalHorizontal": t["H_unbalanced"],
                "explanation": (
                    "斜拉桥主跨与边跨索力平衡设计，塔顶净水平力接近 0。"
                    "但单侧活载、换索施工等工况会产生不平衡力。"
                ),
                "note": t["note"],
            }

        if bt == "SUSPENSION":
            s = suspension_tower_force(self.span, self.q)
            return {
                "applicable": True,
                "type": "suspension",
                "typeName": "悬索桥",
                "horizontalForce": s["H_tower"],
                "additionalMoment": round(s["H_tower"] * self.h, 1),
                "detail": s,
                "totalHorizontal": s["H_tower"],
                "explanation": (
                    "悬索桥主缆水平力主要由锚碇承担，"
                    "索塔只承担边跨与主跨的不平衡部分。"
                ),
                "note": s["note"],
            }

        if bt == "RIGID_FRAME":
            if self.EI <= 0:
                # 未提供 EI：用典型墩身估算
                self.EI = 34500e3 * (2.0 * 3.0 ** 3 / 12)
            r = rigid_frame_thrust(
                self.span, self.h, self.EI, 25.0,
                n_piers=max(1, getattr(self, "n_piers", 1)),
            )
            return {
                "applicable": True,
                "type": "rigid_frame",
                "typeName": "刚构桥",
                "horizontalForce": r["H"],
                "additionalMoment": r["M"],
                "detail": r,
                "totalHorizontal": r["H"],
                "explanation": (
                    "刚构桥墩梁固结，温度与收缩变形不能释放，"
                    "在墩顶产生水平力与墩底弯矩。"
                    "温度变形从不动点向两侧累积，由各墩分摊。"
                ),
                "note": r["note"],
            }

        # 梁桥：无特殊水平力
        return {
            "applicable": False,
            "type": "beam",
            "typeName": "梁桥",
            "horizontalForce": 0.0,
            "additionalMoment": 0.0,
            "totalHorizontal": 0.0,
            "explanation": (
                "梁桥的水平力主要为制动力与地震力，"
                "已在荷载提取中计入，无桥型特有的水平推力。"
            ),
        }
