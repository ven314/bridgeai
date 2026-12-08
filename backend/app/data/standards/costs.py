"""
工程材料价格库

支持按地区配置材料价格，用于造价估算与优化目标计算。

价格单位：
- 混凝土：元/m³
- 钢筋、预应力钢绞线：元/t
- 模板、人工：元/m² 或元/m³

数据来源：典型公路工程造价水平（2024-2025），实际项目应按当地造价信息调整。
"""

from typing import Dict, Optional


# ── 地区材料价格 ────────────────────────────────────────────
# 混凝土价格 (元/m³)
REGIONAL_PRICES: Dict[str, Dict[str, float]] = {
    "default": {
        "name": "全国平均",
        "concrete": 600.0,
        "rebar": 5500.0,
        "prestress": 18000.0,
        "formwork": 120.0,       # 模板 元/m²
        "labor": 320.0,          # 人工 元/工日
    },
    "east": {
        "name": "华东地区（沪苏浙）",
        "concrete": 720.0,
        "rebar": 5900.0,
        "prestress": 19500.0,
        "formwork": 145.0,
        "labor": 380.0,
    },
    "south": {
        "name": "华南地区（粤闽桂）",
        "concrete": 690.0,
        "rebar": 5750.0,
        "prestress": 19000.0,
        "formwork": 138.0,
        "labor": 365.0,
    },
    "north": {
        "name": "华北地区（京津冀）",
        "concrete": 640.0,
        "rebar": 5600.0,
        "prestress": 18500.0,
        "formwork": 130.0,
        "labor": 345.0,
    },
    "central": {
        "name": "华中地区（豫鄂湘）",
        "concrete": 590.0,
        "rebar": 5450.0,
        "prestress": 17800.0,
        "formwork": 118.0,
        "labor": 310.0,
    },
    "west": {
        "name": "西部地区（川渝云贵陕甘）",
        "concrete": 560.0,
        "rebar": 5350.0,
        "prestress": 17500.0,
        "formwork": 112.0,
        "labor": 295.0,
    },
    "northeast": {
        "name": "东北地区（辽吉黑）",
        "concrete": 610.0,
        "rebar": 5550.0,
        "prestress": 18200.0,
        "formwork": 125.0,
        "labor": 330.0,
    },
}


def get_prices(region: Optional[str] = None) -> Dict[str, float]:
    """
    获取指定地区的材料价格

    参数：
        region: 地区标识（east/south/north/central/west/northeast/default）
                为 None 或未知值时返回全国平均价格

    返回：
        含 concrete / rebar / prestress / formwork / labor 的字典
    """
    if region and region in REGIONAL_PRICES:
        return dict(REGIONAL_PRICES[region])
    return dict(REGIONAL_PRICES["default"])


def list_regions() -> list:
    """列出所有可选地区"""
    return [
        {"key": k, "name": v["name"], "concrete": v["concrete"], "rebar": v["rebar"]}
        for k, v in REGIONAL_PRICES.items()
    ]


# ── 结构类型的单位造价参考 (万元/m²) ────────────────────────
#
# 数据校核（实测修正）
# ────────────────────
# 原值偏高约 40~60%，导致 12m×90m 的连续梁桥算出 1304 万元
# （12075 元/m²），而工程实际约 430~860 万元（4000~8000 元/m²）。
#
# 现按 2020~2024 年公路桥梁综合造价水平修正：
#   · 简支 T 梁桥（常规跨径）      4500~6500 元/m²
#   · 连续梁桥                    5500~8000 元/m²
#   · 刚构桥                      7000~10000 元/m²
#   · 斜拉桥                      12000~20000 元/m²
#   · 悬索桥                      15000~25000 元/m²
#   · 拱桥                        8000~14000 元/m²
#
# 单位：万元/m²（桥面面积口径，含上下部结构）
BRIDGE_TYPE_UNIT_COST = {
    "SIMPLY_SUPPORTED": 0.55,   # 5500 元/m²
    "CONTINUOUS": 0.68,         # 6800 元/m²
    "RIGID_FRAME": 0.85,        # 8500 元/m²
    "CABLE_STAYED": 1.60,       # 16000 元/m²
    "SUSPENSION": 2.00,         # 20000 元/m²
    "ARCH": 1.10,               # 11000 元/m²
}


# 跨径对单位造价的影响系数（大跨径施工难度上升）
def span_cost_factor(span: float) -> float:
    """
    跨径修正系数

    ⚠ 参数含义（实测修正）
    ─────────────────────
    span 必须是**单跨跨径**（main span），不是桥梁总长。

    调用方踩过的坑：传入 90m（3×30m 桥的总长）而非 30m（单跨），
    得到 1.15 的修正系数，使造价虚高 15%。

    正确用法：
        spans = [30, 30, 30] → span_cost_factor(max(spans))  # 用 30
        错误：span_cost_factor(sum(spans))                    # 用 90

    < 20m   : 0.90
    20-40m  : 1.00（最常规，预制 T 梁/箱梁）
    40-60m  : 1.12
    60-100m : 1.28
    100-200m: 1.45
    > 200m  : 1.65
    """
    if span < 20:
        return 0.90
    if span <= 40:
        return 1.00
    if span <= 60:
        return 1.12
    if span <= 100:
        return 1.28
    if span <= 200:
        return 1.45
    return 1.65


def main_span(spans) -> float:
    """
    取单跨跨径（用于造价修正）

    为什么单独提供这个函数
    ─────────────────────
    span_cost_factor 的语义是「单跨跨径」，但调用方经常误传总长。
    提供本函数统一从跨径列表取最大值，避免各处重复出错。
    """
    if not spans:
        return 30.0
    if isinstance(spans, (int, float)):
        return float(spans)
    return float(max(spans))

