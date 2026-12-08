"""
下部结构数据模型

为什么需要新增这些模型
─────────────────────
原 BridgeBasicParams 只有 pierType / abutmentType / foundationType 三个
字符串字段，没有几何与地质参数——下部结构完全无法计算。

而实际桥梁设计中：
    · 下部结构造价占 30~40%
    · 桥墩稳定性、基础承载力是方案可行性的关键控制因素
    · 地质条件往往决定桥型选择（软土地基不能用大跨连续梁）

本模块定义下部结构所需的完整参数集。

规范依据
────────
    JTG 3363-2019   公路桥涵地基与基础设计规范
    JTG 3362-2018   公路钢筋混凝土及预应力混凝土桥涵设计规范
    JTG D60-2015    公路桥涵设计通用规范
    JTG B01-2014    公路工程技术标准
"""

from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


# ══════════════════════════════════════════════════════════════
# 枚举
# ══════════════════════════════════════════════════════════════

class PierShape(str, Enum):
    """桥墩截面形式"""
    RECTANGULAR = "rectangular"      # 矩形（实体墩）
    ROUND_END = "round_end"          # 圆端形
    CIRCULAR = "circular"            # 圆形
    HOLLOW_RECT = "hollow_rect"      # 空心矩形
    COLUMN = "column"                # 柱式（双柱/多柱）
    WALL = "wall"                    # 薄壁墩
    A_SHAPE = "a_shape"              # A 形墩
    LATTICE = "lattice"              # 格构墩


class FoundationType(str, Enum):
    """基础形式"""
    SPREAD = "spread"                # 扩大基础（明挖）
    PILE = "pile"                    # 桩基础
    BORED_PILE = "bored_pile"        # 钻孔灌注桩
    DRIVEN_PILE = "driven_pile"      # 打入桩
    CAISSON = "caisson"              # 沉井
    PILE_GROUP = "pile_group"        # 群桩


class SoilType(str, Enum):
    """土层类型（按 JTG 3363 分类）"""
    FILL = "fill"                    # 填土
    SILT = "silt"                    # 粉土
    CLAY_SOFT = "clay_soft"          # 软塑黏土
    CLAY_HARD = "clay_hard"          # 硬塑黏土
    SAND_LOOSE = "sand_loose"        # 松散砂
    SAND_MEDIUM = "sand_medium"      # 中密砂
    SAND_DENSE = "sand_dense"        # 密实砂
    GRAVEL = "gravel"                # 砾石
    PEBBLE = "pebble"                # 卵石
    WEATHERED_ROCK = "weathered_rock"  # 强风化岩
    ROCK = "rock"                    # 中风化/微风化岩


class AbutmentType(str, Enum):
    """桥台形式"""
    GRAVITY = "gravity"              # 重力式桥台
    U_SHAPE = "u_shape"              # U 形桥台
    RIB_TYPE = "rib"                 # 肋板式桥台
    COLUMN_TYPE = "column"           # 柱式桥台
    COMBINED = "combined"            # 组合式桥台


# ══════════════════════════════════════════════════════════════
# 土层
# ══════════════════════════════════════════════════════════════

class SoilLayer(BaseModel):
    """
    单个土层

    土层参数取自地质勘察报告的标准贯入/静力触探成果。
    """
    name: str = Field(default="", description="土层名称")
    soilType: SoilType = Field(default=SoilType.CLAY_HARD, description="土层类型")

    thickness: float = Field(default=5.0, ge=0.1, description="层厚 (m)")
    depth: float = Field(default=0.0, ge=0, description="层顶埋深 (m)")

    # 物理指标
    unitWeight: float = Field(default=19.0, description="天然重度 γ (kN/m³)")
    buoyantWeight: Optional[float] = Field(
        default=None, description="浮重度 γ' (kN/m³)，水下时使用")
    voidRatio: Optional[float] = Field(default=0.75, description="孔隙比 e")
    liquidityIndex: Optional[float] = Field(
        default=0.3, description="液性指数 IL")

    # 强度指标
    cohesion: float = Field(default=20.0, description="黏聚力 c (kPa)")
    frictionAngle: float = Field(default=15.0, description="内摩擦角 φ (°)")

    # 变形指标
    compressionModulus: float = Field(
        default=8.0, description="压缩模量 Es (MPa)")
    deformationModulus: Optional[float] = Field(
        default=None, description="变形模量 E0 (MPa)")

    # 桩基参数
    pileSideResistance: float = Field(
        default=40.0, description="钻孔灌注桩桩侧摩阻力标准值 qsik (kPa)")
    pileEndResistance: float = Field(
        default=800.0, description="桩端承载力标准值 qpk (kPa)")
    bearingCapacity: Optional[float] = Field(
        default=None, description="地基承载力基本容许值 [fa0] (kPa)")

    def gamma_eff(self, is_underwater: bool = False) -> float:
        """有效重度"""
        if is_underwater:
            return self.buoyantWeight or (self.unitWeight - 10.0)
        return self.unitWeight


