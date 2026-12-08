"""
经济最优可靠度分析

核心问题
────────
规范规定安全等级一级取 β = 4.2。但这个目标可靠度**经济上是否合理**？
换句话说：

    把 β 定在 4.2，是不是总成本最低的点？

这是可靠度理论中最经典的问题之一（ISO 2394 Annex、Ditlevsen & Madsen）。
答案取决于两个方向的成本：

    · β 提高 → 建设成本 ↑（更多材料）
    · β 提高 → 失效损失 ↓（倒塌风险小）

两者之和的最小值，就是「经济最优可靠度 β_opt」。

数学表达
────────
    C_total(β) = C_build(β) + C_failure(β)

    C_build(β)    = 帕累托前沿给出的最低建设造价
    C_failure(β)  = Pf(β) × C_fail × 折现系数

其中 Pf(β) = Φ(-β)，C_fail = 失效后果（重建+赔偿+交通中断）。

对 β 求导取零：
    dC_build/dβ + dC_failure/dβ = 0

本实现用数值方式（沿帕累托前沿逐点计算总成本）求最小值，
更直观且无需求导。

重要结论
────────
文献（Ellingwood 1987、ISO 2394 附表）的典型结论是：
    · 常规桥梁的经济最优 β 约在 3.0~4.0
    · 规范目标 4.2 往往是「偏安全侧」的选择
    · 对重要工程、失效后果严重时，经济最优 β 会接近或超过规范值

本模块的价值在于：**让这个判断从文献参考变成项目专属的数值**。

安全等级与目标 β
────────────────
JTG 2120-2020 / GB 50153-2008：
    一级（重要桥梁）：延性破坏 4.2，脆性破坏 4.7
    二级（一般桥梁）：延性破坏 3.7，脆性破坏 4.2
    三级（次要桥梁）：延性破坏 3.2，脆性破坏 3.7
"""

import math
from typing import Dict, List, Optional

from app.models.bridge import BridgeDesignRequest
from app.services.optimization.pareto import ParetoFrontier, BETA_REFERENCE
from app.services.lifecycle import (
    LifeCycleCostService, reliability_to_annual_pf, SOCIAL_DISCOUNT_RATE,
    FAILURE_COST_RATIO, TRAFFIC_DELAY_COST,
)


