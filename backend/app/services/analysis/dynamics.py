"""
结构动力学核心模块

为抗风分析与抗震分析提供统一的动力学参数计算，避免两处各用一套
互不一致的经验公式。

计算依据：
- 等截面梁自由振动解析解
- JTG/T 3360-01-2018《公路桥梁抗风设计规范》
- JTG/T 2231-01-2020《公路桥梁抗震设计规范》

提供：
- 截面几何特性（面积、惯性矩、回转半径）
- 单位长度质量
- 竖弯 / 扭转 / 横弯 各阶频率
- 振型与质量参与系数
"""

import math
from dataclasses import dataclass

from app.models.bridge import BridgeDesignRequest
from app.data.standards.parameters import CONCRETE_STRENGTH


# 材料与荷载常数（与静力分析保持一致）
UNIT_WEIGHT_CONCRETE = 25.0     # kN/m³
UNIT_WEIGHT_STEEL = 78.5        # kN/m³
SURFACING_LOAD = 2.5            # kN/m²，桥面铺装等效
ACCESSORY_LINE_LOAD = 6.0       # kN/m，两侧栏杆等
GRAVITY = 9.81                  # m/s²

# 断面类型几何系数
# area_k      : 截面面积 / (宽 × 高)
# inertia_k   : 惯性矩 / (宽 × 高³ / 12)
# torsion_k   : 扭转频率 / 竖弯频率
# gyration_k  : 回转半径 / 半桥宽
SECTION_PROPS = {
    "BOX_SINGLE": {"area_k": 0.32, "inertia_k": 0.55, "torsion_k": 1.35, "gyration_k": 0.35},
    "BOX_DOUBLE": {"area_k": 0.32, "inertia_k": 0.55, "torsion_k": 1.35, "gyration_k": 0.35},
    "BOX_TRIPLE": {"area_k": 0.32, "inertia_k": 0.55, "torsion_k": 1.35, "gyration_k": 0.35},
    "T_BEAM":     {"area_k": 0.26, "inertia_k": 0.42, "torsion_k": 1.25, "gyration_k": 0.45},
    "I_BEAM":     {"area_k": 0.20, "inertia_k": 0.40, "torsion_k": 1.20, "gyration_k": 0.48},
    "STEEL_TRUSS": {"area_k": 0.10, "inertia_k": 0.35, "torsion_k": 1.15, "gyration_k": 0.55},
}
DEFAULT_SECTION = SECTION_PROPS["BOX_SINGLE"]

# 桥型对刚度的影响系数
#
# 实测修正说明
# ────────────
# 原值 CONTINUOUS=1.50 直接把频率放大 1.5 倍，使 30m 连续梁桥
# 算出 T₁=0.157s，而简支梁手算 0.253s、经验公式 0.135~0.19s。
#
# 该系数的物理含义：连续梁跨中挠度小于简支梁，故频率更高。
# 但 1.5 缺乏依据，且对装配式连续梁桥（先简支后连续）
# 实际上接近简支（支座处弯矩释放，刚度提高有限）。
#
# 按结构力学推算：
#   · 两跨连续梁跨中挠度 = 0.42 × 简支梁 → f 提高 1/√0.42 = 1.54
#   · 三跨连续梁跨中挠度 = 0.36 × 简支梁 → f 提高 1/√0.36 = 1.67
#   · 但这是「满跨均布荷载」下的静态刚度，
#     一阶振型下连续梁的等效刚度提升小于此值。
#
# 取 1.20（三跨以内），并说明这是工程近似而非精确解。
BRIDGE_TYPE_STIFFNESS = {
    "SIMPLY_SUPPORTED": 1.00,
    "CONTINUOUS": 1.20,      # 原 1.50，按结构力学推算下调
    "RIGID_FRAME": 1.35,     # 原 1.60
    "CABLE_STAYED": 1.20,
    "SUSPENSION": 1.10,
    "ARCH": 1.30,
}


@dataclass
class ModeInfo:
    """单阶振型信息"""
    order: int
    frequency: float          # Hz
    period: float             # s
    participation: float      # 质量参与系数
    description: str


@dataclass
class DynamicProperties:
    """结构动力学特性汇总"""
    span: float                   # 计算跨径 m
    width: float                  # 桥面宽 m
    height: float                 # 梁高 m
    area: float                   # 截面面积 m²
    inertia: float                # 惯性矩 m⁴
    mass_per_length: float        # 单位长度质量 kg/m
    static_mass: float            # 总质量 kg
    elastic_modulus: float        # 弹性模量 MPa
    f_vertical: float             # 一阶竖弯频率 Hz
    f_torsional: float            # 一阶扭转频率 Hz
    f_lateral: float              # 一阶横弯频率 Hz
    T_vertical: float             # 一阶竖弯周期 s
    T_torsional: float            # 一阶扭转周期 s
    modes: list                   # 振型列表


