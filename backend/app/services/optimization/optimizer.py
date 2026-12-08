"""
桥梁设计多目标优化引擎
目标：最小化造价、自重，最大化安全储备，考虑施工便捷性
"""

from dataclasses import dataclass, field
from typing import List, Dict, Tuple
import math
import random

from app.models.bridge import BridgeDesignRequest
from app.data.standards.parameters import CONCRETE_STRENGTH, REBAR_STRENGTH
from app.data.standards.costs import get_prices


@dataclass
class DesignVariable:
    """设计变量"""
    girderHeight: float        # 梁高 (m)
    topFlangThickness: float   # 顶板厚度 (m)
    bottomFlangThickness: float # 底板厚度 (m)
    webThickness: float        # 腹板厚度 (m)
    rebarRatio: float          # 配筋率
    prestressArea: float       # 预应力面积 (mm²)


@dataclass
class OptimizationResult:
    """优化结果"""
    variables: DesignVariable
    objectives: Dict[str, float]   # 各目标函数值
    constraints_ok: bool
    iterations: int
    improvements: List[str]        # 优化改进说明


class BridgeOptimizer:
    """桥梁截面多目标优化器（遗传算法简化实现）"""

    def __init__(self, request: BridgeDesignRequest):
        self.request = request
        self.span = request.basicParams.totalLength or 50.0
        self.width = request.basicParams.deckWidth or 12.0
        self.grade = request.materialParams.mainGirderConcrete

        # 材料价格：按地区配置或用户自定义
        d = request.designRequirements
        mode = getattr(d, "useMaterialPriceMode", "default")
        region = getattr(d, "priceRegion", "default")

        if mode == "custom":
            # 用户自定义单价，未填则回退到地区价
            base = get_prices(region)
            self.price_concrete = (
                d.customConcretePrice if d.customConcretePrice else base["concrete"]
            )
            self.price_rebar = (
                d.customRebarPrice if d.customRebarPrice else base["rebar"]
            )
            self.price_prestress = (
                d.customPrestressPrice if d.customPrestressPrice else base["prestress"]
            )
            self.price_source = "自定义单价"
        else:
            base = get_prices(region)
            self.price_concrete = base["concrete"]
            self.price_rebar = base["rebar"]
            self.price_prestress = base["prestress"]
            self.price_source = base["name"]

    # ─────────────────────────────────────────────────────────
    # 公开接口
    # ─────────────────────────────────────────────────────────

    def optimize(self, goals: List[str] = None) -> OptimizationResult:
        """执行优化，goals 可包含: cost / weight / safety / construction"""
        goals = goals or ['cost', 'safety']

        # 初始解
        init_vars = self._initial_design()

        # 简化遗传算法：生成种群 → 评价 → 选择 → 变异
        population = self._generate_population(init_vars, size=30)
        best = init_vars
        best_score = self._fitness(init_vars, goals)

        for iteration in range(50):
            new_pop = []
            for individual in population:
                mutant = self._mutate(individual)
                if self._check_constraints(mutant):
                    score = self._fitness(mutant, goals)
                    if score < best_score:
                        best_score = score
                        best = mutant
                    new_pop.append(mutant)
            population = (new_pop + population)[:30]

        objectives = self._evaluate_objectives(best)
        improvements = self._describe_improvements(init_vars, best)

        return OptimizationResult(
            variables=best,
            objectives=objectives,
            constraints_ok=self._check_constraints(best),
            iterations=50,
            improvements=improvements,
        )

    # ─────────────────────────────────────────────────────────
    # 内部方法
    # ─────────────────────────────────────────────────────────

    def _initial_design(self) -> DesignVariable:
        """按经验公式生成初始设计"""
        h = self.span / 18          # 梁高
        tf = max(0.20, h * 0.10)   # 顶板厚
        bf = max(0.18, h * 0.08)   # 底板厚
        tw = max(0.20, h * 0.07)   # 腹板厚
        rho = 0.012                 # 配筋率 1.2%
        Ap = 1500.0 if self.request.materialParams.usePrestress else 0.0
        return DesignVariable(
            girderHeight=round(h, 3),
            topFlangThickness=round(tf, 3),
            bottomFlangThickness=round(bf, 3),
            webThickness=round(tw, 3),
            rebarRatio=rho,
            prestressArea=Ap,
        )

    def _generate_population(self, base: DesignVariable, size: int) -> List[DesignVariable]:
        """在基础设计附近随机采样生成初始种群"""
        pop = [base]
        for _ in range(size - 1):
            factor = lambda: 1.0 + random.uniform(-0.15, 0.15)
            pop.append(DesignVariable(
                girderHeight=base.girderHeight * factor(),
                topFlangThickness=base.topFlangThickness * factor(),
                bottomFlangThickness=base.bottomFlangThickness * factor(),
                webThickness=base.webThickness * factor(),
                rebarRatio=max(0.006, min(0.025, base.rebarRatio * factor())),
                prestressArea=max(0, base.prestressArea * factor()),
            ))
        return pop

    def _mutate(self, v: DesignVariable) -> DesignVariable:
        """小幅变异"""
        scale = 0.05
        f = lambda x: x * (1.0 + random.gauss(0, scale))
        return DesignVariable(
            girderHeight=max(self.span / 25, min(self.span / 10, f(v.girderHeight))),
            topFlangThickness=max(0.15, min(0.8, f(v.topFlangThickness))),
            bottomFlangThickness=max(0.14, min(0.8, f(v.bottomFlangThickness))),
            webThickness=max(0.16, min(0.6, f(v.webThickness))),
            rebarRatio=max(0.006, min(0.025, f(v.rebarRatio))),
            prestressArea=max(0, f(v.prestressArea)),
        )

    def _check_constraints(self, v: DesignVariable) -> bool:
        """验证几何与构造约束"""
        L = self.span
        # 梁高/跨径比
        ratio = L / v.girderHeight
        if ratio < 10 or ratio > 28:
            return False
        # 板厚最小值与最大值
        if v.topFlangThickness < 0.15 or v.topFlangThickness > 0.8:
            return False
        if v.bottomFlangThickness < 0.14 or v.bottomFlangThickness > 0.8:
            return False
        if v.webThickness < 0.15 or v.webThickness > 0.6:
            return False
        # 配筋率范围
        if v.rebarRatio < 0.005 or v.rebarRatio > 0.030:
            return False
        return True

    def _fitness(self, v: DesignVariable, goals: List[str]) -> float:
        """加权目标函数（越小越好）"""
        obj = self._evaluate_objectives(v)
        weights = {
            'cost': 0.5 if 'cost' in goals else 0.1,
            'weight': 0.2 if 'weight' in goals else 0.05,
            'safety': 0.3 if 'safety' in goals else 0.05,
        }
        # 归一化（除以典型值）
        cost_norm  = obj['cost'] / 5e6
        weight_norm = obj['weight'] / 1000

        # 安全储备惩罚项：
        # 目标安全储备区间 [1.2, 2.0]，低于下限扣分，高于上限不再奖励（避免材料浪费）
        s = obj['safetyReserve']
        if s < 1.2:
            safety_penalty = (1.2 - s) * 5.0   # 严重不足，重罚
        elif s > 2.0:
            safety_penalty = (s - 2.0) * 0.3   # 过度保守，轻微惩罚（浪费材料）
        else:
            safety_penalty = 0.0               # 理想区间

        score = (
            weights['cost']   * cost_norm +
            weights['weight'] * weight_norm +
            weights['safety'] * safety_penalty
        )
        return score

    def _evaluate_objectives(self, v: DesignVariable) -> Dict[str, float]:
        """计算各目标函数值"""
        L = self.span
        B = self.width

        # 混凝土体积 (m³) — 箱梁截面简化
        A_top  = B * v.topFlangThickness
        A_bot  = (B * 0.5) * v.bottomFlangThickness
        A_web  = 2 * v.girderHeight * v.webThickness
        A_sec  = A_top + A_bot + A_web
        V_conc = A_sec * L

        # 钢筋量 (t)
        rho = v.rebarRatio
        A_steel = rho * A_sec * 1e6  # mm²
        W_rebar = A_steel * L * 7850e-9  # t

        # 预应力 (t)
        W_ps = v.prestressArea * L * 7850e-9  # t

        # 造价 (元)
        cost = (
            V_conc * self.price_concrete +
            W_rebar * self.price_rebar +
            W_ps * self.price_prestress
        )

        # 自重 (kN)
        weight = V_conc * 25.0  # kN (混凝土自重)

        # 安全储备（近似：Mu/Md）
        fc = CONCRETE_STRENGTH.get(self.grade, {}).get('fc', 23.1)
        fy = REBAR_STRENGTH.get(
            self.request.materialParams.rebarGrade, {}
        ).get('fy', 360)
        h0_mm = v.girderHeight * 1000 - 100
        b_mm  = B * 1000
        As = rho * b_mm * h0_mm
        x  = fy * As / (fc * b_mm)
        x  = min(x, 0.56 * h0_mm)
        Mu = fc * b_mm * x * (h0_mm - x / 2) / 1e6  # kN·m
        q  = 100.0 + 10.5
        Md = q * L**2 / 8
        safety = Mu / (Md + 1e-6)

        return {
            'cost':          round(cost, 0),
            'costWan':       round(cost / 10000, 2),   # 万元
            'weight':        round(weight, 1),
            'safetyReserve': round(safety, 3),
            'concreteVol':   round(V_conc, 2),
        }

    def _describe_improvements(
        self,
        init: DesignVariable,
        opt: DesignVariable,
    ) -> List[str]:
        """生成优化改进说明"""
        notes = []
        dh = (opt.girderHeight - init.girderHeight) / init.girderHeight * 100
        if abs(dh) > 1:
            notes.append(f"梁高从 {init.girderHeight:.3f}m 调整为 {opt.girderHeight:.3f}m（{dh:+.1f}%）")

        drho = (opt.rebarRatio - init.rebarRatio) / init.rebarRatio * 100
        if abs(drho) > 1:
            notes.append(f"配筋率从 {init.rebarRatio*100:.2f}% 调整为 {opt.rebarRatio*100:.2f}%（{drho:+.1f}%）")

        init_obj = self._evaluate_objectives(init)
        opt_obj  = self._evaluate_objectives(opt)
        dcost = (opt_obj['cost'] - init_obj['cost']) / (init_obj['cost'] + 1e-6) * 100
        if abs(dcost) > 0.5:
            notes.append(f"综合造价变化 {dcost:+.1f}%，约 {opt_obj['costWan']:.1f} 万元")

        if not notes:
            notes.append("初始设计已接近最优，优化变化量较小")
        return notes