class EconomicOptimalBeta:
    """
    经济最优可靠度分析

    沿帕累托前沿逐点计算「建设成本 + 失效损失现值」的总成本，
    找出总成本最低的可靠指标。
    """

    def __init__(self, request: BridgeDesignRequest):
        self.req = request
        self.b = request.basicParams
        self.d = request.designRequirements

        self.span = self.b.totalLength or 50.0
        self.width = self.b.deckWidth or 12.0
        self.area = self.span * self.width
        self.life = self.d.designLife or 100
        self.rate = SOCIAL_DISCOUNT_RATE

        # 失效后果：按初始造价的倍数（与 lifecycle.py 保持一致）
        self.failure_ratio = FAILURE_COST_RATIO

        self.pareto = ParetoFrontier(request)

        # ── 造价口径 ──
        #
        # 帕累托前沿给出的 cost 只是「主梁材料费」（混凝土 + 普通钢筋），
        # 用于优化对比是对的（可变部分就是这两项），但计算失效损失时
        # 必须用**全桥综合造价**——因为桥梁失效的后果是按整座桥算的，
        # 不是按主梁材料费算的。
        #
        # 若用主梁材料费（实测 23.4 万元）计算，失效损失会是
        # 23.4 × 12 × Pf ≈ 0.0005 万元（几乎为零），
        # 使经济最优分析失去区分度。
        #
        # 因此：失效损失按全桥综合造价计算，建设成本按主梁材料费计算，
        # 两者口径不同但各自正确。输出时明确标注。
        self.full_cost = self._full_bridge_cost()

    # ── 全桥综合造价 ────────────────────────────────────────

    def _full_bridge_cost(self) -> float:
        """
        全桥综合造价（万元）

        与 lifecycle.py 的口径一致：单位面积综合造价 × 桥面面积。
        这是计算失效损失的正确基数（失效后果按整座桥计）。
        """
        try:
            from app.data.standards.costs import (
                BRIDGE_TYPE_UNIT_COST, span_cost_factor,
            )
            btype = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
            unit = BRIDGE_TYPE_UNIT_COST.get(btype, 0.85)
            return self.area * unit * span_cost_factor(main_span(self.spans))
        except Exception:
            # 回退：按 0.85 万元/m² 估算
            return self.area * 0.85

    # ── 主计算 ──────────────────────────────────────────────

    def compute(
        self,
        beta_values: Optional[List[float]] = None,
        h_steps: int = 5,
        bisect_iter: int = 7,
    ) -> dict:
        """
        计算经济最优可靠度

        参数：
            beta_values: 待评估的 β 序列，缺省 2.8~5.6 覆盖决策区间
            h_steps    : 每个 β 下扫描的梁高数
            bisect_iter: 二分迭代次数

        返回：
            · 各 β 下的建设成本、失效损失、总成本
            · 总成本最低点（经济最优 β）
            · 与规范目标的对比结论
        """
        if beta_values is None:
            # 覆盖「可能的经济最优区间」与「规范目标」
            base = self.pareto.opt.beta_target_ultimate
            beta_values = [
                round(max(2.0, base - 1.8), 2),
                round(max(2.2, base - 1.4), 2),
                round(max(2.5, base - 1.0), 2),
                round(max(2.8, base - 0.7), 2),
                round(max(3.1, base - 0.4), 2),
                round(base, 2),
                round(base + 0.5, 2),
                round(base + 1.0, 2),
            ]

        points: List[dict] = []

        for beta in beta_values:
            design = self.pareto._solve_for_target(beta, h_steps, bisect_iter)
            if design is None:
                points.append({
                    "beta": beta,
                    "feasible": False,
                    "buildCost": None,
                    "failureCost": None,
                    "totalCost": None,
                })
                continue

            build_cost = design.cost  # 万元（主梁材料费，优化口径）

            # 失效损失现值
            #
            # 关键：失效损失的基数用**全桥综合造价**，不是主梁材料费。
            # 桥梁失效的后果是整座桥（含墩台、基础、桥面系），
            # 不是单算主梁的混凝土和钢筋。
            annual_pf = reliability_to_annual_pf(beta, self.life)
            annual_pf_capped = min(annual_pf, 1.0 / max(self.life, 1))

            lcc = LifeCycleCostService(
                initial_cost_wan=self.full_cost,   # 全桥综合造价
                design_life=self.life,
                discount_rate=self.rate,
                deck_area_m2=self.area,
                annual_failure_prob=annual_pf_capped,
            ).compute()

            # 从 LCC 结果中提取「失效损失」项
            failure_pv = 0.0
            for item in lcc.get("items", []):
                if "失效" in item["name"]:
                    failure_pv += item["presentValue"]

            # 建设成本用主梁材料费，但为避免口径混淆，
            # 额外给出「全桥综合成本 + 失效损失」的口径
            total = build_cost + failure_pv
            total_full = self.full_cost + failure_pv

            points.append({
                "beta": beta,
                "feasible": True,
                "girderHeight": design.girderHeight,
                "rebarRatio": design.rebarRatio,
                "betaAchieved": design.minBeta,
                "buildCost": round(build_cost, 1),
                "fullBridgeCost": round(self.full_cost, 1),
                "failureCost": round(failure_pv, 4),
                "totalCost": round(total, 3),
                "totalCostFull": round(total_full, 3),
                "annualPf": annual_pf,
                "failureShare": round(
                    failure_pv / total * 100, 3
                ) if total > 0 else 0,
            })

        feasible = [p for p in points if p["feasible"]]

        if not feasible:
            return {
                "feasible": False,
                "message": "无法在给定参数下求得可行设计",
                "points": points,
            }

        # 经济最优点
        optimal = min(feasible, key=lambda p: p["totalCost"])

        # 规范目标点
        code_beta = self.pareto.opt.beta_target_ultimate
        code_point = min(feasible, key=lambda p: abs(p["beta"] - code_beta))

        # 对比结论
        comparison = self._compare(optimal, code_point, feasible)

        return {
            "feasible": True,
            "points": points,
            "optimal": optimal,
            "codeTarget": {
                "beta": code_beta,
                "point": code_point,
            },
            "comparison": comparison,
            "settings": {
                "designLife": self.life,
                "discountRate": self.rate,
                "deckArea": round(self.area, 1),
                "failureRatio": self.failure_ratio,
                "trafficDelayCost": TRAFFIC_DELAY_COST,
            },
            "referenceLines": BETA_REFERENCE,
            "note": (
                "总成本 = 建设成本 + 失效损失现值。"
                "沿帕累托前沿逐点计算，取总成本最低者为经济最优可靠度。"
                "注意：经济最优不等于规范合规——规范规定了最低可靠度，"
                "经济分析结果若低于规范值，仍须按规范执行。"
            ),
        }

    # ── 结论生成 ────────────────────────────────────────────

    def _compare(
        self,
        optimal: dict,
        code_point: dict,
        feasible: List[dict],
    ) -> dict:
        """生成经济最优与规范目标的对比结论"""
        opt_beta = optimal["beta"]
        code_beta = code_point["beta"]
        d_beta = opt_beta - code_beta
        d_cost = optimal["totalCost"] - code_point["totalCost"]

        # 判断关系
        if abs(d_beta) < 0.25:
            verdict = "一致"
            headline = (
                f"经济最优可靠度 β={opt_beta:.2f} 与规范目标 "
                f"β={code_beta:.2f} 基本一致，规范取值经济合理。"
            )
        elif d_beta < 0:
            verdict = "规范偏保守"
            saving = -d_cost
            headline = (
                f"经济最优可靠度 β={opt_beta:.2f} 低于规范目标 "
                f"β={code_beta:.2f}。若按经济最优设计可节省 {saving:.0f} 万元，"
                f"但不符合规范要求，仍须按 β={code_beta:.2f} 执行。"
            )
        else:
            verdict = "规范偏不足"
            cost = d_cost
            headline = (
                f"经济最优可靠度 β={opt_beta:.2f} 高于规范目标 "
                f"β={code_beta:.2f}。本工程失效后果严重，"
                f"从全寿命成本看提高可靠度反而更经济（可节省 {abs(cost):.0f} 万元）。"
            )

        # 失效成本占比分析
        opt_share = optimal["failureShare"]
        code_share = code_point["failureShare"]

        insights = []
        if opt_share > 40:
            insights.append(
                f"经济最优点处失效损失占总成本 {opt_share:.0f}%，"
                "说明风险成本是主要控制因素。"
            )
        elif opt_share < 10:
            insights.append(
                f"经济最优点处失效损失仅占 {opt_share:.0f}%，"
                "建设成本占主导，此时可靠度已足够。"
            )

        # 边际效益分析
        if len(feasible) >= 2:
            sorted_pts = sorted(feasible, key=lambda p: p["beta"])
            for i in range(len(sorted_pts) - 1):
                a, b = sorted_pts[i], sorted_pts[i + 1]
                if a["beta"] <= code_beta <= b["beta"]:
                    d_b = b["beta"] - a["beta"]
                    d_c = b["totalCost"] - a["totalCost"]
                    if d_b > 0:
                        if d_c < 0:
                            insights.append(
                                f"在规范目标附近，β 每提高 0.1，"
                                f"总成本下降 {abs(d_c) / d_b * 0.1:.1f} 万元——"
                                "提高可靠度是划算的。"
                            )
                        else:
                            insights.append(
                                f"在规范目标附近，β 每提高 0.1，"
                                f"总成本增加 {d_c / d_b * 0.1:.1f} 万元。"
                            )
                    break

        return {
            "verdict": verdict,
            "headline": headline,
            "deltaBeta": round(d_beta, 2),
            "deltaCost": round(d_cost, 1),
            "optFailureShare": opt_share,
            "codeFailureShare": code_share,
            "insights": insights,
            "note": (
                "经济最优可靠度是「总成本最低」的点，"
                "规范目标可靠度是「最低可接受安全水平」。"
                "二者不矛盾：设计必须满足规范，经济分析用于判断"
                "规范值在具体工程中是偏保守还是偏不足。"
            ),
        }


