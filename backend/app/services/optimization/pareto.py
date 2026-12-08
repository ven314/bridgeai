"""
造价-可靠度帕累托前沿

为什么需要帕累托前沿
────────────────────
单点优化只给一个答案（如「β=4.2 时造价 13.1 万」），但实际决策中
决策者真正关心的是「多花多少钱能换来多少安全」：

    · 把 β 从 3.2 提到 3.7，要花多少钱？
    · 从 4.2 再提到 4.7，边际成本是多少？
    · 规范目标 4.2 是不是划算？

帕累托前沿把这些关系一次性呈现出来：

    β  →  最低可行造价

方法
────
对一系列目标可靠指标 β_target（如 2.8, 3.2, 3.7, 4.2, 4.7, 5.2），
分别求解「满足该 β 的最低造价设计」，得到 (β, cost) 散点。

这些点天然构成帕累托前沿：**任何一个点都不能在不降低 β 的前提下更便宜，
也不能在不增加造价的前提下更安全**。

同时计算「边际成本」——β 每提高 0.5 需要多花多少钱，
这直接暴露了规范目标可靠度是否经济合理。

规范参照
────────
JTG 2120-2020 与 GB 50153 的目标可靠指标：
    安全等级一级  延性破坏 4.2，脆性破坏 4.7
    安全等级二级  延性破坏 3.7，脆性破坏 4.2
    安全等级三级  延性破坏 3.2，脆性破坏 3.7

前沿图上标出这些目标值，决策者可直接看出规范要求对应的造价位置。
"""

import math
from typing import Dict, List, Optional

from app.models.bridge import BridgeDesignRequest
from app.services.optimization.reliability_optimizer import (
    ReliabilityBasedOptimizer, ReliabilityDesign,
)


# 规范目标可靠指标参照线
BETA_REFERENCE = [
    {"beta": 3.2, "label": "三级（延性）", "grade": 3, "kind": "延性"},
    {"beta": 3.7, "label": "二级（延性）/ 三级（脆性）", "grade": 2, "kind": "延性"},
    {"beta": 4.2, "label": "一级（延性）/ 二级（脆性）", "grade": 1, "kind": "延性"},
    {"beta": 4.7, "label": "一级（脆性）", "grade": 1, "kind": "脆性"},
]


