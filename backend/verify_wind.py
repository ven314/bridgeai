"""验证抗风基频计算修正后的合理性"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.wind_analysis import WindAnalysisService


def make(span, height=None):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=span, spanType="single", bridgeType=["SIMPLY_SUPPORTED"],
            girderType="BOX_SINGLE", deckWidth=12, laneCount=2, girderHeight=height,
        ),
        materialParams=MaterialParams(
            mainGirderConcrete="C50", pierConcrete="C35",
            rebarGrade="HRB400", usePrestress=True,
        ),
        loadParams=LoadParams(
            vehicleLoadGrade="HIGHWAY_I", basicWindSpeed=27.5, terrainCategory="B",
            seismicIntensity="7", siteCategory="II", seismicGroup="FIRST",
            enableDynamicWind=True,
        ),
        designRequirements=DesignRequirements(
            designCodes=["JTG_D60"], designLife=100, safetyGrade=1, environmentCategory="I",
        ),
    )


print("基频与颤振临界风速随跨径变化")
print("-" * 62)
print(f"{'跨径(m)':<10}{'梁高(m)':<10}{'f1(Hz)':<12}{'Vcr(m/s)':<12}{'安全系数':<10}")
print("-" * 62)
for L in (20, 30, 40, 50, 80, 120):
    w = WindAnalysisService(make(L))
    f1 = w._estimate_frequency()
    fl = w._flutter_analysis()
    print(f"{L:<10}{w.height:<10.2f}{f1:<12.2f}{fl['criticalWindSpeed']:<12.1f}{fl['safetyFactor']:<10.2f}")

print()
print("梁高对基频的影响（跨径固定 40m）")
print("-" * 62)
print(f"{'梁高(m)':<10}{'f1(Hz)':<12}{'Vcr(m/s)':<12}{'安全系数':<10}")
print("-" * 62)
for h in (1.5, 2.0, 2.5, 3.0, 3.5):
    w = WindAnalysisService(make(40, height=h))
    f1 = w._estimate_frequency()
    fl = w._flutter_analysis()
    print(f"{h:<10.1f}{f1:<12.2f}{fl['criticalWindSpeed']:<12.1f}{fl['safetyFactor']:<10.2f}")

print()
print("合理性判据：简支梁 20-50m 跨径基频应在 3-10Hz 量级")
print("预期趋势：跨径增大 → 基频降低 → 颤振风速降低（更不利）")
print("          梁高增大 → 刚度提高 → 基频升高")
