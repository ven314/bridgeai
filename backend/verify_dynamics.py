"""验证共享动力学模块：抗风与抗震使用一致的频率"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.dynamics import compute_dynamic_properties
from app.services.analysis.wind_analysis import WindAnalysisService
from app.services.analysis.seismic_analysis import SeismicAnalysisService


def make(span, n=1, gtype="BOX_SINGLE", concrete="C50"):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=span,
            spanType="single" if n == 1 else "multi",
            spanCount=None if n == 1 else n,
            bridgeType=["SIMPLY_SUPPORTED"] if n == 1 else ["CONTINUOUS"],
            girderType=gtype, deckWidth=12, laneCount=2,
        ),
        materialParams=MaterialParams(mainGirderConcrete=concrete),
        loadParams=LoadParams(
            basicWindSpeed=27.5, enableDynamicWind=True,
            seismicIntensity="8", siteCategory="II", seismicGroup="FIRST",
            enableResponseSpectrum=True, enableTimeHistory=True,
        ),
        designRequirements=DesignRequirements(designCodes=["JTG_D60"], designLife=100, safetyGrade=1),
    )


print("跨径  f竖弯   T1(s)  f扭转  | 颤振Vcr  抗震α    地震力kN  位移mm  限值mm | 通过")
print("-" * 100)
for L in (20, 30, 40, 50, 80, 120):
    req = make(L)
    d = compute_dynamic_properties(req)
    w = WindAnalysisService(req).run()
    s = SeismicAnalysisService(req).run()
    rs = s["responseSpectrum"]
    fl = w["flutter"]
    print(
        f"{L:<6}{d.f_vertical:<7.2f}{d.T_vertical:<7.3f}{d.f_torsional:<7.2f}| "
        f"{fl['criticalWindSpeed']:<10.1f}{rs['seismicCoeff']:<9.4f}"
        f"{rs['maxForce']:<10.0f}{rs['maxDisplacement']:<8.2f}{rs['displacementLimit']:<8.2f}| {s['passed']}"
    )

print()
print("一致性检查：抗风与抗震是否使用同一基频")
print("-" * 60)
for L in (20, 50, 120):
    req = make(L)
    d = compute_dynamic_properties(req)
    w_svc = WindAnalysisService(req)
    s_svc = SeismicAnalysisService(req)
    f_wind = w_svc._estimate_frequency()
    f_seis = s_svc.dyn.f_vertical
    same = abs(f_wind - f_seis) < 1e-9
    print(f"  跨径 {L:>4}m  抗风f={f_wind:.4f}Hz  抗震f={f_seis:.4f}Hz  一致={'是' if same else '否'}")

print()
print("振型输出（50m 跨径）")
print("-" * 60)
req = make(50)
s = SeismicAnalysisService(req).run()
dc = s["dynamicCharacteristics"]
for m in dc["modes"]:
    print(f"  第{m['mode']}阶  {m['description']:<10} f={m['frequency']:>7.3f}Hz  T={m['period']:>6.3f}s  参与={m['participationRatio']*100:>5.1f}%")
print(f"  累计参与: {dc['totalParticipation']*100:.1f}%")
print()
print("时程分析")
print("-" * 60)
th = s.get("timeHistory", {})
print(f"  振型数: {th.get('modesUsed')}  峰值位移: {th.get('maxDisplacement')}mm")
print(f"  {th.get('message')}")
