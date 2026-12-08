from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from app.models.bridge import BridgeDesignRequest
from app.services.report_service import ReportService
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.capacity_check import CapacityCheckService
from app.services.analysis.wind_analysis import WindAnalysisService
from app.services.analysis.seismic_analysis import SeismicAnalysisService
from app.services.reliability.bridge_reliability import BridgeReliabilityService
from app.services.lifecycle import (
    LifeCycleCostService, reliability_to_annual_pf, SOCIAL_DISCOUNT_RATE,
)

router = APIRouter()


def _run_all_analyses(request: BridgeDesignRequest) -> dict:
    """
    执行报告所需的全部分析

    与 /api/analysis/full 的区别：报告更关注完整性与可追溯性，
    因此即使某项失败也要保留其余结果，避免整份报告生成失败。
    """
    results: dict = {}

    for key, svc in (
        ("staticAnalysis", StaticAnalysisService),
        ("capacityCheck", CapacityCheckService),
        ("windAnalysis", WindAnalysisService),
        ("seismicAnalysis", SeismicAnalysisService),
    ):
        try:
            results[key] = svc(request).run()
        except Exception as e:
            results[key] = {"error": str(e)}

    # 可靠度分析
    try:
        results["reliability"] = BridgeReliabilityService(request).analyze()
    except Exception as e:
        results["reliability"] = {"error": str(e)}

    # 施工阶段受力（含徐变收缩与预应力）
    try:
        from app.services.analysis.construction_stage import ConstructionStageService
        results["constructionStages"] = ConstructionStageService(request).analyze(segments=6)
    except Exception as e:
        results["constructionStages"] = {"error": str(e)}

    # 下部结构（桥墩 / 基础 / 承台 / 水平承载 / 抗震延性）
    try:
        from app.services.substructure.service import SubstructureService
        results["substructure"] = SubstructureService(request).run()
    except Exception as e:
        results["substructure"] = {"error": str(e)}

    # 全寿命周期成本（依赖可靠度结果）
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

    return results


@router.post("/generate", response_class=HTMLResponse)
async def generate_report(request: BridgeDesignRequest):
    """生成完整设计计算报告（HTML格式）"""
    try:
        results = _run_all_analyses(request)
        html = ReportService(request, results).generate_html()
        return HTMLResponse(content=html, status_code=200)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/calculation-book", response_class=HTMLResponse)
async def generate_calculation_book(request: BridgeDesignRequest):
    """
    生成设计计算书（供审查归档的完整版）

    与 /generate 的区别：
    ────────────────────
    /generate          面向汇报，突出结论与关键指标
    /calculation-book  面向审查，逐项列出计算依据、公式、代入值与结果，
                       并附完整的可靠度与全寿命成本计算过程

    计算书假定读者需要逐项复核，因此：
    · 保留全部中间量与符号定义
    · 标注规范条文号
    · 不做结论性简化
    """
    try:
        results = _run_all_analyses(request)
        html = ReportService(request, results).generate_calculation_book()
        return HTMLResponse(content=html, status_code=200)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/download")
async def download_report():
    """下载报告（HTML格式，浏览器可直接打印为PDF）"""
    return {"message": "请使用 POST /api/report/generate 生成报告"}


@router.post("/text")
async def generate_text_report(request: BridgeDesignRequest):
    """生成纯文本版报告摘要"""
    try:
        results = _run_all_analyses(request)

        p = request.projectInfo
        b = request.basicParams

        cap = results.get("capacityCheck", {})
        wind = results.get("windAnalysis", {})
        seis = results.get("seismicAnalysis", {})
        rel = results.get("reliability", {})
        lcc = results.get("lifecycle", {})

        rel_sum = rel.get("summary", {})
        lcc_sum = lcc.get("summary", {})

        summary = (
            f"桥梁设计计算报告摘要\n"
            f"{'=' * 44}\n"
            f"项目名称：{p.projectName}\n"
            f"项目位置：{p.location}\n"
            f"跨径布置：{b.totalLength} m\n"
            f"{'=' * 44}\n"
            f"承载力验算：{'通过' if cap.get('passed') else '不满足'}\n"
            f"抗风分析：  {'通过' if wind.get('passed') else '不满足'}\n"
            f"抗震分析：  {'通过' if seis.get('passed') else '不满足'}\n"
        )
        if rel_sum:
            summary += (
                f"可靠度分析：最小 β = {rel_sum.get('minBeta', '—')}"
                f"（{'满足' if rel_sum.get('allPassed') else '不满足'}）\n"
            )
        if lcc_sum:
            summary += (
                f"全寿命成本：总现值 {lcc_sum.get('totalPV', '—')} 万元"
                f"（{lcc_sum.get('lifeCycleFactor', '—')} 倍）\n"
            )
        return {"summary": summary}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