# ══════════════════════════════════════════════════════════════
# 设计可靠度等级建议
# ══════════════════════════════════════════════════════════════

def recommend_target_beta(
    economic_beta: float,
    code_beta: float,
    failure_consequence: str = "moderate",
) -> dict:
    """
    综合经济分析与规范要求，给出目标可靠度建议

    参数：
        economic_beta       : 经济最优可靠度
        code_beta           : 规范规定的目标可靠度
        failure_consequence : 失效后果等级
                              minor（次要）/ moderate（中等）/ severe（严重）

    返回：
        建议采用的目标 β 与理由
    """
    consequence_factor = {
        "minor": -0.3,
        "moderate": 0.0,
        "severe": +0.3,
    }.get(failure_consequence, 0.0)

    # 规范要求是硬约束
    lower_bound = code_beta

    # 经济建议：若经济最优高于规范，取经济最优
    if economic_beta > code_beta:
        recommended = economic_beta
        reason = (
            f"经济最优 β={economic_beta:.2f} 高于规范下限 {code_beta:.2f}，"
            "建议采用经济最优值。"
        )
    else:
        recommended = code_beta
        reason = (
            f"经济最优 β={economic_beta:.2f} 低于规范下限 {code_beta:.2f}，"
            "须按规范执行（可靠性是安全底线，不能仅从经济角度降低）。"
        )

    # 失效后果修正
    if consequence_factor != 0:
        adjusted = recommended + consequence_factor
        adjusted = max(adjusted, code_beta)
        if adjusted != recommended:
            recommended = adjusted
            reason += (
                f"考虑失效后果为「{failure_consequence}」"
                f"（修正 {consequence_factor:+.1f}），"
                f"建议提高到 β={recommended:.2f}。"
            )

    return {
        "recommendedBeta": round(recommended, 2),
        "codeLowerBound": round(code_beta, 2),
        "economicOptimal": round(economic_beta, 2),
        "reason": reason,
        "note": (
            "目标可靠度的确定顺序："
            "1) 规范规定的下限是硬约束；"
            "2) 若经济分析显示更高可靠度更经济，可采用；"
            "3) 失效后果严重的工程，应适当提高目标。"
        ),
    }