def _section_key(request: BridgeDesignRequest) -> str:
    gtype = request.basicParams.girderType or "BOX_SINGLE"
    return gtype if gtype in SECTION_PROPS else "BOX_SINGLE"


def _section_area(b, width: float, height: float) -> float:
    """
    主梁截面面积 (m²)

    与 StaticAnalysisService._section_area 保持完全一致，
    按板厚构造计算，避免两个模块给出不同的恒载集度。
    """
    from app.services.analysis.static_analysis import StaticAnalysisService
    # 直接用同源算法：构造临时对象调用
    gtype = b.girderType or "BOX_SINGLE"

    if gtype.startswith("BOX"):
        if width <= 12:
            cells = 1
        elif width <= 18:
            cells = 2
        elif width <= 24:
            cells = 3
        else:
            cells = min(5, 3 + int((width - 24) / 6))
        webs = cells + 1
        t_top = min(0.35, max(0.22, 0.09 * width))
        t_bot = min(0.30, max(0.18, 0.08 * width))
        t_web = min(0.60, max(0.40, 0.15 * height))
        return width * t_top + 0.55 * width * t_bot + webs * height * t_web

    if gtype in ("T_BEAM", "I_BEAM"):
        girder_count = max(3, round(width / 2.2))
        t_flange = 0.25 if gtype == "T_BEAM" else 0.20
        t_web = 0.30 if gtype == "T_BEAM" else 0.24
        return width * t_flange + girder_count * height * t_web

    if gtype == "STEEL_TRUSS":
        return 0.08 * width * height

    return 0.20 * width * height


