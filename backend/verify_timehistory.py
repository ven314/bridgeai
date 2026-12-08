"""验证真实时程分析"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.seismic_analysis import SeismicAnalysisService


def make(span, btype="SIMPLY_SUPPORTED", width=12, height=None, n=1, intensity="8"):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=span,
            spanType="single" if n == 1 else "multi",
            spanCount=None if n == 1 else n,
            bridgeType=[btype], girderType="BOX_SINGLE",
            deckWidth=width, laneCount=2, girderHeight=height,
        ),
        materialParams=MaterialParams(),
        loadParams=LoadParams(
            seismicIntensity=intensity, siteCategory="II", seismicGroup="FIRST",
            enableResponseSpectrum=True, enableTimeHistory=True,
        ),
        designRequirements=DesignRequirements(),
    )


print("时程分析（3 组地震波，Newmark-β 逐步积分）")
print("=" * 100)
print(f"{'工况':<18}{'T1(s)':<8}{'反应谱mm':<11}{'时程mm':<10}{'比值':<8}{'抗谱偏差':<10}{'通过'}")
print("-" * 100)

cases = [
    ("30m 简支", make(30, height=2.5)),
    ("50m 简支", make(50, height=3.2)),
    ("3x30m 连续", make(90, "CONTINUOUS", n=3)),
    ("120m 斜拉", make(120, "CABLE_STAYED", width=16, height=2.5)),
]

for label, req in cases:
    s = SeismicAnalysisService(req).run()
    rs = s.get("responseSpectrum", {})
    th = s.get("timeHistory", {})
    ratio = th.get("maxDisplacement", 0) / rs.get("maxDisplacement", 1) if rs.get("maxDisplacement") else 0
    print(
        f"{label:<18}{rs.get('period', 0):<8.3f}"
        f"{rs.get('maxDisplacement', 0):<11.2f}"
        f"{th.get('maxDisplacement', 0):<10.2f}"
        f"{ratio:<8.2f}"
        f"{th.get('maxT1Deviation', 0)*100:<10.1f}"
        f"{th.get('passed')}"
    )

print()
print("=" * 100)
print("120m 斜拉桥 —— 三组地震波明细")
print("=" * 100)
req = cases[3][1]
s = SeismicAnalysisService(req).run()
th = s["timeHistory"]
print(f"{'波形':<14}{'缩放系数':<11}{'Sd(mm)':<10}{'Sa(g)':<9}{'地震力kN':<11}{'弯矩kN·m':<12}{'抗谱偏差'}")
for m in th["motions"]:
    print(
        f"{m['name']:<14}{m['scaleFactor']:<11.3f}{m['sd']:<10.2f}"
        f"{m['sa']:<9.4f}{m['force']:<11.1f}{m['moment']:<12.1f}"
        f"{m['t1Deviation']*100:.1f}%"
    )
print()
print(f"包络位移: {th['maxDisplacement']} mm  限值: {th['displacementLimit']} mm")
print(f"结论: {th['message']}")

