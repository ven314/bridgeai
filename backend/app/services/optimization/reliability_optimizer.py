"""
可靠度约束的结构优化

与现有优化的本质区别
────────────────────
现有优化器用的是「安全系数」约束（Mu/Md ≥ 某值），这是确定性方法。
本模块用「可靠指标 β ≥ β_target」作为约束，是概率方法：

    传统:  min V(h, As)   s.t.  Mu/Md ≥ 1.2,  σ ≤ [σ]
    本模块: min V(h, As)   s.t.  β(h, As) ≥ 4.2

区别在哪：
    · 安全系数 1.2 的含义说不清（不同桥型、不同荷载其可靠度差异很大）
    · β = 4.2 对应明确的失效概率 1.3e-5，可以和经济损失换算

这是 ISO 2394 与 GB 50153 推荐的做法，也是工程决策科学化的方向。

优化策略
────────
设计变量：梁高 h、配筋率 ρ
约束：
    · 抗弯 β_flexure ≥ 目标
    · 抗剪 β_shear ≥ 目标
    · 裂缝 β_crack ≥ 目标
    · 挠度 β_deflection ≥ 目标
    · 几何与构造范围

求解：
    β 关于 h 单调递增（梁高↑ → 抗力↑、刚度↑）
    β 关于 ρ 单调递增（配筋↑ → 抗力↑）
    因此可用「沿边界搜索」：
      对每个 h，二分求满足 β ≥ target 的最小 ρ，
      再在所有 (h, ρ) 组合中取造价最低者。

    这不是简单调参——因为 β 需要跑可靠度分析，
    单次约 30~80ms，二分 15 次 × 扫描 10 个 h ≈ 150 次分析，
    总耗时约 5~12 秒，可接受。
"""

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from app.models.bridge import BridgeDesignRequest
from app.services.reliability.bridge_reliability import BridgeReliabilityService
from app.data.standards.parameters import CONCRETE_STRENGTH, REBAR_STRENGTH
from app.data.standards.costs import get_prices


@dataclass
class ReliabilityDesign:
    """一个候选设计"""
    girderHeight: float         # 梁高 m
    rebarRatio: float           # 配筋率
    betaFlexure: float
    betaShear: float
    betaCrack: float
    betaDeflection: float
    minBeta: float
    concreteVol: float          # 混凝土体积 m³
    rebarWeight: float          # 钢筋重量 t
    cost: float                 # 造价 万元
    feasible: bool


