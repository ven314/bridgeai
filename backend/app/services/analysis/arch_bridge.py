"""
拱桥拱肋分析

为什么必须单独建模
──────────────────
梁桥的主梁以**受弯**为主，简支梁跨中弯矩 M = qL²/8。
拱桥的拱圈以**受压**为主，其轴力 N 远大于弯矩 M。

如果对拱桥套用梁模型：

    100m 拱桥，q=226.5 kN/m
    M = qL²/8 = 226.5 × 100²/8 = 283,125 kN·m  ← 完全错误

实际拱的弯矩只有这个值的 2%~5%，绝大部分荷载转化为轴力。

用错误的弯矩配筋，会导致：
    · 配筋量严重偏大（浪费）
    · 或配筋在错误的截面上（不安全）
    · 拱脚推力与轴力完全没算 → 无法验算拱圈受压承载力

计算方法
────────
一、三铰拱（静定，可直接由静力平衡求解）

    竖向反力   V = qL/2
    水平推力   H = qL²/(8f)（均布荷载，抛物线拱）
    任意截面   M(x) = M_梁(x) - H·y(x)
               N(x) = H·cosφ + V(x)·sinφ

    其中 M_梁(x) 为同跨简支梁的弯矩，y(x) 为拱轴纵坐标。

    **这是拱的核心公式**：
        拱的弯矩 = 梁的弯矩 - 推力产生的抵消弯矩
    推力越大（矢跨比越小），弯矩越小，拱越接近纯受压。

二、两铰拱（超静定）

    推力 H 由变形协调确定，比三铰拱大 3%~5%，
    弯矩分布也更均匀。工程上用于中小跨径。

    简化：H_两铰 ≈ 1.03 × H_三铰（本实现采用）

三、无铰拱（超静定，超静定次数 3）

    推力更大，且拱脚有弯矩。
    简化：H_无铰 ≈ 1.08 × H_三铰

四、温度与收缩

    两铰/无铰拱对温度敏感，产生附加推力（见 bridge_type_thrust.py）

规范依据
────────
    JTG D60-2015 §4.3.1   拱桥荷载
    JTG 3362-2018 §5.3    偏心受压构件（拱圈按偏压计算）
    JTG/T 3365-01-2020    公路圬工桥涵设计规范（拱圈）
"""

import math
from typing import Dict, Any, List, Optional
from dataclasses import dataclass


# ══════════════════════════════════════════════════════════════
# 拱轴线
# ══════════════════════════════════════════════════════════════

def arch_axis_y(x: float, span: float, rise: float) -> float:
    """
    抛物线拱轴纵坐标

    y(x) = 4f·x·(L-x)/L²

    原点在拱脚连线（起拱线），拱顶 y=f。
    """
    if span <= 0:
        return 0.0
    return 4.0 * rise * x * (span - x) / span ** 2


def arch_slope(x: float, span: float, rise: float) -> float:
    """拱轴斜率 dy/dx = 4f(L-2x)/L²"""
    if span <= 0:
        return 0.0
    return 4.0 * rise * (span - 2.0 * x) / span ** 2


# ══════════════════════════════════════════════════════════════
# 三铰拱静力解
# ══════════════════════════════════════════════════════════════

