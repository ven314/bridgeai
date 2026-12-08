"""
下部结构 API

端点
────
    POST /api/substructure/design      下部结构完整设计
    POST /api/substructure/recommend   基础形式推荐
    GET  /api/substructure/soil-types  土层类型清单
    GET  /api/substructure/defaults    默认参数（含示例地质剖面）
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any

from app.models.bridge import BridgeDesignRequest
from app.models.substructure import (
    SubstructureParams, SoilProfile, SoilLayer, SoilType,
    PierParams, PierShape, FoundationParams, FoundationType,
    AbutmentParams, AbutmentType, default_soil_profile,
)
from app.services.substructure.service import (
    SubstructureService, recommend_foundation,
)

router = APIRouter()


class SubstructureRequest(BaseModel):
    """下部结构设计请求"""
    design: BridgeDesignRequest
    substructure: Optional[SubstructureParams] = None


class RecommendRequest(BaseModel):
    """基础形式推荐请求"""
    soil: Optional[SoilProfile] = None
    verticalLoad: float = 5000.0
    pierHeight: float = 8.0


@router.post("/design")
async def design_substructure(req: SubstructureRequest):
    """
    下部结构完整设计

    包含：荷载提取 → 基础形式推荐 → 桥墩验算 → 基础验算 → 承台验算 → 造价
    """
    try:
        svc = SubstructureService(req.design, req.substructure)
        return svc.run()
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}")


@router.post("/recommend")
async def recommend_substructure(req: RecommendRequest):
    """
    基础形式推荐

    按地质条件与荷载推荐，并说明理由。
    """
    try:
        soil = req.soil or default_soil_profile()
        return recommend_foundation(soil, req.verticalLoad, req.pierHeight)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/soil-types")
async def get_soil_types():
    """土层类型清单（含典型参数）"""
    TYPICAL = {
        "fill": {"name": "填土", "fa0": 80, "qsik": 20, "qpk": 0},
        "silt": {"name": "粉土", "fa0": 120, "qsik": 30, "qpk": 0},
        "clay_soft": {"name": "软塑黏土", "fa0": 90, "qsik": 25, "qpk": 0},
        "clay_hard": {"name": "硬塑黏土", "fa0": 220, "qsik": 50, "qpk": 0},
        "sand_loose": {"name": "松散砂", "fa0": 100, "qsik": 30, "qpk": 0},
        "sand_medium": {"name": "中密砂", "fa0": 280, "qsik": 60, "qpk": 0},
        "sand_dense": {"name": "密实砂", "fa0": 450, "qsik": 85, "qpk": 1200},
        "gravel": {"name": "砾石", "fa0": 500, "qsik": 100, "qpk": 1500},
        "pebble": {"name": "卵石", "fa0": 700, "qsik": 130, "qpk": 2200},
        "weathered_rock": {"name": "强风化岩", "fa0": 800, "qsik": 140, "qpk": 2500},
        "rock": {"name": "中/微风化岩", "fa0": 1500, "qsik": 200, "qpk": 5000},
    }
    return {
        "types": [
            {"value": t.value, **TYPICAL.get(t.value, {})}
            for t in SoilType
        ],
        "note": "fa0 为地基承载力基本容许值 (kPa)，qsik/qpk 为桩基参数",
    }


@router.get("/defaults")
async def get_defaults():
    """默认参数（含示例地质剖面）"""
    soil = default_soil_profile()

    return {
        "soil": {
            "groundElevation": soil.groundElevation,
            "waterLevel": soil.waterLevel,
            "layers": [
                {
                    "name": l.name,
                    "soilType": l.soilType.value,
                    "thickness": l.thickness,
                    "depth": l.depth,
                    "unitWeight": l.unitWeight,
                    "cohesion": l.cohesion,
                    "frictionAngle": l.frictionAngle,
                    "compressionModulus": l.compressionModulus,
                    "bearingCapacity": l.bearingCapacity,
                    "pileSideResistance": l.pileSideResistance,
                    "pileEndResistance": l.pileEndResistance,
                }
                for l in soil.layers
            ],
        },
        "pier": {
            "shape": "rectangular",
            "longitudinalWidth": 1.6,
            "transverseWidth": 2.2,
            "height": 8.0,
            "concreteGrade": "C40",
            "rebarRatio": 0.008,
        },
        "foundation": {
            "type": "bored_pile",
            "pileDiameter": 1.5,
            "pileLength": 30.0,
            "pileCount": 6,
            "pileLayout": "3x2",
            "capLength": 8.0,
            "capWidth": 6.0,
            "capThickness": 2.0,
        },
        "pierShapes": [s.value for s in PierShape],
        "foundationTypes": [
            {"value": f.value, "name": n}
            for f, n in [
                (FoundationType.SPREAD, "扩大基础"),
                (FoundationType.BORED_PILE, "钻孔灌注桩"),
                (FoundationType.DRIVEN_PILE, "打入桩"),
                (FoundationType.CAISSON, "沉井"),
            ]
        ],
        "note": (
            "默认地质剖面为河北省某项目典型地层，仅供初步估算。"
            "实际设计必须采用本工程地质勘察报告数据。"
        ),
    }
