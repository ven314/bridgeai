"""验证荷载组合口径统一后的数值一致性。"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.capacity_check import CapacityCheckService


def build(span, btype, gtype, width, height, lanes=4):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=span, spanType="single", bridgeType=[btype], girderType=gtype,
            deckWidth=width, laneCount=lanes, girderHeight=height, girderHeightMode="manual",
        ),
        materialParams=MaterialParams(),
        loadParams=LoadParams(basicWindSpeed=30, enableDynamicWind=True),
        designRequirements=DesignRequirements(),
    )


CASES = [
    ("30m 简支 T 梁", build(30, "SIMPLY_SUPPORTED", "T_BEAM", 12, 2.5, 2)),
    ("80m 连续 箱梁", build(80, "CONTINUOUS", "BOX_DOUBLE", 16, 4.0)),
    ("240m 斜拉桥", build(240, "CABLE_STAYED", "BOX_DOUBLE", 22, 3.2)),
]

print("荷载组合口径一致性检查")
print("=" * 92)
print("说明：承载力验算按「单梁」进行，静力分析同时给出全桥与单梁两套设计值。")
print()
print(f"{'工况':<16}{'梁数':<8}{'全桥设计值':<14}{'单梁设计值':<14}{'承载力用':<14}{'一致':<8}")
print("-" * 92)

all_ok = True
for label, req in CASES:
    s = StaticAnalysisService(req).run()
    svc = CapacityCheckService(req)
    c = svc.run()
    sm = s["summary"]
    # 承载力验算采用单梁口径
    single_design = sm.get("designMomentSingle", sm["designMoment"])
    same = abs(single_design - c["summary"]["designMoment"]) < 1.0
    if not same:
        all_ok = False
    print(
        f"{label:<16}{sm.get('girderCount', 1):<8}"
        f"{sm['designMoment']:<14.0f}{single_design:<14.0f}"
        f"{c['summary']['designMoment']:<14.0f}{str(same):<8}"
    )

print("-" * 92)
print(f"口径统一: {'全部一致' if all_ok else '存在不一致'}")
print()

# 逐项明细
req = CASES[2][1]
s = StaticAnalysisService(req).run()
svc = CapacityCheckService(req)
c = svc.run()
print("240m 斜拉桥 —— 组合明细")
print("-" * 60)
print(f"  恒载标准值  Md_dead = {svc.Md_dead:>10.1f} kN·m")
print(f"  活载标准值  Md_live = {svc.Md_live:>10.1f} kN·m")
print(f"  温度标准值  Md_temp = {svc.Md_temp:>10.1f} kN·m")
print(f"  组合设计值  Md      = {svc.Md:>10.1f} kN·m")
print(f"  {s['summary'].get('combinationNote', '')}")
print()
print("  承载力验算结果")
print("-" * 60)
for sec in ("flexure", "shear", "crack", "deflection"):
    for it in c[sec]:
        flag = "OK" if it["passed"] else "FAIL"
        print(
            f"  [{flag:<4}] {sec:<11} 需求={it['demand']:>9.1f} "
            f"能力={it['capacity']:>9.1f} 比={it['ratio']:.2f}"
        )
print(f"  总通过: {c['passed']}")
sys.exit(0 if all_ok else 1)