class SoilProfile(BaseModel):
    """
    地质剖面

    从地面向下依次排列的土层。
    """
    layers: List[SoilLayer] = Field(default_factory=list)

    groundElevation: float = Field(
        default=0.0, description="地面高程 (m)，相对基准")
    waterLevel: float = Field(
        default=-1.0, description="地下水位高程 (m)")

    def total_depth(self) -> float:
        return sum(l.thickness for l in self.layers)

    def layer_at_depth(self, depth: float) -> Optional[SoilLayer]:
        """取某深度处的土层"""
        acc = 0.0
        for l in self.layers:
            if acc <= depth < acc + l.thickness:
                return l
            acc += l.thickness
        return self.layers[-1] if self.layers else None

    def effective_weight_above(self, depth: float,
                               water_depth: float = 0.0) -> float:
        """
        某深度以上土层的有效自重应力 (kPa)

        σ_v' = Σ γ_i × h_i（水上）+ Σ γ'_i × h_i（水下）
        """
        sigma = 0.0
        acc = 0.0
        for l in self.layers:
            if acc >= depth:
                break
            top = acc
            bot = min(acc + l.thickness, depth)
            h = bot - top
            if h <= 0:
                acc += l.thickness
                continue

            # 该层中水下的部分
            water_depth = max(water_depth, 0.0)
            if bot <= water_depth:
                # 全在无水区
                sigma += l.unitWeight * h
            elif top >= water_depth:
                # 全在水下
                sigma += l.gamma_eff(True) * h
            else:
                # 跨水位
                h_dry = water_depth - top
                h_sub = bot - water_depth
                sigma += l.unitWeight * h_dry + l.gamma_eff(True) * h_sub
            acc += l.thickness
        return sigma


# ══════════════════════════════════════════════════════════════
# 桥墩
# ══════════════════════════════════════════════════════════════

class PierParams(BaseModel):
    """桥墩几何与材料参数"""
    shape: PierShape = Field(default=PierShape.RECTANGULAR, description="墩身形式")

    # 几何（顺桥向 × 横桥向）
    longitudinalWidth: float = Field(
        default=1.6, ge=0.3, description="顺桥向宽度 (m)")
    transverseWidth: float = Field(
        default=2.2, ge=0.3, description="横桥向宽度 (m)")
    height: float = Field(default=8.0, ge=0.5, description="墩高 (m)")

    # 变截面（可选）
    isTapered: bool = Field(default=False, description="是否变截面")
    topLongitudinalWidth: Optional[float] = Field(
        default=None, description="墩顶顺桥向宽 (m)")
    topTransverseWidth: Optional[float] = Field(
        default=None, description="墩顶横桥向宽 (m)")

    # 空心墩参数
    isHollow: bool = Field(default=False, description="是否空心墩")
    wallThickness: Optional[float] = Field(
        default=None, description="壁厚 (m)", ge=0.2)

    # 柱式墩
    columnCount: int = Field(default=2, ge=1, le=6, description="柱数")
    columnDiameter: Optional[float] = Field(
        default=None, description="柱径 (m)")

    # 材料
    concreteGrade: str = Field(default="C40", description="混凝土强度等级")
    rebarGrade: str = Field(default="HRB400", description="钢筋等级")
    rebarRatio: float = Field(
        default=0.008, ge=0.003, le=0.06, description="纵筋配筋率")

    # 墩帽
    hasCap: bool = Field(default=True, description="是否有墩帽")
    capThickness: float = Field(default=1.2, description="墩帽厚度 (m)")

    def section_area(self) -> float:
        """墩身截面积 (m²)"""
        if self.isHollow and self.wallThickness:
            outer = self.longitudinalWidth * self.transverseWidth
            inner_l = self.longitudinalWidth - 2 * self.wallThickness
            inner_t = self.transverseWidth - 2 * self.wallThickness
            inner = max(0.0, inner_l) * max(0.0, inner_t)
            return max(0.01, outer - inner)
        return self.longitudinalWidth * self.transverseWidth

    def moment_of_inertia(self, axis: str = "transverse") -> float:
        """
        截面惯性矩 (m⁴)

        axis = "transverse"：绕横桥向轴（纵向受弯）
        axis = "longitudinal"：绕顺桥向轴（横向受弯）
        """
        b = (self.longitudinalWidth if axis == "transverse"
             else self.transverseWidth)
        h = (self.transverseWidth if axis == "transverse"
             else self.longitudinalWidth)
        if self.isHollow and self.wallThickness:
            t = self.wallThickness
            b_in = max(0.0, b - 2 * t)
            h_in = max(0.0, h - 2 * t)
            return (b * h ** 3 - b_in * h_in ** 3) / 12.0
        return b * h ** 3 / 12.0

    def section_modulus(self, axis: str = "transverse") -> float:
        """截面模量 (m³)"""
        h = (self.transverseWidth if axis == "transverse"
             else self.longitudinalWidth)
        return self.moment_of_inertia(axis) / (h / 2.0)


