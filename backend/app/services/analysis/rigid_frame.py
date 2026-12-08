"""
刚构桥专用分析（基于杆系有限元）

为什么需要
──────────
刚构桥墩梁固结，是**超静定框架结构**，与连续梁的本质区别：

    连续梁：梁与墩通过支座连接，可传递竖向力与水平力，
            但不能传递弯矩 → 温度变形自由

    刚构桥：梁与墩固结，能传递弯矩与剪力
            → 温度、收缩、混凝土徐变产生**次内力**
            → 墩身参与梁的受力（框架作用）

用梁模型分析刚构桥会漏掉：
    · 墩梁节点的弯矩分配（节点弯矩不为 0）
    · 温度引起的水平力与墩身弯矩
    · 墩身对梁的弹性支承作用（减小梁的跨中弯矩）

用梁模型算出的错误：
    120m 三跨刚构，软件算出主梁弯矩 673,259 kN·m
    而实际框架分析应显著小于此（墩参与分担）

建模方法
────────
把全桥建成三维框架：
    · 主梁：沿桥纵向的梁单元链
    · 桥墩：竖向梁单元，与梁**共用节点**（固结）
    · 墩底：固结约束

荷载：
    · 梁上竖向均布荷载（恒载 + 活载）
    · 温度：整体升温 → 梁伸长 → 墩顶位移 → 墩身内力

输出：
    · 主梁弯矩（应小于梁模型）
    · 墩顶/墩底弯矩（框架作用的关键）
    · 墩顶水平位移（温度效应）
"""

import math
from typing import Dict, Any, List, Optional

from app.services.analysis.frame_solver import FrameModel


# 材料
CONCRETE_EC = {
    "C30": 3.00e7, "C40": 3.25e7, "C50": 3.45e7, "C60": 3.60e7,
}   # kPa


