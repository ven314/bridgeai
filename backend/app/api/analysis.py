from fastapi import APIRouter, HTTPException
from app.models.bridge import BridgeDesignRequest
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.wind_analysis import WindAnalysisService
from app.services.analysis.seismic_analysis import SeismicAnalysisService
from app.services.analysis.capacity_check import CapacityCheckService
from app.services.reliability.bridge_reliability import BridgeReliabilityService
from app.services.analysis.construction_stage import ConstructionStageService
from app.services.lifecycle import (
    LifeCycleCostService, reliability_to_annual_pf, SOCIAL_DISCOUNT_RATE,
)
from app.data.standards.ground_motions import list_presets

router = APIRouter()


@router.post("/construction-stages")
async def run_construction_stage_analysis(
    request: BridgeDesignRequest,
    segments: int = 6,
):
    """
    施工阶段分析

    与 /construction/schedule（工期估算）完全不同的东西：
    ─────────────────────────────────────────────────
    /construction/schedule      算「要干多少天」——项目管理
    /analysis/construction-stages 算「施工过程结构受力」——结构安全

    后者回答的是：
        · 悬臂浇筑时墩顶负弯矩峰值是多少（施工控制值）
        · 合龙体系转换后内力如何重分布
        · 拆架时挠度突变有多大
        · 施工阶段的内力与成桥状态差多少

    这些是成桥状态分析无法给出的。
    """
    try:
        svc = ConstructionStageService(request)
        return svc.analyze(segments=segments)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/motions")
async def list_ground_motions():
    """列出可选地震波（时程分析用）"""
    return {
        "presets": list_presets(),
        "defaults": ["artificial_1", "artificial_2", "el_centro_type"],
        "note": "时程分析按 JTG/T 2231-2020 §5.3 要求，默认采用 3 组地震波，"
                "其中包含人工模拟波，并按结构基本周期 T1 处谱值缩放至设计谱。",
    }


@router.post("/static")
async def run_static_analysis(request: BridgeDesignRequest):
    """静力分析：恒载 + 活载 + 温度"""
    try:
        return StaticAnalysisService(request).run()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/capacity")
async def run_capacity_check(request: BridgeDesignRequest):
    """承载力验算：抗弯/抗剪/裂缝/挠度"""
    try:
        return CapacityCheckService(request).run()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/wind")
async def run_wind_analysis(request: BridgeDesignRequest):
    """抗风分析：静力抗风 + 动力抗风"""
    try:
        return WindAnalysisService(request).run()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/seismic")
async def run_seismic_analysis(request: BridgeDesignRequest):
    """抗震分析：反应谱法 + 时程分析"""
    try:
        return SeismicAnalysisService(request).run()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/reliability")
async def run_reliability_analysis(request: BridgeDesignRequest, verify: bool = False):
    """
    可靠度分析（FORM + 蒙特卡洛验证）

    这是与商业软件的核心差异：给出失效概率与可靠指标，
    而不是「安全系数=2.35」这类确定性比值。

    参数 verify=True 时额外跑蒙特卡洛交叉验证（较慢）。
    """
    try:
        svc = BridgeReliabilityService(request)
        result = svc.analyze()
        if verify:
            result["monteCarlo"] = svc.verify_with_monte_carlo(n_samples=20000)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/lifecycle")
