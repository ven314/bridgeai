from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict

from app.models.bridge import BridgeDesignRequest
from app.services.benchmark_runner import run_all
from app.services.scheme_compare import SchemeComparison, DEFAULT_WEIGHTS

router = APIRouter()


# ══════════════════════════════════════════════════════════════
# 基准算例
# ══════════════════════════════════════════════════════════════

@router.get("/benchmarks")
async def get_benchmarks():
    """
    基准算例库

    返回 8 个经典算例的完整计算过程：
        · 手算步骤（公式 + 代入值，可逐行复核）
        · 软件计算结果
        · 误差与判定

    这是软件可信度的直接证据：手算过程公开可查，
    误差量化呈现，不依赖任何商业软件对照。
    """
    try:
        return run_all()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════════
# 多方案对比
# ══════════════════════════════════════════════════════════════

class CompareRequest(BaseModel):
    """方案对比请求"""
    schemes: List[BridgeDesignRequest]
    weights: Optional[Dict[str, float]] = None
    rebarMargin: float = 1.0


@router.post("/compare")
async def compare_schemes(body: CompareRequest):
    """
    多方案对比

    一次调用比较 2~6 个方案，给出：
        · 各方案的经济性、安全性、施工性、结构效率指标
        · 加权评分与综合排名
        · 各维度最优方案
        · 推荐结论

    与逐个方案单独计算相比：
        · 统一口径（同一批次内归一化评分）
        · 自动识别各维度最优（不只是总分第一）
        · 明确提示「若侧重某维度应改选哪个」

    参数：
        schemes     : 方案列表（每个是完整的 BridgeDesignRequest）
        weights     : 评分权重（经济性/安全性/施工性/结构效率）
        rebarMargin : 配筋余量系数（>1 时放大配筋，提高可靠度）
    """
    try:
        cmp = SchemeComparison(body.schemes, rebarMargin=body.rebarMargin)
        res = cmp.compute(weights=body.weights)

        # 补充默认权重说明
        res["defaultWeights"] = DEFAULT_WEIGHTS
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
