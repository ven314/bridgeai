from fastapi import APIRouter, HTTPException
from app.models.bridge import BridgeDesignRequest, AnalysisResponse, AIRecommendation
from app.services.ai.recommender import BridgeRecommender
import uuid

router = APIRouter()
recommender = BridgeRecommender()

@router.post("/recommend", response_model=list)
async def get_recommendations(request: BridgeDesignRequest):
    """根据设计参数，AI推荐桥型方案"""
    try:
        recs = recommender.recommend(request)
        return recs
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/submit")
async def submit_design(request: BridgeDesignRequest):
    """提交完整设计参数，返回任务ID"""
    task_id = str(uuid.uuid4())
    # TODO: 异步提交计算任务
    return {
        "taskId": task_id,
        "status": "submitted",
        "message": "设计任务已提交，请通过任务ID查询结果"
    }

@router.get("/task/{task_id}")
async def get_task_result(task_id: str):
    """查询计算任务结果"""
    # TODO: 从任务队列获取结果
    return {
        "taskId": task_id,
        "status": "pending",
        "progress": 0
    }

@router.post("/validate")
async def validate_params(request: BridgeDesignRequest):
    """验证设计参数合理性，返回警告和建议"""
    warnings = []
    suggestions = []

    b = request.basicParams
    m = request.materialParams
    l = request.loadParams

    # 梁高/跨径比检验
    if b.totalLength and b.girderHeight:
        ratio = b.totalLength / b.girderHeight
        if ratio < 10 or ratio > 25:
            warnings.append(f"梁高/跨径比={ratio:.1f}，建议范围12~22，请复核")

    # 大跨径动力抗风提醒
    if b.totalLength and b.totalLength > 100 and not l.enableDynamicWind:
        suggestions.append("跨径超过100m，建议启用动力抗风分析（颤振/涡振）")

    # 高烈度地震区提醒
    if l.seismicIntensity in ("8", "9") and not l.enableTimeHistory:
        suggestions.append("高烈度地震区（8度/9度），重要桥梁建议启用时程分析")

    # 预应力梁混凝土等级建议
    if m.usePrestress and m.mainGirderConcrete in ("C30", "C35"):
        warnings.append("预应力混凝土主梁强度等级建议不低于C40")

    return {
        "valid": len(warnings) == 0,
        "warnings": warnings,
        "suggestions": suggestions
    }
