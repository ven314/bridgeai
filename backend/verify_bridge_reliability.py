"""测试桥梁可靠度分析（直接 FORM，不用响应面外推）。"""
import sys
import io
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.reliability.bridge_reliability import BridgeReliabilityService


def build(span, btype, gtype, width, height, lanes, safety=1):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="可靠度", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=span, spanType="single", bridgeType=[btype],
            girderType=gtype, deckWidth=width, laneCount=lanes,
            girderHeight=height, girderHeightMode="manual",
        ),
        materialParams=MaterialParams(),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(safetyGrade=safety),
    )


CASES = [
    ("30m 简支 T 梁", build(30, "SIMPLY_SUPPORTED", "T_BEAM", 12, 2.5, 2)),
    ("50m 简支 箱梁", build(50, "SIMPLY_SUPPORTED", "BOX_SINGLE", 12, 2.8, 2)),
    ("3×30m 连续", build(30, "CONTINUOUS", "BOX_DOUBLE", 16, 2.0, 4)),
]

for label, req in CASES:
    print("=" * 90)
    print(label)
    print("=" * 90)
    t0 = time.perf_counter()
    svc = BridgeReliabilityService(req)
    r = svc.analyze(use_response_surface=False)
    dt = time.perf_counter() - t0

    print(f"  耗时 {dt*1000:.0f} ms")
    print()
    print(f"  {'极限状态':<20}{'β':<10}{'目标':<8}{'Pf':<14}{'判定':<8}{'迭代':<6}{'g(x*)':<10}")
    print("  " + "-" * 86)
    for ls in r["limitStates"]:
        mark = "PASS" if ls["passed"] else "FAIL"
        print(
            f"  {ls['name']:<20}{ls['beta']:<10.3f}{ls['betaTarget']:<8}"
            f"{ls['pf']:<14.3e}{mark:<8}{ls['iterations']:<6}"
            f"{ls['verification']['gTrue']:<10.4f}"
        )

    print()
    print("  灵敏度:")
    for ls in r["limitStates"]:
        top = ls["sensitivity"][:3]
        items = "  ".join(f"{t['label']} {t['alpha']:+.3f}" for t in top)
        print(f"    {ls['name']:<14} {items}")

    print()
    s = r["summary"]
    print(f"  控制工况: {s['controllingCase']}  β = {s['controllingBeta']:.3f}  "
          f"(目标 {r['limitStates'][0]['betaTarget']})")
    print(f"  全部满足: {s['allPassed']}")
    print()