class AbutmentParams(BaseModel):
    """桥台参数"""
    type: AbutmentType = Field(default=AbutmentType.RIB_TYPE, description="桥台形式")
    height: float = Field(default=6.0, ge=1.0, description="台高 (m)")
    width: float = Field(default=12.0, description="台身横向宽度 (m)")
    longitudinalLength: float = Field(
        default=3.0, description="台身顺桥向长度 (m)")
    concreteGrade: str = Field(default="C30")


# ══════════════════════════════════════════════════════════════
# 基础
# ══════════════════════════════════════════════════════════════

class FoundationParams(BaseModel):
    """基础参数"""
    type: FoundationType = Field(
        default=FoundationType.BORED_PILE, description="基础形式")

    # 扩大基础
    spreadLength: Optional[float] = Field(
        default=None, description="扩大基础长度 (m)")
    spreadWidth: Optional[float] = Field(
        default=None, description="扩大基础宽度 (m)")
    spreadThickness: float = Field(
        default=1.5, description="扩大基础厚度 (m)")
    embedmentDepth: float = Field(
        default=2.0, description="埋置深度 (m)")

    # 桩基础
    pileDiameter: float = Field(default=1.5, ge=0.5, le=3.5,
                                description="桩径 (m)")
    pileLength: float = Field(default=30.0, ge=5.0, le=120.0,
                              description="桩长 (m)")
    pileCount: int = Field(default=6, ge=1, le=40, description="桩数")
    pileLayout: str = Field(default="2x3", description="桩位布置，如 2x3")
    pileSpacing: Optional[float] = Field(
        default=None, description="桩间距 (m)，默认 3d")

    # 承台
    hasCap: bool = Field(default=True, description="是否有承台")
    capLength: float = Field(default=6.0, description="承台长度 (m)")
    capWidth: float = Field(default=5.0, description="承台宽度 (m)")
    capThickness: float = Field(default=2.0, description="承台厚度 (m)")

    # 沉井
    caissonOuterDiameter: Optional[float] = Field(
        default=None, description="沉井外径 (m)")
    caissonWallThickness: float = Field(
        default=0.8, description="沉井壁厚 (m)")

    concreteGrade: str = Field(default="C30", description="基础混凝土等级")
    rebarGrade: str = Field(default="HRB400")

    def pile_area(self) -> float:
        import math
        return math.pi * self.pileDiameter ** 2 / 4.0

    def pile_perimeter(self) -> float:
        import math
        return math.pi * self.pileDiameter

    def actual_spacing(self) -> float:
        return self.pileSpacing or (3.0 * self.pileDiameter)


# ══════════════════════════════════════════════════════════════
# 荷载
# ══════════════════════════════════════════════════════════════

