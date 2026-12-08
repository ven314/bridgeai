from fastapi import APIRouter, HTTPException
from app.models.bridge import BridgeDesignRequest
from app.services.optimization.optimizer import BridgeOptimizer
from app.services.optimization.reliability_optimizer import ReliabilityBasedOptimizer
from app.services.optimization.pareto import ParetoFrontier
from typing import Optional
import dataclasses

router = APIRouter()


@router.post("/run")
async def run_optimization(request: BridgeDesignRequest):
    """执行多目标优化（遗传算法 + 安全系数约束）"""
    try:
        goals = request.designRequirements.optimizationGoals or ['cost', 'safety']
        result = BridgeOptimizer(request).optimize(goals=goals)

        return {
            "variables": dataclasses.asdict(result.variables),
            "objectives": result.objectives,
            "constraintsOk": result.constraints_ok,
            "iterations": result.iterations,
            "improvements": result.improvements,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/reliability")
async def run_reliability_optimization(
    request: BridgeDesignRequest,
    hSteps: int = 6,
    bisectIter: int = 8,
):
    """
    可靠度约束优化

    与 /run 的区别：
    ─────────────
    /run        用「安全系数 ≥ 某值」作约束（确定性方法）
    /reliability 用「可靠指标 β ≥ β_target」作约束（概率方法）

    后者把约束转化为明确的失效概率，可与失效损失的经济代价换算，
    是 ISO 2394 与 GB 50153 推荐的做法。

    计算量：约 hSteps × (1 + bisectIter) 次可靠度分析，
    默认 6 × 9 ≈ 54 次，耗时 3~8 秒。
    """
    try:
        opt = ReliabilityBasedOptimizer(request)
        return opt.optimize(h_steps=hSteps, bisect_iter=bisectIter)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/economic-beta")
async def run_economic_optimal_beta(
    request: BridgeDesignRequest,
    hSteps: int = 5,
    bisectIter: int = 7,
    failureConsequence: str = "moderate",
):
    """
    经济最优可靠度分析

    回答一个规范回答不了的问题：
        「规范规定的 β=4.2，经济上是否合理？」

    做法：沿帕累托前沿逐点计算
        总成本(β) = 建设成本(β) + 失效损失现值(β)
    取总成本最低者为经济最优可靠度 β_opt。

    与现有端点的关系：
    ────────────────
    /reliability  给「β=4.2 时的最省设计」
    /pareto       给「从 β=3 到 β=6 各要多少钱」
    /economic-beta 给「β 定在多少时总成本最低」   ← 决策结论

    三者构成完整的可靠度经济分析链。

    参数：
        failureConsequence: 失效后果等级 minor/moderate/severe，
                            影响最终的目标可靠度建议
    """
    try:
        from app.services.optimization.economic_beta import (
            EconomicOptimalBeta, recommend_target_beta,
        )

        eb = EconomicOptimalBeta(request)
        res = eb.compute(h_steps=hSteps, bisect_iter=bisectIter)

        if not res.get("feasible"):
            return res

        # 附加：目标可靠度建议
        res["recommendation"] = recommend_target_beta(
            economic_beta=res["optimal"]["beta"],
            code_beta=res["codeTarget"]["beta"],
            failure_consequence=failureConsequence,
        )

        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/pareto")
async def run_pareto_frontier(
    request: BridgeDesignRequest,
    hSteps: int = 6,
    bisectIter: int = 8,
    betaMin: Optional[float] = None,
    betaMax: Optional[float] = None,
    points: int = 7,
):
    """
    造价-可靠度帕累托前沿

    给出「目标可靠指标 β」与「最低可行造价」的完整权衡曲线。

    与单点优化的区别：
    ─────────────────
    /reliability 只回答「β=4.2 时怎么设计最省」
    /pareto      回答「从 β=3 到 β=6，每个安全水平各要多少钱」

    后者能暴露边际成本的变化趋势，帮助判断规范目标是否经济合理。

    计算量：points × hSteps × (1 + bisectIter) 次可靠度分析，
    默认 7 × 6 × 9 ≈ 378 次，耗时 30~90 秒。
    建议前端异步调用并显示进度。
    """
    try:
        pf = ParetoFrontier(request)

        if betaMin is not None and betaMax is not None and points > 1:
            step = (betaMax - betaMin) / (points - 1)
            vals = [round(betaMin + i * step, 2) for i in range(points)]
        else:
            base = pf.opt.beta_target_ultimate
            vals = [round(max(1.5, base - 1.2), 2), round(max(2.0, base - 0.7), 2),
                    round(max(2.5, base - 0.3), 2), round(base, 2),
                    round(base + 0.5, 2), round(base + 1.0, 2), round(base + 1.8, 2)]
            vals = vals[:max(3, points)]

        return pf.compute(beta_values=vals, h_steps=hSteps, bisect_iter=bisectIter)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