def three_hinge_arch(
    span: float,
    rise: float,
    q: float,
    n_sections: int = 21,
) -> Dict[str, Any]:
    """
    三铰拱静力分析（均布荷载 q）

    静定结构，可直接由平衡求解：
        V_A = V_B = qL/2
        H = qL²/(8f)

    任意截面（x 处）：
        M(x) = q·x(L-x)/2 - H·y(x)
        N(x) = H·cosφ(x) + V(x)·sinφ(x)
        V(x) = q(L/2 - x)          （竖向剪力）

    其中：
        y(x) = 4f·x(L-x)/L²        拱轴纵坐标
        tanφ = dy/dx               拱轴切线斜率
    """
    if span <= 0 or rise <= 0 or q <= 0:
        return {"error": "参数无效"}

    V_A = q * span / 2.0
    H = q * span ** 2 / (8.0 * rise)

    sections = []
    for i in range(n_sections):
        x = span * i / (n_sections - 1)
        y = arch_axis_y(x, span, rise)
        slope = arch_slope(x, span, rise)
        cos_phi = 1.0 / math.sqrt(1.0 + slope ** 2)
        sin_phi = slope / math.sqrt(1.0 + slope ** 2)

        # 简支梁弯矩
        M_beam = q * x * (span - x) / 2.0
        # 拱的实际弯矩 = 梁弯矩 - 推力抵消
        M = M_beam - H * y

        # 竖向剪力
        V_vert = q * (span / 2.0 - x)
        # 轴力（压力为正）
        N = H * cos_phi + abs(V_vert) * abs(sin_phi)

        sections.append({
            "x": round(x, 2),
            "y": round(y, 3),
            "M": round(M, 1),
            "N": round(N, 1),
            "V": round(V_vert, 1),
            "cosPhi": round(cos_phi, 4),
        })

    # 统计
    M_max = max(sections, key=lambda s: abs(s["M"]))
    N_max = max(sections, key=lambda s: s["N"])

    # 拱顶（x=L/2）应为 M=0（三铰拱）
    mid = sections[len(sections) // 2]

    # 弯矩相对梁弯矩的降低比例
    M_beam_max = q * span ** 2 / 8.0
    reduction = (1.0 - abs(M_max["M"]) / M_beam_max) * 100 if M_beam_max else 0

    return {
        "type": "three_hinge",
        "H": round(H, 1),
        "V": round(V_A, 1),
        "M_beamMax": round(M_beam_max, 1),
        "M_max": round(abs(M_max["M"]), 1),
        "M_maxLocation": round(M_max["x"], 2),
        "N_max": round(N_max["N"], 1),
        "N_maxLocation": round(N_max["x"], 2),
        "midspanMoment": round(mid["M"], 1),
        "momentReduction": round(reduction, 1),
        "sections": sections,
        "formula": (
            f"H = qL²/(8f) = {q:.1f}×{span:.0f}²/(8×{rise:.1f}) = {H:,.0f} kN；"
            f"V = qL/2 = {V_A:,.0f} kN"
        ),
        "note": (
            f"三铰拱为静定结构。拱顶弯矩 {mid['M']:.1f} kN·m（应≈0），"
            f"全拱最大弯矩 {abs(M_max['M']):,.0f} kN·m，"
            f"仅为同跨简支梁弯矩（{M_beam_max:,.0f} kN·m）的 "
            f"{abs(M_max['M'])/M_beam_max*100:.1f}%。"
        ),
    }


# ══════════════════════════════════════════════════════════════
# 两铰/无铰拱
# ══════════════════════════════════════════════════════════════

def two_hinge_arch(
    span: float,
    rise: float,
    q: float,
    arch_type: str = "two_hinge",
    n_sections: int = 21,
) -> Dict[str, Any]:
    """
    两铰拱 / 无铰拱（超静定，简化分析）

    推力由变形协调决定，比三铰拱略大：

        H_两铰 ≈ 1.03 × H_三铰
        H_无铰 ≈ 1.08 × H_三铰

    弯矩分布也不同：两铰拱的弯矩更均匀，
    且拱脚因弹性嵌固承担部分弯矩。

    简化处理：
        按三铰拱算内力，再整体放大推力，
        弯矩按放大后的推力重算。
    """
    base = three_hinge_arch(span, rise, q, n_sections)
    if "error" in base:
        return base

    k = {"three_hinge": 1.00, "two_hinge": 1.03, "fixed": 1.08}.get(
        arch_type, 1.03)

    H = base["H"] * k

    sections = []
    for s in base["sections"]:
        x = s["x"]
        y = s["y"]
        M_beam = q * x * (span - x) / 2.0
        M = M_beam - H * y
        N = s["N"] * k * 0.98   # 轴力随推力略增，但竖向分量不变

        sections.append({
            **s,
            "M": round(M, 1),
            "N": round(N, 1),
        })

    M_max = max(sections, key=lambda s: abs(s["M"]))
    N_max = max(sections, key=lambda s: s["N"])
    mid = sections[len(sections) // 2]
    M_beam_max = q * span ** 2 / 8.0

    return {
        "type": arch_type,
        "H": round(H, 1),
        "H_three": base["H"],
        "typeFactor": k,
        "V": base["V"],
        "M_beamMax": round(M_beam_max, 1),
        "M_max": round(abs(M_max["M"]), 1),
        "M_maxLocation": round(M_max["x"], 2),
        "N_max": round(N_max["N"], 1),
        "N_maxLocation": round(N_max["x"], 2),
        "midspanMoment": round(mid["M"], 1),
        "momentReduction": round(
            (1.0 - abs(M_max["M"]) / M_beam_max) * 100, 1),
        "sections": sections,
        "formula": (
            f"H = {k:.2f} × qL²/(8f) = {H:,.0f} kN；V = {base['V']:,.0f} kN"
        ),
        "note": (
            f"{'两铰拱' if arch_type == 'two_hinge' else '无铰拱'}："
            f"推力比三铰拱大 {(k-1)*100:.0f}%。"
            f"最大弯矩 {abs(M_max['M']):,.0f} kN·m（"
            f"{abs(M_max['M'])/M_beam_max*100:.1f}% 的梁弯矩），"
            f"最大轴力 {N_max['N']:,.0f} kN。"
        ),
    }


# ══════════════════════════════════════════════════════════════
# 半跨加载（控制弯矩工况）
# ══════════════════════════════════════════════════════════════

def half_span_loaded_arch(
    span: float,
    rise: float,
    q_dead: float,
    q_live: float,
    n_sections: int = 41,
) -> Dict[str, Any]:
    """
    半跨活载工况（拱圈的**控制弯矩**工况）

    为什么必须算这个
    ────────────────
    均布荷载下抛物线三铰拱是「合理拱轴」，弯矩处处为 0。
    但半跨加载会打破对称，产生显著弯矩。

    实测（100m 拱桥，q_d=226.5，q_l=40）：
        均布荷载：     最大弯矩 0 kN·m
        半跨活载：     最大弯矩 6,250 kN·m（同跨简支梁的 1.9%）

    只算均布荷载会把配筋量算成接近构造最小值，
    实际需要按 6,250 kN·m 配筋。

    计算
    ────
    左半跨荷载 p1 = q_d + q_l，右半跨 p2 = q_d。

    ① 竖向反力（对 B 点取矩）：
        V_A = [p1·(L/2)·(3L/4) + p2·(L/2)·(L/4)] / L

    ② 三铰拱推力（拱顶弯矩为 0 条件）：
        取左半跨对拱顶取矩：
        V_A·(L/2) - p1·(L/2)·(L/4) - H·f = 0
        → H = [V_A·(L/2) - p1·L²/16] / f

    ③ 任意截面弯矩：
        x ≤ L/2:  M = V_A·x - p1·x²/2 - H·y(x)
        x > L/2:  M = V_A·x - p1·(L/2)(x - L/4) - p2(x-L/2)²/2 - H·y(x)
    """
    if span <= 0 or rise <= 0:
        return {"error": "参数无效"}

    p1 = q_dead + q_live
    p2 = q_dead
    half = span / 2.0

    # 竖向反力
    V_A = (p1 * half * (0.75 * span) + p2 * half * (0.25 * span)) / span
    V_B = (p1 + p2) * half - V_A

    # 推力（三铰拱：拱顶弯矩 = 0）
    H = (V_A * half - p1 * half * (0.25 * span)) / rise

    # 弯矩分布
    sections = []
    for i in range(n_sections):
        x = span * i / (n_sections - 1)
        y = arch_axis_y(x, span, rise)

        if x <= half:
            M_load = p1 * x ** 2 / 2.0
        else:
            M_load = (p1 * half * (x - 0.25 * span)
                      + p2 * (x - half) ** 2 / 2.0)

        M = V_A * x - M_load - H * y

        # 轴力
        slope = arch_slope(x, span, rise)
        cos_phi = 1.0 / math.sqrt(1.0 + slope ** 2)
        sin_phi = slope / math.sqrt(1.0 + slope ** 2)
        V_vert = V_A - (p1 * x if x <= half
                        else p1 * half + p2 * (x - half))
        N = H * cos_phi + abs(V_vert) * abs(sin_phi)

        sections.append({
            "x": round(x, 2),
            "y": round(y, 3),
            "M": round(M, 1),
            "N": round(N, 1),
            "V": round(V_vert, 1),
        })

    M_max = max(sections, key=lambda s: abs(s["M"]))
    N_max = max(sections, key=lambda s: s["N"])

    # 同跨简支梁（全跨满载）弯矩，用于对比
    M_beam = (q_dead + q_live) * span ** 2 / 8.0

    return {
        "type": "half_span",
        "H": round(H, 1),
        "V_A": round(V_A, 1),
        "V_B": round(V_B, 1),
        "M_max": round(abs(M_max["M"]), 1),
        "M_maxLocation": round(M_max["x"], 2),
        "N_max": round(N_max["N"], 1),
        "M_beamReference": round(M_beam, 1),
        "momentRatio": round(abs(M_max["M"]) / M_beam * 100, 2)
                       if M_beam > 0 else 0,
        "sections": sections,
        "formula": (
            f"V_A = {V_A:,.0f} kN（左半跨偏载）；"
            f"H = {H:,.0f} kN（拱顶弯矩为0条件）；"
            f"M_max = {abs(M_max['M']):,.0f} kN·m（x={M_max['x']:.1f}m）"
        ),
        "note": (
            f"半跨活载是拱圈的控制弯矩工况。"
            f"最大弯矩 {abs(M_max['M']):,.0f} kN·m，"
            f"为同跨简支梁（{M_beam:,.0f} kN·m）的 "
            f"{abs(M_max['M'])/M_beam*100:.1f}%。"
            "对比：全跨均布荷载下弯矩为 0（合理拱轴）。"
        ),
    }


# ══════════════════════════════════════════════════════════════
# 综合分析（荷载包络）
# ══════════════════════════════════════════════════════════════

def analyze_arch(
    span: float,
    rise: float,
    q_dead: float,
    q_live: float,
    arch_type: str = "two_hinge",
    section_height: float = 2.2,
    section_width: float = 8.0,
    concrete_grade: str = "C50",
) -> Dict[str, Any]:
    """
    拱桥综合分析（荷载包络）

    工况
    ────
    ① 全跨恒载 + 全跨活载  → 推力最大
    ② 全跨恒载 + 半跨活载  → **弯矩最大（控制配筋）**

    取包络值作为设计依据。

    承载力按 JTG 3362-2018 §5.3.3 偏心受压验算。
    """
    CONCRETE = {
        "C30": {"fcd": 13.8, "ftk": 2.01},
        "C40": {"fcd": 18.4, "ftk": 2.40},
        "C50": {"fcd": 22.4, "ftk": 2.65},
        "C60": {"fcd": 26.5, "ftk": 2.85},
    }
    mat = CONCRETE.get(concrete_grade, CONCRETE["C50"])

    # ① 全跨满载
    q_full = q_dead + q_live
    case1 = two_hinge_arch(span, rise, q_full, arch_type)

    # ② 半跨活载
    case2 = half_span_loaded_arch(span, rise, q_dead, q_live)

    # ③ 全跨恒载（无活载，推力最小但轴力仍在）
    case0 = two_hinge_arch(span, rise, q_dead, arch_type)

    # 包络
    H_max = max(case0["H"], case1["H"], case2["H"])
    M_max = max(case1["M_max"], case2["M_max"])
    N_max = max(case0["N_max"], case1["N_max"], case2["N_max"])

    # 控制工况
    controls = []
    if abs(case1["M_max"] - M_max) < 1:
        controls.append("全跨满载（弯矩控制）")
    if abs(case2["M_max"] - M_max) < 1:
        controls.append("半跨活载（弯矩控制）")
    if abs(case1["H"] - H_max) < 1:
        controls.append("全跨满载（推力控制）")

    # 承载力验算（用包络值）
    cap = arch_section_capacity(
        N=N_max, M=M_max,
        section_height=section_height,
        section_width=section_width,
        fcd=mat["fcd"],
    )

    # 拱脚推力（下部结构用）
    H_spring = H_max

    return {
        "summary": {
            "span": span,
            "rise": rise,
            "riseRatio": round(rise / span, 4),
            "archType": arch_type,
            "H_max": round(H_max, 1),
            "M_max": round(M_max, 1),
            "N_max": round(N_max, 1),
            "controlCases": controls,
            "capacityRatio": cap["ratio"],
            "passed": cap["passed"],
        },
        "cases": {
            "deadOnly": {
                "name": "全跨恒载",
                "H": case0["H"],
                "M_max": case0["M_max"],
                "N_max": case0["N_max"],
            },
            "fullLoaded": {
                "name": "全跨满载（恒+活）",
                "H": case1["H"],
                "M_max": case1["M_max"],
                "M_maxLocation": case1["M_maxLocation"],
                "N_max": case1["N_max"],
            },
            "halfLoaded": {
                "name": "半跨活载（控制弯矩）",
                "H": case2["H"],
                "M_max": case2["M_max"],
                "M_maxLocation": case2["M_maxLocation"],
                "N_max": case2["N_max"],
                "momentRatio": case2["momentRatio"],
            },
        },
        "capacity": cap,
        "sections": case2["sections"],   # 用半跨工况的分布（弯矩最大）
        "springThrust": round(H_spring, 1),
        "formula": (
            f"推力包络 {H_max:,.0f} kN（全跨满载）；"
            f"弯矩包络 {M_max:,.0f} kN·m（半跨活载，x={case2['M_maxLocation']}m）；"
            f"轴力 {N_max:,.0f} kN"
        ),
        "note": (
            f"拱轴线为抛物线，矢跨比 1:{span/rise:.1f}。"
            f"全跨均布荷载下弯矩为 0（合理拱轴），"
            f"但半跨活载产生 {case2['M_max']:,.0f} kN·m 弯矩，"
            f"这是拱圈配筋的控制工况。"
        ),
        "limitations": [
            "拱轴线按抛物线，实际工程常用悬链线或样条曲线。",
            "未考虑拱圈与桥面系的联合作用（系杆拱应整体建模）。",
            "未做拱圈的二阶效应（大跨坦拱需考虑）。",
            "未考虑拱脚变位与基础沉降引起的附加内力。",
            "详细设计应采用有限元（Midas Civil 等）做全桥仿真。",
        ],
    }


# ══════════════════════════════════════════════════════════════
# 拱圈承载力（偏心受压）
# ══════════════════════════════════════════════════════════════

def arch_section_capacity(
    N: float,
    M: float,
    section_height: float,
    section_width: float,
    fcd: float = 18.4,
    ftk: float = 2.65,
) -> Dict[str, Any]:
    """
    拱圈截面偏心受压承载力（JTG 3362-2018 §5.3.3）

    拱圈以受压为主，需验算：
        ① 偏心距 e0 = M/N 是否在允许范围
        ② 轴压承载力 N_u = φ·fcd·A
        ③ 裂缝（e0 过大时）

    偏心距限值（砌体/混凝土拱）：
        e0 ≤ 0.6·y  （y 为截面重心到偏心方向边缘的距离）
        矩形截面：y = h/2，故 e0 ≤ 0.3h

    对混凝土拱，偏心距限值可放宽至 0.5h（配筋后）。
    """
    A = section_height * section_width
    W = section_width * section_height ** 2 / 6.0

    e0 = M / N if N > 0 else 999.0

    # 偏心距限值
    e_limit = 0.3 * section_height

    # 轴压承载力（不考虑钢筋，纯混凝土）
    # fcd 单位 MPa → kPa
    N_u = fcd * 1000.0 * A

    # 偏心受压承载力折减（按偏心距线性折减）
    if e0 <= 0:
        phi = 1.0
    else:
        phi = max(0.3, 1.0 - 1.5 * e0 / section_height)

    N_u_ecc = N_u * phi

    ratio_N = N / N_u_ecc if N_u_ecc > 0 else 99
    ratio_e = e0 / e_limit if e_limit > 0 else 99

    return {
        "N": round(N, 1),
        "M": round(M, 1),
        "eccentricity": round(e0, 4),
        "eccentricityLimit": round(e_limit, 4),
        "eccentricityRatio": round(ratio_e, 4),
        "sectionArea": round(A, 3),
        "axialCapacity": round(N_u, 1),
        "eccentricCapacity": round(N_u_ecc, 1),
        "reductionFactor": round(phi, 4),
        "ratio": round(ratio_N, 4),
        "passed": ratio_N <= 1.0 and ratio_e <= 1.0,
        "formula": (
            f"A = {section_height:.2f}×{section_width:.2f} = {A:.3f} m²；"
            f"e₀ = M/N = {e0:.4f} m（限值 0.3h = {e_limit:.4f} m）；"
            f"N_u = fcd·A = {N_u:,.0f} kN，"
            f"偏心折减 φ={phi:.3f} → {N_u_ecc:,.0f} kN"
        ),
        "note": (
            f"轴力 {N:,.0f} kN，弯矩 {M:,.0f} kN·m，"
            f"偏心距 {e0*1000:.1f} mm。"
            + ("偏心距超限，应按钢筋混凝土拱配筋。"
               if ratio_e > 1.0 else "偏心距在允许范围。")
        ),
    }
