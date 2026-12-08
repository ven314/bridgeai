"""检查三组波在各阶模态上的差异，以及频谱匹配质量"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.seismic_analysis import SeismicAnalysisService

req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="t", location="x"),
    basicParams=BridgeBasicParams(
        totalLength=120, spanType="single", bridgeType=["CABLE_STAYED"],
        girderType="BOX_SINGLE", deckWidth=16, laneCount=4, girderHeight=2.5,
    ),
    materialParams=MaterialParams(),
    loadParams=LoadParams(seismicIntensity="8", siteCategory="III", seismicGroup="SECOND",
                          enableTimeHistory=True, enableResponseSpectrum=True),
    designRequirements=DesignRequirements(),
)

s = SeismicAnalysisService(req).run()
th = s["timeHistory"]

print("三组地震波：各阶模态位移对比（mm）")
print("=" * 86)
print(f"{'波形':<14}{'PGA(g)':<10}{'第1阶':<11}{'第2阶':<11}{'第3阶':<11}{'频谱偏差':<11}{'T1偏差'}")
print("-" * 86)
for m in th["motions"]:
    modes = {x["order"]: x["sd"] for x in m["modes"]}
    print(
        f"{m['name']:<14}{m['pga']:<10.4f}"
        f"{modes.get(1, 0):<11.2f}{modes.get(2, 0):<11.2f}{modes.get(3, 0):<11.2f}"
        f"{m['spectrumDeviation']*100:<11.1f}{m['t1Deviation']*100:.1f}%"
    )

print()
print("说明：")
print("  · 第1阶（结构基本周期 T1）响应在三组波间高度一致，这是规范要求")
print("    「按 T1 处谱值缩放」的必然结果，属正确行为，非计算缺陷。")
print("  · 第2、3阶响应存在差异，体现各波频率成分不同。")
print("  · 频谱偏差衡量波形与设计谱的整体接近程度，是分析质量的客观指标。")

# 检查高阶差异
m1 = {x["order"]: x["sd"] for x in th["motions"][0]["modes"]}
m2 = {x["order"]: x["sd"] for x in th["motions"][1]["modes"]}
m3 = {x["order"]: x["sd"] for x in th["motions"][2]["modes"]}
for order in (1, 2, 3):
    vals = [m1.get(order, 0), m2.get(order, 0), m3.get(order, 0)]
    spread = (max(vals) - min(vals)) / max(vals) * 100 if max(vals) > 0 else 0
    print(f"  第{order}阶离散度: {spread:.2f}%")

print()
print(f"包络位移 {th['maxDisplacement']}mm  限值 {th['displacementLimit']}mm  通过={th['passed']}")