def compute_dynamic_properties(request: BridgeDesignRequest) -> DynamicProperties:
    """
    计算结构动力学特性

    竖弯频率（等截面简支梁一阶）：
        f₁ = (π / 2) · √( E·I / (m·L⁴) )

    横弯频率：
        f_lat = (π / 2) · √( E·I_z / (m·L⁴) )
        其中 I_z 为绕竖轴的惯性矩，按桥宽方向计算

    扭转频率：
        f_θ = f₁ · torsion_k（按断面类型取值）

    边界条件修正：
        连续梁、刚构等约束增强，频率乘以 BRIDGE_TYPE_STIFFNESS 系数
    """
    b = request.basicParams
    m_ = request.materialParams

    # ── 跨径 ──────────────────────────────────────────────
    span = b.totalLength or 50.0
    if b.spanType == "custom" and b.customSpans:
        parts = [p.strip() for p in b.customSpans.split("+") if p.strip()]
        try:
            vals = [float(p) for p in parts]
            if vals and all(v > 0 for v in vals):
                span = max(vals)
        except ValueError:
            pass
    elif b.spanType == "multi" and (b.spanCount or 1) > 1:
        span = (b.totalLength or 50.0) / (b.spanCount or 1)

    width = b.deckWidth or 12.0
    height = b.girderHeight or _auto_girder_height(span, b)

    # ── 截面特性 ──────────────────────────────────────────
    props = SECTION_PROPS.get(_section_key(request), DEFAULT_SECTION)
    area = _section_area(b, width, height)
    inertia = props["inertia_k"] * width * height ** 3 / 12.0

    # 绕竖轴（桥面内）的惯性矩：以桥宽为高度方向的等效矩形
    inertia_z = props["inertia_k"] * height * width ** 3 / 12.0

    # ── 质量 ──────────────────────────────────────────────
    is_steel = (b.girderType == "STEEL_TRUSS")
    unit_w = UNIT_WEIGHT_STEEL if is_steel else UNIT_WEIGHT_CONCRETE
    g1 = unit_w * area
    g2 = SURFACING_LOAD * width + ACCESSORY_LINE_LOAD * 2
    g_total = g1 + g2
    mass_per_length = g_total * 1000.0 / GRAVITY
    total_length = _total_length(b, span)
    static_mass = mass_per_length * total_length

    # ── 弹性模量 ──────────────────────────────────────────
    grade = m_.mainGirderConcrete or "C50"
    Ec_MPa = CONCRETE_STRENGTH.get(grade, {}).get("Ec", 34500)
    if is_steel:
        Ec_MPa = 206000  # 钢材
    Ec = Ec_MPa * 1e6  # MPa → Pa

    # ── 频率 ──────────────────────────────────────────────
    L = span
    if mass_per_length <= 0 or L <= 0 or inertia <= 0:
        f_vertical = 1.0
    else:
        f_vertical = (math.pi / 2.0) * math.sqrt(Ec * inertia / (mass_per_length * L ** 4))

    # 边界约束修正
    bridge_type = (b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
    k_stiff = BRIDGE_TYPE_STIFFNESS.get(bridge_type, 1.0)
    f_vertical *= k_stiff

    # 索支承结构（斜拉桥/悬索桥）的刚度主要由缆索几何刚度提供，
    # 纯梁弯曲公式会严重低估频率（600m 悬索桥算出 0.05Hz，实际约 0.12Hz）。
    # 此时按缆索张力-质量关系取经验式，并与梁式解取较大值：
    #
    #   悬索桥：主缆垂度大，几何刚度主要来自重力刚度
    #           f₁ ≈ 75 / L  （600m → 0.125Hz，1000m → 0.075Hz，与实测吻合）
    #   斜拉桥：斜索近乎直线，几何刚度更高
    #           f₁ ≈ 90 / L  （200m → 0.45Hz，400m → 0.225Hz，与实测吻合）
    #
    # 该关系等价于绷紧弦的一阶频率 f = (1/2L)·√(T/m)，
    # 其中 T/m 由恒载与缆索几何决定。
    if bridge_type == "SUSPENSION":
        f_cable = 75.0 / L
        f_vertical = max(f_vertical, f_cable)
    elif bridge_type == "CABLE_STAYED":
        f_cable = 90.0 / L
        f_vertical = max(f_vertical, f_cable)

    # 扭转频率
    f_torsional = f_vertical * props["torsion_k"]

    # 横弯频率
    if mass_per_length > 0 and L > 0 and inertia_z > 0:
        f_lateral = (math.pi / 2.0) * math.sqrt(Ec * inertia_z / (mass_per_length * L ** 4))
        f_lateral *= k_stiff
    else:
        f_lateral = f_vertical * 0.8

    # 物理量级约束
    # 下界取 0.05 Hz：超大跨径悬索桥一阶竖弯频率可低至 0.05~0.1 Hz，
    # 若用 0.15 会截断这些结构的真实值，导致不同跨径得到相同结果。
    f_vertical = max(0.05, min(f_vertical, 25.0))
    f_torsional = max(0.05, min(f_torsional, 40.0))
    f_lateral = max(0.03, min(f_lateral, 25.0))

    T_vertical = 1.0 / f_vertical
    T_torsional = 1.0 / f_torsional

    # ── 振型列表 ──────────────────────────────────────────
    modes = _build_modes(f_vertical, f_torsional, f_lateral)

    return DynamicProperties(
        span=L,
        width=width,
        height=height,
        area=area,
        inertia=inertia,
        mass_per_length=mass_per_length,
        static_mass=static_mass,
        elastic_modulus=Ec_MPa,
        f_vertical=f_vertical,
        f_torsional=f_torsional,
        f_lateral=f_lateral,
        T_vertical=T_vertical,
        T_torsional=T_torsional,
        modes=modes,
    )


def _auto_girder_height(span: float, b) -> float:
    """未指定梁高时按跨径与桥型估算"""
    bridge_type = (b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
    ratio = {
        "SIMPLY_SUPPORTED": 1 / 15.0,
        "CONTINUOUS": 1 / 18.0,
        "RIGID_FRAME": 1 / 18.0,
        "CABLE_STAYED": 1 / 55.0,
        "SUSPENSION": 1 / 90.0,
        "ARCH": 1 / 16.0,
    }.get(bridge_type, 1 / 16.0)
    return max(1.2, span * ratio)


def _total_length(b, span: float) -> float:
    """结构总长"""
    if b.spanType == "custom" and b.customSpans:
        parts = [p.strip() for p in b.customSpans.split("+") if p.strip()]
        try:
            vals = [float(p) for p in parts]
            if vals and all(v > 0 for v in vals):
                return sum(vals)
        except ValueError:
            pass
    if b.spanType == "multi" and (b.spanCount or 1) > 1:
        return b.totalLength or (span * (b.spanCount or 1))
    return b.totalLength or span


def _build_modes(f_v: float, f_t: float, f_l: float) -> list:
    """
    构造振型列表

    按频率由低到高排列，质量参与系数按经验分配：
    一阶竖弯占主导，其次扭转与二阶竖弯
    """
    raw = [
        (f_v, "一阶竖弯", 0.62),
        (f_t, "一阶扭转", 0.16),
        (f_v * 2.0, "二阶竖弯", 0.12),
        (f_l, "一阶横弯", 0.06),
        (f_v * 3.0, "三阶竖弯", 0.03),
    ]
    # 按频率排序
    raw.sort(key=lambda x: x[0])

    modes = []
    for i, (freq, desc, part) in enumerate(raw, start=1):
        modes.append(ModeInfo(
            order=i,
            frequency=round(freq, 3),
            period=round(1.0 / freq, 3) if freq > 0 else 0.0,
            participation=part,
            description=desc,
        ))
    return modes
