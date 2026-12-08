"""核对界面显示出的几个数值是否自洽：周期、利用率、单位。"""
import sys
import io
import json

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.capacity_check import CapacityCheckService
from app.services.analysis.seismic_analysis import SeismicAnalysisService
from app.services.analysis.wind_analysis import WindAnalysisService
from app.services.analysis.dynamics import compute_dynamic_properties

req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="审查", location="广州市"),
    basicParams=BridgeBasicParams(
        totalLength=240, spanType="single", bridgeType=["CABLE_STAYED"],
        girderType="BOX_DOUBLE", deckWidth=22, laneCount=4,
        girderHeight=3.2, girderHeightMode="manual",
    ),
    materialParams=MaterialParams(),
    loadParams=LoadParams(basicWindSpeed=30, enableDynamicWind=True),
    designRequirements=DesignRequirements(),
)

dyn = compute_dynamic_properties(req)
s = StaticAnalysisService(req).run()
c = CapacityCheckService(req).run()
seis = SeismicAnalysisService(req).run()
wind = WindAnalysisService(req).run()

print("=" * 76)
print("1. 动力特性核对")
print("=" * 76)
print(f"  一阶竖弯频率 f = {dyn.f_vertical:.4f} Hz")
print(f"  一阶竖弯周期 T = {dyn.T_vertical:.4f} s")
print(f"  界面显示 T = {seis['responseSpectrum']['period']} s")
print()
print("  参考量级：")
print("    240m 斜拉桥（跨径 L=240m）实桥一阶竖弯 T 通常 2.0~3.5 s")
print("    240m 简支梁桥              T ≈ 2π·√(m L⁴/(π⁴EI)) ≈ 1.0~1.5 s")
print(f"  本模型 L={dyn.span:.1f}m, 梁高={dyn.girder_height if hasattr(dyn,'girder_height') else 'n/a'}")

print()
print("=" * 76)
print("2. 静力与承载力是否自洽")
print("=" * 76)
M_static = s["summary"].get("designMoment") or 0
print(f"  静力控制弯矩 Mmax      = {s['summary'].get('maxMoment', 0):.1f} kN·m")
print(f"  静力控制剪力 Vmax      = {s['summary'].get('maxShear', 0):.1f} kN")
print()
print(f"  承载力验算用弯矩        = {c['summary']['designMoment']:.1f} kN·m")
print(f"  承载力验算用剪力        = {c['summary']['designShear']:.1f} kN")
print()
mx = s["summary"].get("maxMoment", 0)
if mx and abs(c["summary"]["designMoment"] - mx) / mx > 0.01:
    print(f"  ⚠ 不一致：静力页显示 {mx:.0f}，承载力页用 {c['summary']['designMoment']:.0f}")
    print(f"    差异 {(c['summary']['designMoment']-mx)/mx*100:+.1f}%")
else:
    print("  ✓ 两页弯矩一致")

print()
print("=" * 76)
print("3. 弯矩/剪力比 的量纲")
print("=" * 76)
v = s["summary"].get("maxShear", 0)
m = s["summary"].get("maxMoment", 0)
if v:
    print(f"  M/V = {m:.0f} kN·m / {v:.0f} kN = {m/v:.2f} m")
    print("  这是一个长度量纲（力臂），界面却标为『弯矩/剪力比』并显示单位 m")
    print("  若本意是『利用率』应显示无量纲百分比；若是力臂，应注明『等效力臂』")

print()
print("=" * 76)
print("4. 裂缝验算数值")
print("=" * 76)
for it in c.get("crack", []):
    print(f"  需求值 {it['demand']} mm / 限值 {it['capacity']} mm  比值 {it['ratio']}")
    print(f"  说明: {it['message']}")

print()
print("=" * 76)
print("5. 挠度验算数值")
print("=" * 76)
for it in c.get("deflection", []):
    print(f"  需求值 {it['demand']} mm / 限值 {it['capacity']} mm")
    print(f"  说明: {it['message']}")

print()
print("=" * 76)
print("6. 抗风涡振/抖振单位")
print("=" * 76)
vx = wind.get("vortex", {})
bf = wind.get("buffeting", {})
print(f"  涡振振幅: {vx.get('amplitude')} (列表) 限值 {vx.get('limit')} m")
print(f"  抖振 rms: {bf.get('rmsDisplacement')}  峰值: {bf.get('peakDisplacement')}  限值: {bf.get('limit')}")
print("  注：抗风页显示『振幅 0.00 m』『0.002 m』，精度不足，小于 0.01m 一律显示 0.00")
