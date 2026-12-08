"""
施工工期与工序估算模块

根据桥梁参数、施工方法、工程量，估算各工序的合理工期。

计算依据：
- 《公路桥涵施工技术规范》JTG/T 3650-2020
- 常规悬臂浇筑节段周期 7~10 天/节段
- 顶推法 3~5 天/节段
- 支架现浇按混凝土方量与养护期计算

输出用于施工仿真动画的真实进度映射。
"""

import math
from dataclasses import dataclass, field
from typing import List

from app.models.bridge import BridgeDesignRequest


# 施工方法标识
METHOD_NAMES = {
    "cast_in_situ": "支架现浇",
    "cantilever": "悬臂浇筑",
    "precast": "预制拼装",
    "incremental": "顶推法",
    "rotation": "转体法",
}

# 各工序占用的工期比例（按经验分配）
PHASE_RATIOS = {
    "foundation": 0.20,    # 基础工程
    "substructure": 0.15,  # 墩台工程
    "superstructure": 0.50,  # 上部结构
    "deck": 0.10,          # 桥面系
    "finishing": 0.05,     # 附属与验收
}


@dataclass
class Phase:
    """单个施工阶段"""
    key: str
    name: str
    start_day: int
    end_day: int
    duration: int
    progress_start: float   # 占总进度 %
    progress_end: float
    description: str


@dataclass
class Schedule:
    """施工进度计划"""
    method: str
    method_name: str
    total_days: int
    phases: List[Phase] = field(default_factory=list)
    segment_count: int = 0
    segment_days: float = 0.0
    notes: List[str] = field(default_factory=list)


def _get_spans(request: BridgeDesignRequest) -> List[float]:
    """解析跨径布置"""
    b = request.basicParams
    if b.spanType == "custom" and b.customSpans:
        parts = [p.strip() for p in b.customSpans.split("+") if p.strip()]
        try:
            vals = [float(p) for p in parts]
            if vals and all(v > 0 for v in vals):
                return vals
        except ValueError:
            pass
    if b.spanType == "multi" and (b.spanCount or 1) > 1:
        total = b.totalLength or 50.0
        n = b.spanCount or 1
        return [total / n] * n
    return [b.totalLength or 50.0]


def _select_method(request: BridgeDesignRequest) -> str:
    """根据条件选择或推断施工方法"""
    d = request.designRequirements
    methods = d.constructionMethods or []
    if methods:
        # 映射到内部标识
        mapping = {
            "CAST_IN_SITU": "cast_in_situ",
            "CANTILEVER": "cantilever",
            "PRECAST": "precast",
            "INCREMENTAL_LAUNCHING": "incremental",
            "ROTATION": "rotation",
        }
        for m in methods:
            if m in mapping:
                return mapping[m]
            if m in METHOD_NAMES:
                return m

    # 未指定时按跨径与支撑条件推断
    spans = _get_spans(request)
    max_span = max(spans) if spans else 50.0
    support = getattr(d, "temporarySupportCondition", "full")

    if max_span > 100:
        return "cantilever"
    if support == "none":
        return "incremental"
    if max_span > 60:
        return "cantilever"
    return "cast_in_situ"