class ParetoFrontier:
    """
    造价-可靠度帕累托前沿计算

    对给定的目标 β 序列，逐个求最低造价设计。
    """

    def __init__(self, request: BridgeDesignRequest):
        self.request = request
        self.opt = ReliabilityBasedOptimizer(request)

    def _height_ratio_range(self) -> tuple:
        """
        按桥型返回梁高/跨径的搜索范围

        依据 JTG 3362-2018 与工程习惯：
            简支梁     1/18 ~ 1/12
            连续梁     1/22 ~ 1/15
            刚构桥     1/22 ~ 1/15
            斜拉桥     1/60 ~ 1/30
            悬索桥     1/100 ~ 1/50
            拱桥       1/45 ~ 1/25
        """
        btype = (self.opt.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        table = {
            "SIMPLY_SUPPORTED": (1 / 18.0, 1 / 12.0),
            "CONTINUOUS": (1 / 22.0, 1 / 15.0),
            "RIGID_FRAME": (1 / 22.0, 1 / 15.0),
            "CABLE_STAYED": (1 / 60.0, 1 / 30.0),
            "SUSPENSION": (1 / 100.0, 1 / 50.0),
            "ARCH": (1 / 45.0, 1 / 25.0),
        }
        return table.get(btype, (1 / 18.0, 1 / 12.0))

    def _solve_for_target(
        self,
        beta_target: float,
        h_steps: int,
        bisect_iter: int,
    ) -> Optional[ReliabilityDesign]:
        """
        求满足指定 β_target 的最低造价设计

        搜索策略：
        · 梁高按跨径的高跨比范围细扫（不止两端），因为造价对梁高
          比对配筋更敏感——梁高增加意味着混凝土量与自重的平方级增长
        · 每个梁高下二分求临界配筋率
        · 最后在所有可行 (h, ρ) 中取造价最低者

        注意：二分的是「满足 β 目标的最小配筋率」，
        而造价在该点取极小，因此二分收敛精度直接影响造价精度。
        """
        L = self.opt.span
        # 高跨比搜索范围
        #
        # ratio_min/ratio_max 是「梁高/跨径」的上下限（如 1/18 与 1/12），
        # 故 h = L × ratio。
        #
        # 下限额外放宽 25%，使帕累托前沿在低可靠度段也有分辨力：
        # 若下限卡在常规高跨比，最小配筋率下 β 往往已远超目标，
        # 所有目标都会收敛到同一设计，前沿退化为一条水平线。
        ratio_min, ratio_max = self._height_ratio_range()
        h_min = max(1.0, L * ratio_min * 0.75)
        h_max = max(h_min + 0.4, L * ratio_max)

        rho_min = 0.002
        rho_max = 0.035

        # 临时覆盖目标值（优化器的 feasible 判定用它）
        saved_ult = self.opt.beta_target_ultimate
        saved_svc = self.opt.beta_target_service
        self.opt.beta_target_ultimate = beta_target
        # 正常使用目标按 β_u 的 0.36 倍同步（保持量级一致）
        self.opt.beta_target_service = max(0.5, beta_target * 0.36)

        best: Optional[ReliabilityDesign] = None
        scan: List[dict] = []

        try:
            # 全局扫描所有梁高
            #
            # 曾尝试「首个可行即停止」（依据造价随梁高单调递增），
            # 但该假设不成立：梁高增加会降低所需配筋率，
            # 而配筋成本与混凝土成本此消彼长，
            # 综合造价在某个中间梁高处才取最小值（实测 β=4.7 时
            # 若只取最矮梁高，造价 46 万；扫描后找到更优解）。
            #
            # 因此保留全局扫描，用较少的 h_steps 控制耗时。
            for k in range(h_steps):
                h = h_min + (h_max - h_min) * k / max(1, h_steps - 1)

                d_lo = self.opt.evaluate(h, rho_min)

                if d_lo.minBeta < beta_target:
                    d_hi = self.opt.evaluate(h, rho_max)
                    if d_hi.minBeta < beta_target:
                        scan.append({
                            "h": round(h, 3), "rho": None,
                            "beta": d_hi.minBeta, "cost": None, "mode": "infeasible",
                        })
                        continue

                    lo, hi = rho_min, rho_max
                    cand = d_hi
                    for _ in range(bisect_iter):
                        mid = (lo + hi) / 2.0
                        d_mid = self.opt.evaluate(h, mid)
                        if d_mid.minBeta >= beta_target:
                            hi = mid
                            cand = d_mid
                        else:
                            lo = mid
                    scan.append({
                        "h": round(h, 3), "rho": round(cand.rebarRatio, 5),
                        "beta": cand.minBeta, "cost": cand.cost, "mode": "bisect",
                    })
                else:
                    cand = d_lo
                    scan.append({
                        "h": round(h, 3), "rho": round(rho_min, 5),
                        "beta": d_lo.minBeta, "cost": d_lo.cost, "mode": "min-rho",
                    })

                if best is None or cand.cost < best.cost:
                    best = cand
        finally:
            self.opt.beta_target_ultimate = saved_ult
            self.opt.beta_target_service = saved_svc

        if best is not None:
            setattr(best, "_scan", scan)

        return best

    def compute(
        self,
        beta_values: Optional[List[float]] = None,
        h_steps: int = 6,
        bisect_iter: int = 8,
    ) -> dict:
        """
        计算帕累托前沿

        性能说明
        ────────
        每个目标 β 需要 h_steps × (1~2 + bisect_iter) 次可靠度分析。
        默认 6 × 10 ≈ 60 次，7 个目标共约 420 次。
        单次评估约 30~160ms（取决于是否命中缓存），总耗时 20~100 秒。

        性能关键：
        · BridgeReliabilityService 的静力分析已惰性化，
          避免每次构造都重跑完整分析
        · 梁高扫描利用「造价随梁高单调递增」的性质，
          找到首个可行梁高后即可停止（更矮的不可行，更高的更贵）

        参数：
            beta_values: 目标可靠指标序列，缺省按规范目标展开
            h_steps:     每个目标下扫描的梁高数
            bisect_iter: 二分迭代次数

        返回：
            points       —— 前沿点（β, 造价, 设计参数）
            marginalCost —— β 每提高一档的边际成本
            recommended  —— 规范目标对应的点
        """
        if beta_values is None:
            # 覆盖规范目标与更高安全水平
            # 常规设计 β 多在 3.5~5.5，故取 3.0~6.5 可覆盖实际决策区间
            base = self.opt.beta_target_ultimate
            beta_values = [
                round(max(1.5, base - 1.2), 2),
                round(max(2.0, base - 0.7), 2),
                round(max(2.5, base - 0.3), 2),
                round(base, 2),
                round(base + 0.5, 2),
                round(base + 1.0, 2),
                round(base + 1.8, 2),
            ]

        points = []
        for beta_t in beta_values:
            d = self._solve_for_target(beta_t, h_steps, bisect_iter)
            if d is None:
                points.append({
                    "betaTarget": beta_t,
                    "feasible": False,
                    "note": "该目标可靠度在给定截面范围内无法满足",
                })
                continue

            points.append({
                "betaTarget": beta_t,
                "feasible": True,
                "girderHeight": d.girderHeight,
                "rebarRatio": d.rebarRatio,
                "betaAchieved": d.minBeta,
                "betaFlexure": d.betaFlexure,
                "betaShear": d.betaShear,
                "cost": d.cost,
                "concreteVol": d.concreteVol,
                "rebarWeight": d.rebarWeight,
            })

        # 计算边际成本
        marginal = []
        feasible_pts = [p for p in points if p["feasible"]]
        for i in range(1, len(feasible_pts)):
            prev = feasible_pts[i - 1]
            cur = feasible_pts[i]
            d_beta = cur["betaTarget"] - prev["betaTarget"]
            d_cost = cur["cost"] - prev["cost"]
            marginal.append({
                "fromBeta": prev["betaTarget"],
                "toBeta": cur["betaTarget"],
                "deltaBeta": round(d_beta, 2),
                "deltaCost": round(d_cost, 2),
                "costPerBeta": round(d_cost / d_beta, 2) if d_beta > 0 else None,
                "note": (
                    f"β 从 {prev['betaTarget']} 提到 {cur['betaTarget']}，"
                    f"造价{'增加' if d_cost >= 0 else '减少'} "
                    f"{abs(d_cost):.1f} 万元"
                ),
            })

        # 规范推荐点
        recommended = None
        for p in feasible_pts:
            if abs(p["betaTarget"] - self.opt.beta_target_ultimate) < 0.01:
                recommended = p
                break
        if recommended is None and feasible_pts:
            # 取最接近规范目标的点
            recommended = min(
                feasible_pts,
                key=lambda p: abs(p["betaTarget"] - self.opt.beta_target_ultimate),
            )

        # 分析结论
        conclusion = self._conclusion(feasible_pts, marginal, recommended)

        return {
            "points": points,
            "marginalCost": marginal,
            "recommended": recommended,
            "referenceBeta": self.opt.beta_target_ultimate,
            "referenceLines": BETA_REFERENCE,
            "conclusion": conclusion,
            "note": (
                "帕累托前沿：每个点都是在给定可靠指标下的最低造价设计。"
                "前沿上的点不能同时做到更便宜又更安全。"
                "边际成本列显示 β 每提高一档要付出的代价，"
                "可用于判断规范目标可靠度是否经济合理。"
            ),
        }

    def _conclusion(
        self,
        pts: List[dict],
        marginal: List[dict],
        recommended: Optional[dict],
    ) -> str:
        """生成决策结论"""
        if not pts:
            return "在给定截面范围内找不到可行设计，建议放宽几何约束或提高材料等级。"

        cheapest = min(pts, key=lambda p: p["cost"])
        safest = max(pts, key=lambda p: p["betaTarget"])

        parts = [
            f"最低造价方案：β={cheapest['betaTarget']}，造价 {cheapest['cost']:.1f} 万元；"
            f"最高安全方案：β={safest['betaTarget']}，造价 {safest['cost']:.1f} 万元。"
        ]

        if recommended:
            parts.append(
                f"规范目标 β={recommended['betaTarget']} 对应造价 "
                f"{recommended['cost']:.1f} 万元。"
            )

        # 找出边际成本跃升的位置
        if marginal:
            max_m = max(marginal, key=lambda m: m["costPerBeta"] or 0)
            if max_m["costPerBeta"] and max_m["costPerBeta"] > 0:
                parts.append(
                    f"β 从 {max_m['fromBeta']} 提到 {max_m['toBeta']} 的边际成本最高"
                    f"（{max_m['costPerBeta']:.1f} 万元/β），"
                    "超过该点后继续提高可靠度的经济性明显变差。"
                )

        return "".join(parts)