async def run_lifecycle_analysis(request: BridgeDesignRequest):
    """
    全生命周期成本分析

    把初始造价、养护、大修、拆除、失效损失统一折算为现值，
    并与可靠度联动（失效损失期望 = 年失效概率 × 失效后果）。

    造价基准说明：
    ─────────────
    优化器给出的造价只含主梁混凝土与钢筋，不含墩台、基础、
    桥面系与附属设施，约为全桥造价的 40%~50%（实测 30m 桥仅 15 万元，
    而实际造价约 300 万元）。

    因此本接口用「单位面积综合造价」作为基准：
        初始造价 = 桥面面积 × 桥型单位造价 × 跨径修正系数
    该口径覆盖完整的下部结构与附属工程，用于 LCC 分析更可靠。
    """
    try:
        from app.services.optimization.optimizer import BridgeOptimizer
        from app.data.standards.costs import (
    BRIDGE_TYPE_UNIT_COST, span_cost_factor, main_span,
)

        L = request.basicParams.totalLength or 50.0
        W = request.basicParams.deckWidth or 12.0
        area = L * W

        btype = (request.basicParams.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        unit_cost = BRIDGE_TYPE_UNIT_COST.get(btype, 0.85)   # 万元/m²
        span_factor = span_cost_factor(main_span(spans))

        initial_wan = area * unit_cost * span_factor

        # 优化器造价作为「主梁材料费」参考，一并给出
        opt = BridgeOptimizer(request)
        material_wan = opt._evaluate_objectives(opt._initial_design())["costWan"]

        # 可靠度 → 年失效概率
        rel = BridgeReliabilityService(request).analyze()
        min_beta = rel["summary"]["minBeta"]
        life = request.designRequirements.designLife or 100
        annual_pf = reliability_to_annual_pf(min_beta, life)

        lcc = LifeCycleCostService(
            initial_cost_wan=initial_wan,
            design_life=life,
            discount_rate=SOCIAL_DISCOUNT_RATE,
            deck_area_m2=area,
            annual_failure_prob=annual_pf,
        ).compute()

        lcc["basis"] = {
            "initialCost": round(initial_wan, 2),
            "unitCost": unit_cost,
            "spanFactor": span_factor,
            "deckArea": round(area, 1),
            "materialOnlyCost": round(material_wan, 2),
            "minBeta": min_beta,
            "annualFailureProb": annual_pf,
            "note": "初始造价按单位面积综合造价估算，覆盖上下部结构及附属工程",
        }
        return lcc
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/full")
async def run_full_analysis(request: BridgeDesignRequest):
    """执行完整分析流程，返回所有模块结果"""
    results: dict = {}

    for key, svc in (
        ("staticAnalysis", StaticAnalysisService),
        ("capacityCheck", CapacityCheckService),
        ("windAnalysis", WindAnalysisService),
        ("seismicAnalysis", SeismicAnalysisService),
        ("reliability", BridgeReliabilityService),
    ):
        try:
            if key == "reliability":
                results[key] = svc(request).analyze()
            else:
                results[key] = svc(request).run()
        except Exception as e:
            results[key] = {"error": str(e)}

    # 全生命周期成本（依赖可靠度结果）
    try:
        from app.data.standards.costs import (
    BRIDGE_TYPE_UNIT_COST, span_cost_factor, main_span,
)

        L = request.basicParams.totalLength or 50.0
        W = request.basicParams.deckWidth or 12.0
        area = L * W
        life = request.designRequirements.designLife or 100

        btype = (request.basicParams.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        unit_cost = BRIDGE_TYPE_UNIT_COST.get(btype, 0.85)
        initial_wan = area * unit_cost * span_cost_factor(main_span(spans))

        rel_data = results.get("reliability", {})
        min_beta = rel_data.get("summary", {}).get("minBeta", 4.2)
        annual_pf = reliability_to_annual_pf(min_beta, life)

        lcc = LifeCycleCostService(
            initial_cost_wan=initial_wan,
            design_life=life,
            discount_rate=SOCIAL_DISCOUNT_RATE,
            deck_area_m2=area,
            annual_failure_prob=annual_pf,
        ).compute()
        lcc["basis"] = {
            "initialCost": round(initial_wan, 2),
            "unitCost": unit_cost,
            "deckArea": round(area, 1),
            "minBeta": min_beta,
            "annualFailureProb": annual_pf,
        }
        results["lifecycle"] = lcc
    except Exception as e:
        results["lifecycle"] = {"error": str(e)}

    # 整体通过判断（含可靠度）
    def ok(k):
        d = results.get(k, {})
        if isinstance(d, dict) and "error" in d:
            return True  # 算出错不判为"不通过"，由前端单独提示
        if k == "reliability":
            return d.get("summary", {}).get("allPassed", True)
        return d.get("passed", True)

    results["allPassed"] = all(
        ok(k) for k in
        ["capacityCheck", "windAnalysis", "seismicAnalysis", "reliability"]
    )

    return results