def analyze_rigid_frame(
    spans: List[float],
    deck_width: float = 12.0,
    girder_height: float = 2.5,
    pier_height: float = 20.0,
    pier_width: float = 2.0,
    pier_depth: float = 3.0,
    q_dead: float = 250.0,
    q_live: float = 40.0,
    delta_temp: float = 25.0,
    concrete_grade: str = "C50",
    n_seg_per_span: int = 8,
) -> Dict[str, Any]:
    """
    刚构桥框架分析

    参数：
        spans          : 跨径数组 [L1, L2, ...] m
        deck_width     : 桥面宽 m
        girder_height  : 梁高 m
        pier_height    : 墩高 m
        pier_width     : 墩顺桥向宽 m
        pier_depth     : 墩横桥向深 m
        q_dead         : 恒载集度 kN/m
        q_live         : 活载集度 kN/m
        delta_temp     : 温度变化 ℃
        n_seg_per_span : 每跨划分单元数

    返回：主梁与桥墩的弯矩、位移、内力
    """
    E = CONCRETE_EC.get(concrete_grade, 3.45e7)
    G = E / (2.0 * 1.2)   # ν = 0.2

    n_span = len(spans)
    total_length = sum(spans)

    # ── 截面特性 ──
    # 主梁（箱梁简化）
    A_g = 0.09 * deck_width * girder_height + 0.25 * deck_width
    I_g = deck_width * girder_height ** 3 / 12 * 0.45
    J_g = I_g * 1.6 ** 2

    # 墩身（矩形）
    A_p = pier_width * pier_depth
    I_p_long = pier_depth * pier_width ** 3 / 12   # 顺桥向弯曲
    I_p_trans = pier_width * pier_depth ** 3 / 12  # 横桥向弯曲
    J_p = I_p_long + I_p_trans

    # ── 建模 ──
    m = FrameModel()

    # 1. 主梁节点（沿 x 轴，z = pier_height 高度）
    deck_z = pier_height
    beam_nodes: List[int] = []
    x = 0.0

    span_node_ranges = []
    for si, L in enumerate(spans):
        start_idx = len(beam_nodes)
        for k in range(n_seg_per_span + (1 if si == n_span - 1 else 0)):
            node = m.add_node(x, 0, deck_z)
            beam_nodes.append(node)
            x += L / n_seg_per_span
        span_node_ranges.append((start_idx, len(beam_nodes) - 1))

    # 2. 主梁单元
    for i in range(len(beam_nodes) - 1):
        m.add_element(beam_nodes[i], beam_nodes[i+1],
                      E, A_g, G, J_g, I_g, I_g,
                      q=(0, 0, -(q_dead + q_live)))

    # 3. 桥墩（每个梁跨分界点下方）
    pier_x_positions = []
    acc = 0.0
    pier_x_positions.append(0.0)   # 起点桥台
    for L in spans:
        acc += L
        pier_x_positions.append(acc)

    pier_nodes_bottom = []
    pier_nodes_top = []

    for i, px in enumerate(pier_x_positions):
        # 找该位置对应的梁节点
        # 起点和终点的梁节点是 beam_nodes[0] 和 beam_nodes[-1]
        if i == 0:
            top_node = beam_nodes[0]
        elif i == len(pier_x_positions) - 1:
            top_node = beam_nodes[-1]
        else:
            # 中间墩：找跨分界处的梁节点
            idx = sum(n_seg_per_span for _ in range(i))
            top_node = beam_nodes[idx]

        # 墩底节点（固结）
        bottom = m.add_node(px, 0, 0, fix=[True]*6)

        # 墩身方向：从下往上，局部 z 轴应沿杆轴
        # 用 ref=(0,1,0) 定义局部 y
        m.add_element(bottom, top_node, E, A_p, G, J_p,
                      I_p_long, I_p_trans, q=(0, 0, 0))

        pier_nodes_bottom.append(bottom)
        pier_nodes_top.append(top_node)

    # 4. 求解（无温度）
    info = m.solve()

    # ── 结果提取 ──
    # 主梁最大弯矩（绕 y 轴，即竖向弯曲）
    beam_moments = []
    for i in range(len(beam_nodes) - 1):
        my1, my2 = m.element_moment_y(i)
        beam_moments.extend([abs(my1), abs(my2)])

    # 墩身弯矩
    pier_moments = []
    pier_axials = []
    n_beam_elem = len(beam_nodes) - 1
    for i in range(n_beam_elem, len(m.elements)):
        my1, my2 = m.element_moment_y(i)
        pier_moments.extend([abs(my1), abs(my2)])
        pier_axials.append(abs(m.element_axial(i)))

    # 梁的最大挠度
    max_defl = 0.0
    for node in beam_nodes:
        d = m.node_displacement(node)
        max_defl = max(max_defl, abs(d[2]))

    # 墩顶水平位移（温度分析前为 0）
    max_pier_disp = 0.0
    for nd in pier_nodes_top:
        d = m.node_displacement(nd)
        max_pier_disp = max(max_pier_disp, abs(d[0]))

    # ── 温度效应：施加等效温度荷载 ──
    # 温度升高使梁伸长，可用「等效轴向力」模拟：
    #   N_eq = α·ΔT·E·A（受压，但实际是梁想伸长被约束）
    # 更直观：在梁端施加等效膨胀力
    temp_result = _temperature_effect(
        spans, deck_width, girder_height, pier_height,
        pier_width, pier_depth, q_dead, q_live, delta_temp,
        concrete_grade, n_seg_per_span, E, G, A_g, I_g, J_g,
        A_p, I_p_long, I_p_trans, J_p,
    )

    # ── 与梁模型对比 ──
    # 梁模型（简支/连续）的跨中弯矩
    M_beam_model = (q_dead + q_live) * max(spans) ** 2 / 8

    return {
        "summary": {
            "spans": spans,
            "totalLength": round(total_length, 1),
            "nSpan": n_span,
            "nPier": len(pier_x_positions),
            "pierHeight": pier_height,
            "maxBeamMoment": round(max(beam_moments) if beam_moments else 0, 1),
            "maxPierMoment": round(max(pier_moments) if pier_moments else 0, 1),
            "maxPierAxial": round(max(pier_axials) if pier_axials else 0, 1),
            "maxBeamDeflection": round(max_defl * 1000, 2),
            "maxPierDisplacement": round(max_pier_disp * 1000, 3),
            "M_beamModel": round(M_beam_model, 1),
            "frameReduction": round(
                (1 - max(beam_moments) / M_beam_model) * 100, 1)
                if M_beam_model > 0 and beam_moments else 0,
            "tempDisplacement": temp_result.get("maxDisplacement", 0),
            "tempPierMoment": temp_result.get("maxPierMoment", 0),
            "temperature": temp_result,
        },
        "beam": {
            "maxMoment": round(max(beam_moments) if beam_moments else 0, 1),
            "maxDeflection": round(max_defl * 1000, 2),
            "nElement": n_beam_elem,
        },
        "pier": {
            "maxMoment": round(max(pier_moments) if pier_moments else 0, 1),
            "maxAxial": round(max(pier_axials) if pier_axials else 0, 1),
            "maxDisplacement": round(max_pier_disp * 1000, 3),
            "nPier": len(pier_x_positions),
        },
        "temperature": temp_result,
        "method": "三维杆系有限元（墩梁固结框架模型）",
        "note": (
            f"刚构桥按框架建模，{n_span} 跨 {len(pier_x_positions)} 墩，"
            f"墩梁固结。主梁最大弯矩 {max(beam_moments) if beam_moments else 0:,.0f} kN·m，"
            f"墩身最大弯矩 {max(pier_moments) if pier_moments else 0:,.0f} kN·m。"
            f"温度 {delta_temp}℃ 产生墩顶位移 "
            f"{temp_result.get('maxDisplacement', 0):.2f} mm。"
        ),
        "limitations": [
            "未考虑混凝土收缩徐变的时间效应（仅用弹性模量折减）。",
            "未做预应力等效荷载（刚构桥通常为预应力结构）。",
            "温度采用均匀温变，未含温度梯度。",
            "未考虑墩身塑性铰与延性（抗震需单独验算）。",
            "详细设计应采用 Midas Civil 等专用软件做全桥仿真。",
        ],
    }


