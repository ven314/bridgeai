"""对比影响线法与经验系数法的差异，并检查跨桥型合理性。"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.static_analysis import StaticAnalysisService


def build(spans_spec, layout, btype, gtype, width, height, lanes=2):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=spans_spec if isinstance(spans_spec, float) else None,
            spanType=layout,
            customSpans=spans_spec if isinstance(spans_spec, str) else None,
            bridgeType=[btype], girderType=gtype, deckWidth=width,
            laneCount=lanes, girderHeight=height, girderHeightMode="manual",
        ),
        materialParams=MaterialParams(),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(),
    )


CASES = [
    ("30m 简支 T梁", build(30.0, "single", "SIMPLY_SUPPORTED", "T_BEAM", 12, 2.5)),
    ("40m 简支 箱梁", build(40.0, "single", "SIMPLY_SUPPORTED", "BOX_SINGLE", 12, 2.6)),
    ("3×30m 连续", build("30+30+30", "custom", "CONTINUOUS", "BOX_DOUBLE", 16, 2.0, 4)),
    ("4×40m 连续", build("40+40+40+40", "custom", "CONTINUOUS", "BOX_DOUBLE", 16, 2.4, 4)),
    ("240m 斜拉桥", build(240.0, "single", "CABLE_STAYED", "BOX_DOUBLE", 22, 3.2, 4)),
]

print("活载内力计算方法对比")
print("=" * 96)
print(f"{'工况':<16}{'方法':<12}{'跨中弯矩kN·m':<16}{'支座剪力kN':<14}{'弯矩/剪力比'}")
print("-" * 96)

for label, req in CASES:
    svc = StaticAnalysisService(req)
    live = svc._calc_live_load()
    method = live[0].get("_method", "-")
    M = max(abs(i["moment"]) for i in live)
    V = max(abs(i["shear"]) for i in live)
    ratio = M / V if V else 0
    print(f"{label:<16}{method:<12}{M:<16.1f}{V:<14.1f}{ratio:.2f} m")

print("-" * 96)
print()
print("说明：弯矩/剪力比是力臂量纲（m），不是无量纲比值。")
print("     对简支梁，均布+集中荷载下合理范围约 8~15 m。")
print()

# 影响线法 vs 经验系数法 直接对比（同一简支梁）
print("=" * 96)
print("方法差异对比（30m 简支 T 梁，同一参数）")
print("=" * 96)
req = CASES[0][1]
svc = StaticAnalysisService(req)
qk, Pk = 10.5, 300.0

il = svc._live_load_by_influence_line(qk, Pk)
k_m, k_v = svc._system_moment_factor()
L = svc.L
M_emp = k_m * qk * L ** 2 + Pk * L / 4.0
V_emp = k_v * qk * L + Pk * 0.5

print(f"  影响线法  弯矩 = {il['maxMoment']:>10.1f} kN·m   剪力 = {il['maxShear']:>8.1f} kN")
print(f"  经验系数法 弯矩 = {M_emp:>10.1f} kN·m   剪力 = {V_emp:>8.1f} kN")
print(f"  差异      弯矩 {(il['maxMoment']-M_emp)/M_emp*100:+.1f}%        剪力 {(il['maxShear']-V_emp)/V_emp*100:+.1f}%")
print()
print("  支座剪力理论值（单车道）：")
print(f"    均布影响线面积 = 0.5×1.0×L = {0.5*L:.1f}")
print(f"    V_q = qk×{0.5*L:.1f} = {qk*0.5*L:.1f} kN")
print(f"    V_P = Pk×1.0 = {Pk:.1f} kN（集中力置于影响线峰值）")
print(f"    合计 = {qk*0.5*L + Pk:.1f} kN")
print(f"    影响线法结果 {il['maxShear']:.1f} kN，误差 "
      f"{abs(il['maxShear']-(qk*0.5*L+Pk))/(qk*0.5*L+Pk)*100:.1f}%")
print()
print(f"  经验系数法剪力偏低 {(1-V_emp/(qk*0.5*L+Pk))*100:.1f}% —— 偏于不安全")