def estimate_schedule(request: BridgeDesignRequest) -> Schedule:
    """
    估算施工进度计划

    各方法工期计算逻辑：

    支架现浇：
        按混凝土方量 / 日浇筑能力 + 养护期
        日浇筑能力约 150 m³/天，养护 28 天

    悬臂浇筑：
        节段数 = 主跨长度 / 节段长度（3~4m）
        单节段周期 7~10 天（含移篮、绑筋、浇筑、张拉、养护）

    预制拼装：
        预制与吊装并行，按吊装节段数 × 2~3 天

    顶推法：
        按推进长度 / 日进尺（约 15m/天）+ 预制期
    """
    b = request.basicParams
    spans = _get_spans(request)
    max_span = max(spans) if spans else 50.0
    total_length = sum(spans) if spans else 50.0
    width = b.deckWidth or 12.0
    height = b.girderHeight or max_span / 16.0

    # 估算混凝土方量 (m³)
    gtype = b.girderType or "BOX_SINGLE"
    area_k = 0.32 if gtype.startswith("BOX") else 0.26
    section_area = area_k * width * height
    concrete_vol = section_area * total_length

    method = _select_method(request)
    notes = []

    # ── 各方法工期 ──────────────────────────────────────
    if method == "cantilever":
        segment_len = 4.0
        segment_count = max(4, int(max_span / 2 / segment_len) * 2)  # 两侧对称
        segment_days = 8.0 if max_span > 150 else 7.0
        super_days = int(segment_count * segment_days)
        notes.append(
            f"悬臂浇筑：{segment_count} 个节段 × {segment_days:.0f} 天 = {super_days} 天"
        )
        notes.append("建议采用菱形挂篮，对称悬浇，合龙段选择低温时段")

    elif method == "incremental":
        push_rate = 15.0  # m/天
        push_days = int(math.ceil(total_length / push_rate))
        precast_days = int(concrete_vol / 150.0)
        super_days = max(push_days, precast_days) + 20
        segment_count = int(total_length / 15.0)
        segment_days = segment_count and (super_days / segment_count)
        notes.append(f"顶推法：推进 {total_length:.0f}m / {push_rate:.0f}m/天 = {push_days} 天")
        notes.append("顶推期间需控制导梁刚度与临时墩沉降")

    elif method == "precast":
        segment_count = int(total_length / 25.0) + 1
        segment_days = 2.5
        super_days = int(segment_count * segment_days)
        notes.append(f"预制拼装：{segment_count} 个梁段 × {segment_days:.1f} 天 = {super_days} 天")
        notes.append("预制与下部结构可平行作业，需设置存梁场")

    elif method == "rotation":
        super_days = 90
        segment_count = 2
        segment_days = 45.0
        notes.append("转体法：支架现浇 + 转体就位，单次转体约 4~6 小时")
        notes.append("转体前需精确称重配平，控制不平衡力矩")

    else:  # cast_in_situ
        daily_cast = 150.0
        cast_days = int(math.ceil(concrete_vol / daily_cast))
        cure_days = 28
        super_days = cast_days + cure_days
        segment_count = max(1, int(total_length / 20.0))
        segment_days = cast_days / max(segment_count, 1)
        notes.append(
            f"支架现浇：混凝土 {concrete_vol:.0f}m³ / {daily_cast:.0f}m³/天 = {cast_days} 天 + 养护 {cure_days} 天"
        )
        notes.append("满堂支架需预压消除非弹性变形")

    # ── 其他工序工期 ────────────────────────────────────
    pier_count = max(1, len(spans) - 1) + 2  # 桥墩 + 两端桥台
    foundation_days = int(pier_count * 12 + 30)   # 桩基+承台
    substructure_days = int(pier_count * 8 + 20)  # 墩身+盖梁
    deck_days = int(total_length * 0.8 + 20)      # 铺装+护栏+伸缩缝
    finishing_days = 25                            # 荷载试验+验收

    notes.append(f"下部结构：{pier_count} 个墩台，基础 {foundation_days} 天，墩身 {substructure_days} 天")
    notes.append("基础与墩身施工可与上部结构预制部分搭接")

    # ── 汇总 ────────────────────────────────────────────
    # 基础与墩身部分串行，上部结构与桥面系串行
    total_days = foundation_days + substructure_days + super_days + deck_days + finishing_days

    # 生成阶段，进度按天数比例映射
    phase_specs = [
        ("foundation", "基础工程", foundation_days, "桩基、承台施工"),
        ("substructure", "墩台工程", substructure_days, "墩身、盖梁、桥台施工"),
        ("superstructure", "上部结构", super_days, f"{METHOD_NAMES.get(method, method)}主梁施工"),
        ("deck", "桥面系", deck_days, "铺装、护栏、伸缩缝"),
        ("finishing", "交工验收", finishing_days, "荷载试验、资料整理"),
    ]

    phases = []
    cursor = 0
    for key, name, days, desc in phase_specs:
        start_pct = cursor / total_days * 100.0
        cursor += days
        end_pct = cursor / total_days * 100.0
        phases.append(Phase(
            key=key,
            name=name,
            start_day=cursor - days,
            end_day=cursor,
            duration=days,
            progress_start=round(start_pct, 1),
            progress_end=round(end_pct, 1),
            description=desc,
        ))

    return Schedule(
        method=method,
        method_name=METHOD_NAMES.get(method, method),
        total_days=total_days,
        phases=phases,
        segment_count=segment_count,
        segment_days=round(segment_days, 1),
        notes=notes,
    )