def _temperature_effect(
    spans, deck_width, girder_height, pier_height,
    pier_width, pier_depth, q_dead, q_live, delta_temp,
    concrete_grade, n_seg, E, G, A_g, I_g, J_g,
    A_p, I_p_long, I_p_trans, J_p,
) -> Dict[str, Any]:
    """
    温度效应的**框架有限元**分析

    ⚠ 初版的问题
    ────────────
    初版用简化公式：
        H = 自由膨胀量 × 总刚度
        Δ = 自由膨胀量
    导致「墩顶位移恒等于自由膨胀量 30mm」，与实际不符——
    实际墩会变形，位移应小于自由膨胀量（因为墩允许部分位移）。

    正确做法：**把温度当作荷载施加到框架模型上求解**

    实现
    ────
    温度均匀升高 ΔT 使梁想伸长 α·ΔT·L。
    在有限元中，这等效为**梁的轴向初应变**，产生轴向力：

        N_temp = α·ΔT·E·A    （受压）

    但更直观的实现：
        在梁的两端施加「等效膨胀力」——即让梁自由伸长所需的力
        然后由框架约束它

    工程简化（本实现采用）：
        ① 建框架模型（梁+墩，墩底固结）
        ② 在梁的每个单元施加**轴向温度荷载**
        ③ 求解，得到墩顶位移与墩身内力

    梁单元轴向温度荷载的等效节点力：
        f_axial = -α·ΔT·E·A  （两端各一半，方向使梁压缩）
        即每个节点 f = ±α·ΔT·E·A/2

    这样求解后，墩顶位移是框架的真实响应：
        · 柔墩 → 位移大（接近自由膨胀）
        · 刚墩 → 位移小（约束强）→ 墩身弯剂大
    """
    alpha = 1.0e-5

    # ── 建框架模型 ──
    m = FrameModel()
    n_span = len(spans)

    deck_z = pier_height
    beam_nodes: List[int] = []
    x = 0.0

    for si, L in enumerate(spans):
        cnt = n_seg + (1 if si == n_span - 1 else 0)
        for k in range(cnt):
            beam_nodes.append(m.add_node(x, 0, deck_z))
            x += L / n_seg

    # 梁单元（无竖向荷载，只算温度效应）
    for i in range(len(beam_nodes) - 1):
        m.add_element(beam_nodes[i], beam_nodes[i+1],
                      E, A_g, G, J_g, I_g, I_g, q=(0, 0, 0))

    # 桥墩
    pier_positions = [0.0]
    acc = 0.0
    for L in spans:
        acc += L
        pier_positions.append(acc)

    for i, px in enumerate(pier_positions):
        if i == 0:
            top = beam_nodes[0]
        elif i == len(pier_positions) - 1:
            top = beam_nodes[-1]
        else:
            idx = sum(n_seg for _ in range(i))
            top = beam_nodes[idx]

        bottom = m.add_node(px, 0, 0, fix=[True] * 6)
        m.add_element(bottom, top, E, A_p, G, J_p,
                      I_p_long, I_p_trans, q=(0, 0, 0))

    # ── 施加温度等效荷载 ──
    #
    # 梁单元轴向温度荷载：等效节点力
    #   f = α·ΔT·E·A （沿杆轴，方向使梁"想要"伸长）
    #
    # 施加方式：在每个梁单元的起点和终点施加相反的轴向力
    # 更简单：直接在梁两端施加「膨胀力」
    #
    # 这里用标准做法：温度应变 ε0 = α·ΔT
    # 等效节点力 f_axial = -E·A·ε0（局部坐标，两端同向压缩）
    N_temp = alpha * delta_temp * E * A_g   # kN

    # 在梁的每个节点施加：除首末节点外，轴向力相互抵消
    # 有效的是首末节点各受 ±N_temp
    m.add_node_load(beam_nodes[0], [-N_temp, 0, 0, 0, 0, 0])
    m.add_node_load(beam_nodes[-1], [N_temp, 0, 0, 0, 0, 0])

    info = m.solve()

    # ── 结果 ──
    max_disp = 0.0
    for nd in beam_nodes:
        d = m.node_displacement(nd)
        max_disp = max(max_disp, abs(d[0]))

    # 墩身弯矩
    n_beam_elem = len(beam_nodes) - 1
    pier_moments = []
    for i in range(n_beam_elem, len(m.elements)):
        my1, my2 = m.element_moment_y(i)
        pier_moments.extend([abs(my1), abs(my2)])

    # 墩顶水平力（反力之和）
    total_H = sum(abs(r["reaction"][0]) for r in info["reactions"]) / 2

    free_expansion = alpha * delta_temp * sum(spans) * 1000   # mm

    return {
        "deltaTemp": delta_temp,
        "freeExpansion": round(free_expansion, 3),
        "maxDisplacement": round(max_disp * 1000, 3),
        "releaseRatio": round(max_disp * 1000 / free_expansion * 100, 1)
                        if free_expansion > 0 else 0,
        "totalHorizontalForce": round(total_H, 1),
        "forcePerPier": round(total_H / len(pier_positions), 1),
        "maxPierMoment": round(max(pier_moments) if pier_moments else 0, 1),
        "axialTempForce": round(N_temp, 1),
        "note": (
            f"温度升高 {delta_temp}℃，全桥自由伸长 {free_expansion:.2f} mm；"
            f"框架约束后墩顶位移 {max_disp*1000:.2f} mm"
            f"（释放 {max_disp*1000/free_expansion*100:.1f}%）；"
            f"总水平力 {total_H:,.0f} kN，墩身最大弯矩 "
            f"{max(pier_moments) if pier_moments else 0:,.0f} kN·m。"
        ),
        "isSimplified": False,
    }
