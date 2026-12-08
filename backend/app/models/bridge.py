from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum

# ── 枚举类型 ──────────────────────────────────────────────────

class SpanType(str, Enum):
    SINGLE = "single"
    MULTI = "multi"
    CUSTOM = "custom"

class GirderHeightMode(str, Enum):
    AUTO = "auto"
    MANUAL = "manual"

class PavementType(str, Enum):
    ASPHALT = "asphalt"
    CONCRETE = "concrete"

class PrestressType(str, Enum):
    STRAND = "strand"
    WIRE = "wire"
    BAR = "bar"

class LaneReductionMode(str, Enum):
    AUTO = "auto"
    MANUAL = "manual"

class TemperatureGradientMode(str, Enum):
    AUTO = "auto"
    CUSTOM = "custom"

class TemporarySupportCondition(str, Enum):
    FULL = "full"
    PARTIAL = "partial"
    NONE = "none"

class MaterialPriceMode(str, Enum):
    DEFAULT = "default"
    CUSTOM = "custom"

# ── 子模型 ──────────────────────────────────────────────────

class ProjectInfo(BaseModel):
    projectName: str = Field(..., description="项目名称")
    location: str = Field(..., description="项目位置")
    designCompany: Optional[str] = Field(None, description="设计单位")

class BridgeBasicParams(BaseModel):
    totalLength: Optional[float] = Field(None, description="桥梁总长/跨径(m)")
    spanType: SpanType = Field(SpanType.SINGLE, description="跨径布置类型")
    spanCount: Optional[int] = Field(None, description="跨数")
    customSpans: Optional[str] = Field(None, description="自定义跨径布置，如30+50+30")
    calculatedSpan: Optional[float] = Field(None, description="计算跨径(m)")
    bridgeType: Optional[List[str]] = Field(None, description="桥型")
    aiRecommend: bool = Field(False, description="是否由AI推荐桥型")
    girderType: Optional[str] = Field(None, description="梁型")
    boxCells: Optional[int] = Field(None, description="箱室数")
    pierType: Optional[str] = Field(None, description="桥墩类型")
    abutmentType: Optional[str] = Field(None, description="桥台类型")
    foundationType: Optional[str] = Field(None, description="基础类型")
    girderHeightMode: GirderHeightMode = Field(GirderHeightMode.AUTO, description="梁高设置方式")
    girderHeight: Optional[float] = Field(None, description="梁高(m)")
    deckWidth: Optional[float] = Field(None, description="桥面宽度(m)")
    laneCount: Optional[int] = Field(None, description="车道数")
    sidewalkWidth: Optional[float] = Field(None, description="单侧人行道宽(m)")
    cantileverLength: Optional[float] = Field(None, description="悬臂长度(m)")

    # ── 荷载横向分布 ────────────────────────────────────────
    # 缺省由程序按规范自动计算（杠杆法/偏心压力法/刚接板梁法）。
    # 实际工程中有时需按实测或专门分析结果指定，故提供手动覆盖：
    girdersCount: Optional[int] = Field(
        None, description="主梁片数（缺省按桥宽自动推定）"
    )
    girderSpacing: Optional[float] = Field(
        None, description="主梁间距(m)（缺省按桥宽/梁数）"
    )
    transverseMethod: Optional[str] = Field(
        None,
        description="横向分布计算方法：auto / lever / eccentric / rigid",
    )
    transverseEtaMoment: Optional[float] = Field(
        None, ge=0.0, le=1.0,
        description="跨中弯矩横向分布系数（手动指定，覆盖计算值）",
    )
    transverseEtaShear: Optional[float] = Field(
        None, ge=0.0, le=1.0,
        description="支点剪力横向分布系数（手动指定，覆盖计算值）",
    )

class MaterialParams(BaseModel):
    mainGirderConcrete: str = Field("C50", description="主梁混凝土强度等级")
    pierConcrete: str = Field("C35", description="桥墩混凝土强度等级")
    pavementType: PavementType = Field(PavementType.ASPHALT, description="铺装类型")
    pavementThickness: Optional[float] = Field(10.0, description="铺装厚度(cm)")
    rebarGrade: str = Field("HRB400", description="钢筋等级")
    usePrestress: bool = Field(True, description="是否使用预应力")
    prestressType: Optional[PrestressType] = Field(PrestressType.STRAND)
    prestressGrade: Optional[str] = Field(None, description="预应力钢材级别")
    prestressSpec: Optional[str] = Field(None, description="预应力钢材规格")
    structuralSteelGrade: Optional[str] = Field(None, description="结构钢等级")

