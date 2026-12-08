"""
图纸参数化

背景
────
自动生成的图纸是「合理推定」，但工程师往往需要按实际情况调整：
    · 梁高不是 2.0m 而是 2.2m
    · 支座不用推定规格，而用厂家实际型号
    · 伸缩缝要按实测温度范围调整
    · 钢筋直径偏好不同（有人喜欢大直径少根数）

本模块把这些参数抽出来，允许覆盖图纸生成时的推定值。

设计原则
────────
    · 所有参数可选（不填则用推定值）
    · 参数分「几何」「构造」「材料」「出图」四类
    · 每个参数记录来源（自动推定 / 用户指定），图纸上标注
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, Any

from app.models.bridge import BridgeDesignRequest


@dataclass
class DrawingParams:
    """
    图纸生成参数（全部可选，None 表示用推定值）

    使用方式：
        params = DrawingParams(
            girderHeight=2200,       # 覆盖梁高
            bearingSpec="350x400x84", # 覆盖支座规格
            expansionGap=80,          # 覆盖伸缩缝宽度
        )
    """

    # ── 几何参数 ──
    girderHeight: Optional[float] = None      # 梁高 (mm)
    deckWidth: Optional[float] = None         # 桥面宽 (mm)
    girderSpacing: Optional[float] = None     # 梁间距 (mm)

    # ── 构造参数 ──
    bearingSpec: Optional[str] = None         # 支座规格 "宽x深x高"
    expansionGap: Optional[float] = None      # 伸缩缝宽 (mm)
    cover: Optional[float] = None             # 保护层厚 (mm)

    # ── 配筋参数 ──
    mainBarDiameter: Optional[int] = None     # 主筋直径 (mm)
    stirrupSpacing: Optional[float] = None    # 箍筋间距 (mm)

    # ── 出图参数 ──
    sheet: str = "A2"                          # 图幅
    scaleElevation: Optional[float] = None    # 纵剖面纵向比例
    showTitleBlock: bool = True               # 是否画标题栏


class ParamResolver:
    """
    参数解析器

    把「用户指定值」与「自动推定值」合并，
    并记录每个值的来源（用于在图纸上标注）。
    """

    def __init__(self, request: BridgeDesignRequest, params: DrawingParams):
        self.req = request
        self.p = params
        self.sources: Dict[str, str] = {}

    def resolve(self) -> Dict[str, Any]:
        """解析所有参数，返回最终取值与来源"""
        b = self.req.basicParams

        out: Dict[str, Any] = {}

        # ── 几何 ──
        if self.p.girderHeight is not None:
            out["girderHeight"] = self.p.girderHeight
            self.sources["girderHeight"] = "指定"
        else:
            out["girderHeight"] = float(b.girderHeight or 2.0) * 1000.0
            self.sources["girderHeight"] = "推定"

        if self.p.deckWidth is not None:
            out["deckWidth"] = self.p.deckWidth
            self.sources["deckWidth"] = "指定"
        else:
            out["deckWidth"] = float(b.deckWidth or 12.0) * 1000.0
            self.sources["deckWidth"] = "推定"

        # ── 构造 ──
        if self.p.bearingSpec:
            out["bearingSpec"] = self.p.bearingSpec
            self.sources["bearingSpec"] = "指定"
        else:
            out["bearingSpec"] = None       # 由 DetailDrawing 推定
            self.sources["bearingSpec"] = "推定"

        if self.p.expansionGap is not None:
            out["expansionGap"] = self.p.expansionGap
            self.sources["expansionGap"] = "指定"
        else:
            out["expansionGap"] = None
            self.sources["expansionGap"] = "推定"

        if self.p.cover is not None:
            out["cover"] = self.p.cover
            self.sources["cover"] = "指定"
        else:
            out["cover"] = 60.0
            self.sources["cover"] = "推定"

        # ── 配筋 ──
        if self.p.mainBarDiameter is not None:
            out["mainBarDiameter"] = self.p.mainBarDiameter
            self.sources["mainBarDiameter"] = "指定"
        else:
            out["mainBarDiameter"] = None
            self.sources["mainBarDiameter"] = "推定"

        # ── 出图 ──
        out["sheet"] = self.p.sheet
        out["showTitleBlock"] = self.p.showTitleBlock

        if self.p.scaleElevation is not None:
            out["scaleElevation"] = self.p.scaleElevation
            self.sources["scaleElevation"] = "指定"
        else:
            out["scaleElevation"] = None
            self.sources["scaleElevation"] = "推定"

        return out

    def summary(self) -> Dict[str, Any]:
        """参数摘要（供前端展示哪些是手动指定的）"""
        r = self.resolve()
        return {
            "values": {
                k: v for k, v in r.items()
                if k not in ("showTitleBlock", "sheet")
            },
            "sources": self.sources,
            "overridden": [
                k for k, v in self.sources.items() if v == "指定"
            ],
            "note": (
                "未指定的参数采用自动推定值。"
                "手动指定的参数会在图纸说明中标注「按设计指定」。"
            ),
        }


# ══════════════════════════════════════════════════════════════
# 参数影响说明（供前端提示用户）
# ══════════════════════════════════════════════════════════════

PARAM_DOCS = [
    {
        "key": "girderHeight",
        "label": "主梁梁高",
        "unit": "mm",
        "category": "几何",
        "affects": ["B-01 纵剖面", "B-02 横断面", "B-03 配筋图"],
        "range": [500, 15000],
        "hint": "影响全部图纸的立面与断面尺寸，以及钢筋排布空间",
    },
    {
        "key": "deckWidth",
        "label": "桥面宽度",
        "unit": "mm",
        "category": "几何",
        "affects": ["B-01 纵剖面", "B-02 横断面"],
        "range": [4000, 40000],
        "hint": "决定横断面宽度与梁片数（T 梁按 2.2m 间距自动分片）",
    },
    {
        "key": "bearingSpec",
        "label": "支座规格",
        "unit": "",
        "category": "构造",
        "affects": ["D-01 支座详图"],
        "hint": "格式如 350x400x84（宽×深×高），留空则按反力自动选型",
    },
    {
        "key": "expansionGap",
        "label": "伸缩缝宽度",
        "unit": "mm",
        "category": "构造",
        "affects": ["D-02 伸缩缝详图"],
        "range": [20, 400],
        "hint": "按计算伸缩量取标准值，留空则按跨径自动计算",
    },
    {
        "key": "mainBarDiameter",
        "label": "主筋直径",
        "unit": "mm",
        "category": "配筋",
        "affects": ["B-03 配筋图", "钢筋表"],
        "range": [16, 40],
        "hint": "影响根数与排布层数，留空则按配筋面积自动选（优先大直径）",
    },
    {
        "key": "cover",
        "label": "保护层厚度",
        "unit": "mm",
        "category": "配筋",
        "affects": ["B-03 配筋图"],
        "range": [25, 100],
        "hint": "按环境类别取值，一般 50~60mm",
    },
    {
        "key": "sheet",
        "label": "图幅",
        "unit": "",
        "category": "出图",
        "affects": ["全部图纸"],
        "hint": "A1/A2/A3，影响比例自动选择",
    },
]


def get_param_docs() -> list:
    """返回参数说明（供前端渲染表单）"""
    return PARAM_DOCS
