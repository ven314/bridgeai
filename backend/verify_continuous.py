"""对比单跨与多跨连续梁的体系判定"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.capacity_check import CapacityCheckService


def make(total, n, btype="CONTINUOUS", gtype="BOX_DOUBLE", width=16, height=4.0):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=total,
            spanType="multi" if n > 1 else "single",
            spanCount=n if n > 1 else None,
            bridgeType=[btype], girderType=gtype,
            deckWidth=width, laneCount=4, girderHeight=height,
        ),
        materialParams=MaterialParams(),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(),
    )


print("体系判定对比（桥型均选 CONTINUOUS）")
print("=" * 94)
print(f"{'工况':<22}{'跨数':<8}{'判定连续':<10}{'恒载kN/m':<12}{'设计弯矩':<14}{'设计剪力':<12}{'抗剪比':<10}{'总通过'}")
print("-" * 94)

cases = [
    ("80m 单跨（矛盾）", make(80, 1)),
    ("3×80m 连续", make(240, 3)),
    ("2×80m 连续", make(160, 2)),
]

for label, req in cases:
    s = StaticAnalysisService(req).run()
    c = CapacityCheckService(req).run()
    print(
        f"{label:<22}{len(s['summary']['spans']):<8}"
        f"{str(s['summary']['isContinuous']):<10}"
        f"{s['summary']['deadLoadIntensity']:<12.0f}"
        f"{c['summary']['designMoment']:<14.0f}"
        f"{c['summary']['designShear']:<12.0f}"
        f"{c['shear'][0]['ratio']:<10.2f}"
        f"{c['passed']}"
    )

print("-" * 94)
print("说明：单跨无法形成连续体系，程序按简支梁受力计算（弯矩增大、剪力按 qL/2）")
print("      多跨才套用连续梁系数（弯矩 qL²/16，剪力 0.6qL）")
