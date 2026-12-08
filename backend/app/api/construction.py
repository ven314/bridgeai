"""
施工进度 API

为前端施工仿真提供真实工期数据，替代纯动画的固定进度曲线。
"""

from fastapi import APIRouter, HTTPException

from app.models.bridge import BridgeDesignRequest
from app.services.construction import estimate_schedule, METHOD_NAMES

router = APIRouter()


@router.post("/schedule")
async def get_schedule(request: BridgeDesignRequest):
    """获取施工进度计划"""
    try:
        sched = estimate_schedule(request)
        return {
            "method": sched.method,
            "methodName": sched.method_name,
            "totalDays": sched.total_days,
            "segmentCount": sched.segment_count,
            "segmentDays": sched.segment_days,
            "phases": [
                {
                    "key": p.key,
                    "name": p.name,
                    "startDay": p.start_day,
                    "endDay": p.end_day,
                    "duration": p.duration,
                    "progressStart": p.progress_start,
                    "progressEnd": p.progress_end,
                    "description": p.description,
                }
                for p in sched.phases
            ],
            "notes": sched.notes,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/methods")
async def list_methods():
    """列出可选施工方法"""
    return [{"key": k, "name": v} for k, v in METHOD_NAMES.items()]