class LoadParams(BaseModel):
    vehicleLoadGrade: str = Field("HIGHWAY_I", description="汽车荷载等级")
    laneReductionMode: LaneReductionMode = Field(LaneReductionMode.AUTO)
    laneReductionFactor: Optional[float] = Field(None)
    sidewalkLoad: float = Field(3.0, description="人行道荷载(kN/m²)")
    maxTemperature: Optional[float] = Field(None, description="最高温度(°C)")
    minTemperature: Optional[float] = Field(None, description="最低温度(°C)")
    temperatureGradientMode: TemperatureGradientMode = Field(TemperatureGradientMode.AUTO)
    basicWindSpeed: Optional[float] = Field(None, description="基本风速(m/s)")
    terrainCategory: str = Field("B", description="地面粗糙度类别")
    enableStaticWind: bool = Field(True)
    enableDynamicWind: bool = Field(False)
    seismicIntensity: str = Field("7", description="抗震设防烈度")
    siteCategory: str = Field("II", description="场地类别")
    seismicGroup: str = Field("FIRST", description="设计地震分组")
    enableResponseSpectrum: bool = Field(True)
    enableTimeHistory: bool = Field(False)
    enableWaterPressure: bool = Field(False)
    waterVelocity: Optional[float] = Field(None)
    enableIcePressure: bool = Field(False)
    iceThickness: Optional[float] = Field(None)
    enableShipCollision: bool = Field(False)
    waterwayGrade: Optional[str] = Field(None)
    enableBearingFriction: bool = Field(True)

class DesignRequirements(BaseModel):
    designCodes: List[str] = Field(default_factory=lambda: ["JTG_D60", "JTG_3362", "JTG_3360", "JTG_2231"])
    designLife: int = Field(100, description="设计使用年限(年)")
    safetyGrade: int = Field(1, description="安全等级")
    optimizationGoals: List[str] = Field(default_factory=lambda: ["cost"])
    constructionMethods: Optional[List[str]] = Field(None)
    aiRecommendConstruction: bool = Field(False)
    temporarySupportCondition: TemporarySupportCondition = Field(TemporarySupportCondition.FULL)
    constructionDuration: Optional[int] = Field(None, description="施工周期(月)")
    environmentCategory: str = Field("I", description="环境类别")
    hasNavigation: bool = Field(False)
    navigationWaterwayGrade: Optional[str] = Field(None)
    navigationWidth: Optional[float] = Field(None)
    navigationHeight: Optional[float] = Field(None)
    budgetLimit: Optional[float] = Field(None, description="预算上限(万元)")
    useMaterialPriceMode: MaterialPriceMode = Field(MaterialPriceMode.DEFAULT)
    priceRegion: Optional[str] = Field(
        "default",
        description="材料价格地区：default/east/south/north/central/west/northeast",
    )
    customConcretePrice: Optional[float] = Field(None, description="自定义混凝土单价(元/m³)")
    customRebarPrice: Optional[float] = Field(None, description="自定义钢筋单价(元/t)")
    customPrestressPrice: Optional[float] = Field(None, description="自定义预应力单价(元/t)")

# ── 完整设计参数 ──────────────────────────────────────────────────

class BridgeDesignRequest(BaseModel):
    projectInfo: ProjectInfo
    basicParams: BridgeBasicParams
    materialParams: MaterialParams
    loadParams: LoadParams
    designRequirements: DesignRequirements

# ── 分析结果模型 ──────────────────────────────────────────────────

class CheckResult(BaseModel):
    location: str
    demand: float
    capacity: float
    ratio: float
    passed: bool
    message: Optional[str] = None

class LoadEffect(BaseModel):
    location: str
    moment: float
    shear: float
    axial: float = 0.0

class WindResult(BaseModel):
    dragForce: float
    liftForce: float
    moment: float
    passed: bool

class FlutterResult(BaseModel):
    criticalWindSpeed: float
    safetyFactor: float
    passed: bool
    recommendation: Optional[str] = None

class SeismicResult(BaseModel):
    maxDisplacement: float
    maxForce: float
    maxMoment: float
    passed: bool

class ModeShape(BaseModel):
    mode: int
    frequency: float
    period: float
    participationRatio: float
    description: str

class AIRecommendation(BaseModel):
    bridgeType: str
    score: float
    advantages: List[str]
    disadvantages: List[str]
    estimatedCost: float
    constructionDifficulty: int
    aesthetics: int

class AnalysisResponse(BaseModel):
    taskId: str
    status: str
    staticAnalysis: Optional[dict] = None
    capacityCheck: Optional[dict] = None
    windAnalysis: Optional[dict] = None
    seismicAnalysis: Optional[dict] = None
    dynamicCharacteristics: Optional[dict] = None
    aiRecommendations: Optional[List[AIRecommendation]] = None
    recommendations: Optional[List[str]] = None
    estimatedCost: Optional[float] = None