class ReliabilityBasedOptimizer:
    """
    基于可靠度的结构优化

    与 BridgeOptimizer（遗传算法 + 安全系数）互补：
    本类给出「满足目标可靠指标的最低造价设计」。
    """

    def __init__(self, request: BridgeDesignRequest):
        self.request = request
        self.b = request.basicParams
        self.m = request.materialParams
        self.d = request.designRequirements

        self.span = self.b.totalLength or 50.0
        self.width = self.b.deckWidth or 12.0
        self.bridge_type = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        self.girder_type = self.b.girderType or "BOX_SINGLE"

        # 材料单价
        d = self.d
        mode = getattr(d, "useMaterialPriceMode", "default")
        region = getattr(d, "priceRegion", "default")
        base = get_prices(region)
        if mode == "custom":
            self.price_concrete = d.customConcretePrice or base["concrete"]
            self.price_rebar = d.customRebarPrice or base["rebar"]
        else:
            self.price_concrete = base["concrete"]
            self.price_rebar = base["rebar"]

        # 目标可靠指标
        safety = d.safetyGrade or 1
        from app.services.reliability.bridge_reliability import (
            TARGET_BETA, TARGET_BETA_SERVICEABILITY,
        )
        self.beta_target_ultimate = TARGET_BETA.get(safety, (4.2, 4.7))[0]
        self.beta_target_service = TARGET_BETA_SERVICEABILITY.get(safety, 1.5)

        # 缓存基线可靠度服务
        self._base_service: Optional[BridgeReliabilityService] = None

    # ── 评价单个设计 ────────────────────────────────────────

    def evaluate(self, h: float, rho: float) -> ReliabilityDesign:
        """
        评价给定 (梁高, 配筋率) 的可靠度与造价

        做法：复制原 request，替换梁高，用配筋率推算 As，
        然后跑可靠度分析。
        """
        # 构造变体请求
        variant = self.request.model_copy(deep=True)
        variant.basicParams.girderHeight = h
        variant.basicParams.girderHeightMode = "manual"

        svc = BridgeReliabilityService(variant)

        # 用指定的配筋率覆盖自动反算的配筋
        #
        # 关键：配筋率是「单片梁」的配筋率，因此截面宽度必须用单梁宽，
        # 不能用全桥宽。用全桥宽会把配筋面积放大 N 倍（实测 5 倍），
        # 使抗力/需求达到 6.77 倍，可靠度分析失去意义。
        n_girder = self._girder_count()
        b_single_mm = svc.width * 1000.0 / n_girder if n_girder > 1 else svc.width * 1000.0
        h0_mm = svc.height * 1000.0 - 100.0
        target_as = rho * b_single_mm * h0_mm
        svc._As = target_as

        rel = svc.analyze()

        betas = {ls["key"]: ls["beta"] for ls in rel["limitStates"]}

        # 造价
        #
        # 口径说明：优化过程的造价只计「主梁材料费」（混凝土 + 普通钢筋），
        # 因为可变部分就是这两项。墩台、基础、桥面系不随梁高与配筋变化，
        # 在优化中作为常数，不影响最优解的位置。
        #
        # 但若要把优化结果与「全寿命成本」对接，需用单位面积综合造价，
        # 两者口径不同，不能混用（详见 api/analysis.py 的 lifecycle 接口）。
        V_conc, W_rebar = self._quantities(h, rho)
        cost = (V_conc * self.price_concrete
                + W_rebar * self.price_rebar) / 10000.0  # 万元

        beta_flex = betas.get("flexure", 0.0)
        beta_shear = betas.get("shear", 0.0)
        beta_crack = betas.get("crack", 0.0)
        beta_defl = betas.get("deflection", 0.0)

        feasible = (
            beta_flex >= self.beta_target_ultimate
            and beta_shear >= self.beta_target_ultimate
            and beta_crack >= self.beta_target_service
            and beta_defl >= self.beta_target_service
        )

        return ReliabilityDesign(
            girderHeight=round(h, 3),
            rebarRatio=round(rho, 5),
            betaFlexure=round(beta_flex, 3),
            betaShear=round(beta_shear, 3),
            betaCrack=round(beta_crack, 3),
            betaDeflection=round(beta_defl, 3),
            minBeta=round(min(beta_flex, beta_shear), 3),
            concreteVol=round(V_conc, 2),
            rebarWeight=round(W_rebar, 2),
            cost=round(cost, 2),
            feasible=feasible,
        )

    def _quantities(self, h: float, rho: float) -> Tuple[float, float]:
        """
        混凝土体积 (m³) 与普通钢筋重量 (t)

        钢筋重量按单梁配筋面积 × 梁长 × 7850 kg/m³ 计算。
        """
        W = self.width
        A_section = self._section_area(h)
        V = A_section * self.span

        n_girder = self._girder_count()
        b_single = W / n_girder if n_girder > 1 else W
        # 单梁配筋面积
        As_single = rho * b_single * 1000.0 * h * 1000.0
        # 总钢筋量 = 单梁 × 梁数
        As_total = As_single * n_girder
        # 7.85 t/m³ = 7850 kg/m³
        W_rebar = As_total * 1e-6 * self.span * 7.85

        return V, W_rebar

    def _girder_count(self) -> int:
        if self.girder_type.startswith("BOX"):
            return 1
        if self.girder_type in ("T_BEAM", "I_BEAM"):
            return max(3, round(self.width / 2.2))
        return 1

    def _section_area(self, h: float) -> float:
        """截面面积（与 StaticAnalysisService 一致）"""
        W, H = self.width, h
        gtype = self.girder_type
        if gtype.startswith("BOX"):
            if W <= 12:
                cells = 1
            elif W <= 18:
                cells = 2
            elif W <= 24:
                cells = 3
            else:
                cells = min(5, 3 + int((W - 24) / 6))
            webs = cells + 1
            t_top = min(0.35, max(0.22, 0.09 * W))
            t_bot = min(0.30, max(0.18, 0.08 * W))
            t_web = min(0.60, max(0.40, 0.15 * H))
            return W * t_top + 0.55 * W * t_bot + webs * H * t_web
        if gtype in ("T_BEAM", "I_BEAM"):
            n = max(3, round(W / 2.2))
            t_f = 0.25 if gtype == "T_BEAM" else 0.20
            t_w = 0.30 if gtype == "T_BEAM" else 0.24
            return W * t_f + n * H * t_w
        return 0.20 * W * H

    # ── 主优化流程 ──────────────────────────────────────────

    def optimize(
        self,
        h_min: Optional[float] = None,
        h_max: Optional[float] = None,
        h_steps: int = 8,
        rho_min: float = 0.002,
        rho_max: float = 0.035,
        bisect_iter: int = 12,
    ) -> dict:
        """
        沿边界搜索：对每个梁高，二分求满足 β 目标的最小配筋率

        返回最优设计与对比表。
        """
        L = self.span
        if h_min is None:
            h_min = max(1.0, L / 28.0)
        if h_max is None:
            h_max = max(h_min + 0.5, L / 12.0)

        # 初始设计（经验值）
        h0 = max(1.2, L / 16.0)
        rho0 = 0.012

        candidates: List[ReliabilityDesign] = []
        history: List[dict] = []

        for k in range(h_steps):
            h = h_min + (h_max - h_min) * k / max(1, h_steps - 1)

            # 先看最小配筋率是否已满足
            d_lo = self.evaluate(h, rho_min)
            if not d_lo.feasible:
                # 看最大配筋率能否满足
                d_hi = self.evaluate(h, rho_max)
                if not d_hi.feasible:
                    history.append({
                        "girderHeight": round(h, 3),
                        "note": "即使最大配筋率也无法满足目标可靠度",
                        "maxBeta": d_hi.minBeta,
                    })
                    continue

                # 二分求临界配筋率
                lo, hi = rho_min, rho_max
                best = d_hi
                for _ in range(bisect_iter):
                    mid = (lo + hi) / 2.0
                    d_mid = self.evaluate(h, mid)
                    if d_mid.feasible:
                        hi = mid
                        best = d_mid
                    else:
                        lo = mid
                candidates.append(best)
                history.append({
                    "girderHeight": round(h, 3),
                    "rebarRatio": round(best.rebarRatio, 5),
                    "beta": best.minBeta,
                    "cost": best.cost,
                })
            else:
                candidates.append(d_lo)
                history.append({
                    "girderHeight": round(h, 3),
                    "rebarRatio": round(rho_min, 5),
                    "beta": d_lo.minBeta,
                    "cost": d_lo.cost,
                })

        if not candidates:
            return {
                "feasible": False,
                "message": "在给定梁高与配筋范围内找不到满足目标可靠度的设计",
                "betaTarget": self.beta_target_ultimate,
                "history": history,
            }

        # 取造价最低者
        best = min(candidates, key=lambda d: d.cost)

        # 初始设计的对比
        try:
            initial = self.evaluate(h0, rho0)
        except Exception:
            initial = None

        return {
            "feasible": True,
            "optimal": {
                "girderHeight": best.girderHeight,
                "rebarRatio": best.rebarRatio,
                "betaFlexure": best.betaFlexure,
                "betaShear": best.betaShear,
                "betaCrack": best.betaCrack,
                "betaDeflection": best.betaDeflection,
                "minBeta": best.minBeta,
                "concreteVol": best.concreteVol,
                "rebarWeight": best.rebarWeight,
                "cost": best.cost,
            },
            "initial": {
                "girderHeight": round(h0, 3),
                "rebarRatio": rho0,
                "minBeta": initial.minBeta if initial else None,
                "cost": initial.cost if initial else None,
                "feasible": initial.feasible if initial else None,
            } if initial else None,
            "saving": {
                # 正数表示优化后节省（成本下降）
                "costDelta": round(
                    (initial.cost - best.cost) if initial else 0, 2
                ),
                "percent": round(
                    (initial.cost - best.cost) / initial.cost * 100, 1
                ) if initial and initial.cost > 0 else 0,
            } if initial else None,
            "improvement": (
                f"初始设计造价 {initial.cost:.1f} 万元，β={initial.minBeta:.2f}；"
                f"目标可靠度最优设计造价 {best.cost:.1f} 万元，β={best.minBeta:.2f}。"
                + (
                    f"节省 {(initial.cost - best.cost):.1f} 万元"
                    f"（{(initial.cost - best.cost) / initial.cost * 100:.1f}%）"
                    if initial.cost > best.cost else
                    f"增加 {(best.cost - initial.cost):.1f} 万元以满足可靠度要求"
                )
            ) if initial else None,
            "betaTarget": self.beta_target_ultimate,
            "betaTargetService": self.beta_target_service,
            "candidates": [
                {
                    "girderHeight": c.girderHeight,
                    "rebarRatio": c.rebarRatio,
                    "minBeta": c.minBeta,
                    "cost": c.cost,
                }
                for c in sorted(candidates, key=lambda d: d.girderHeight)
            ],
            "history": history,
            "note": (
                f"以可靠指标 β ≥ {self.beta_target_ultimate}（安全等级 "
                f"{self.d.safetyGrade or 1} 级，延性破坏）为约束，"
                "搜索满足要求的最低造价设计。"
                "与基于安全系数的优化相比，β 约束直接对应失效概率，"
                "可与失效损失的经济代价换算。"
            ),
        }
