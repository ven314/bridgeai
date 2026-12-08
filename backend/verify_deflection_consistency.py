"""验证挠度口径统一后的可靠度结果。"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.reliability.bridge_reliability import BridgeReliabilityService
from app.services.analysis.capacity_check import CapacityCheckService

CASES = [
    ("30m T梁", 30, "SIMPLY_SUPPORTED", "T_BEAM", 12, 2.5, 2),
    ("50m 箱梁", 50, "SIMPLY_SUPPORTED", "BOX_SINGLE", 12, 2.8, 2),
    ("80m 连续箱梁", 80, "CONTINUOUS", "BOX_DOUBLE", 16, 4.0, 4),
    ("240m 斜拉", 240, "CABLE_STAYED", "BOX_DOUBLE", 22, 3.2, 4),
]

print("挠度口径一致性（可靠度均值点 vs 确定性验算）")
print("=" * 90)
print(f"{'工况':<16}{'确定性挠度mm':<16}{'限值mm':<12}{'折算系数':<12}{'g(均值)':<12}{'判定'}")
print("-" * 90)

all_ok = True
for label, sp, bt, gt, w, h, ln in CASES:
    req = BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=sp, spanType="single", bridgeType=[bt], girderType=gt,
            deckWidth=w, laneCount=ln, girderHeight=h, girderHeightMode="manual",
        ),
        materialParams=MaterialParams(),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(),
    )
    svc = BridgeReliabilityService(req)
    vs = svc._variables()
    x0 = [v.mean for v in vs]
    g0 = svc._g_deflection(x0)
    ratio = svc._deflection_equiv_ratio()

    cap = CapacityCheckService(req)
    det = cap._check_deflection()[0]
    limit = cap.static.L / 600 * 1000

    ok = g0 > -0.05
    if not ok:
        all_ok = False
    print(
        f"{label:<16}{det['demand']:<16.1f}{limit:<12.1f}"
        f"{ratio:<12.3f}{g0:<+12.4f}{'OK' if ok else 'FAIL'}"
    )

print("-" * 90)
print(f"总体: {'全部一致' if all_ok else '存在不一致'}")

# 完整可靠度
print()
print("=" * 90)
print("完整可靠度结果")
print("=" * 90)
for label, sp, bt, gt, w, h, ln in CASES:
    req = BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=sp, spanType="single", bridgeType=[bt], girderType=gt,
            deckWidth=w, laneCount=ln, girderHeight=h, girderHeightMode="manual",
        ),
        materialParams=MaterialParams(),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(safetyGrade=1),
    )
    r = BridgeReliabilityService(req).analyze()
    s = r["summary"]
    print(f"\n{label}   βmin={s['minBeta']:.2f}  ({s['controllingCase']})")
    for ls in r["limitStates"]:
        mark = "PASS" if ls["passed"] else "FAIL"
        print(f"  {ls['name']:<16} β={ls['beta']:>8.2f}  目标={ls['betaTarget']:<5} {mark}")