class SubstructureLoad(BaseModel):
    """
    传到基础顶面的荷载

    由上部结构分析得出，含恒载、活载、制动力、
    温度、风、地震等组合值。
    """
    # 竖向
    verticalDead: float = Field(default=0.0, description="恒载竖向力 (kN)")
    verticalLive: float = Field(default=0.0, description="活载竖向力 (kN)")

    # 水平（顺桥向 / 横桥向）
    horizontalLongitudinal: float = Field(
        default=0.0, description="顺桥向水平力 (kN)")
    horizontalTransverse: float = Field(
        default=0.0, description="横桥向水平力 (kN)")

    # 弯矩
    momentLongitudinal: float = Field(
        default=0.0, description="绕横桥向轴弯矩 (kN·m)")
    momentTransverse: float = Field(
        default=0.0, description="绕顺桥向轴弯矩 (kN·m)")

    # 地震
    seismicLongitudinal: float = Field(
        default=0.0, description="顺桥向地震力 (kN)")
    seismicTransverse: float = Field(
        default=0.0, description="横桥向地震力 (kN)")

    def total_vertical(self) -> float:
        return self.verticalDead + self.verticalLive


# ══════════════════════════════════════════════════════════════
# 汇总参数
# ══════════════════════════════════════════════════════════════

class SubstructureParams(BaseModel):
    """下部结构完整参数"""
    soil: SoilProfile = Field(default_factory=SoilProfile)
    pier: PierParams = Field(default_factory=PierParams)
    abutment: AbutmentParams = Field(default_factory=AbutmentParams)
    foundation: FoundationParams = Field(default_factory=FoundationParams)

    # 环境
    seismicIntensity: str = Field(default="7", description="抗震设防烈度")
    siteCategory: str = Field(default="II", description="场地类别")
    scourDepth: float = Field(default=0.0, description="一般冲刷深度 (m)")
    localScourDepth: float = Field(
        default=0.0, description="局部冲刷深度 (m)")

    def total_scour(self) -> float:
        return self.scourDepth + self.localScourDepth


# ══════════════════════════════════════════════════════════════
# 默认地质剖面（无勘察资料时的保守假定）
# ══════════════════════════════════════════════════════════════

def default_soil_profile() -> SoilProfile:
    """
    默认地质剖面

    用于用户未提供勘察资料时的初步估算。
    **必须**提示用户：实际工程应以勘察报告为准。
    """
    return SoilProfile(
        groundElevation=0.0,
        waterLevel=-1.5,
        layers=[
            SoilLayer(
                name="①填土", soilType=SoilType.FILL,
                thickness=1.5, depth=0.0,
                unitWeight=18.0, cohesion=5.0, frictionAngle=10.0,
                compressionModulus=3.0, bearingCapacity=80.0,
                pileSideResistance=20.0, pileEndResistance=0.0,
            ),
            SoilLayer(
                name="②粉质黏土", soilType=SoilType.CLAY_HARD,
                thickness=6.0, depth=1.5,
                unitWeight=19.5, cohesion=25.0, frictionAngle=14.0,
                compressionModulus=8.0, bearingCapacity=180.0,
                pileSideResistance=45.0, pileEndResistance=0.0,
            ),
            SoilLayer(
                name="③中密砂", soilType=SoilType.SAND_MEDIUM,
                thickness=8.0, depth=7.5,
                unitWeight=20.0, cohesion=0.0, frictionAngle=30.0,
                compressionModulus=15.0, bearingCapacity=280.0,
                pileSideResistance=60.0, pileEndResistance=0.0,
            ),
            SoilLayer(
                name="④硬塑黏土", soilType=SoilType.CLAY_HARD,
                thickness=10.0, depth=15.5,
                unitWeight=20.0, cohesion=45.0, frictionAngle=18.0,
                compressionModulus=18.0, bearingCapacity=350.0,
                pileSideResistance=75.0, pileEndResistance=0.0,
            ),
            SoilLayer(
                name="⑤强风化岩", soilType=SoilType.WEATHERED_ROCK,
                thickness=15.0, depth=25.5,
                unitWeight=22.0, cohesion=60.0, frictionAngle=32.0,
                compressionModulus=60.0, bearingCapacity=800.0,
                pileSideResistance=120.0, pileEndResistance=2500.0,
            ),
        ],
    )
