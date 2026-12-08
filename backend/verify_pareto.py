"""验证帕累托前沿的正确性与工程合理性。"""
import sys
import io
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.optimization.pareto import ParetoFrontier

results = []


def check(label, cond, detail=""):
    results.append(cond)
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="帕累托测试", location="x"),
    basicParams=BridgeBasicParams(
        totalLength=30, spanType="single",
        bridgeType=["SIMPLY_SUPPORTED"], girderType="T_BEAM",
        deckWidth=12, laneCount=2, girderHeight=2.5,
        girderHeightMode="manual",
    ),
    materialParams=MaterialParams(),
    loadParams=LoadParams(),
    designRequirements=DesignRequirements(safetyGrade=1),
)

print("=" * 92)
print("帕累托前沿：造价 - 可靠度权衡")
print("=" * 92)

t0 = time.time()
pf = ParetoFrontier(req)
# 使用默认 β 序列（覆盖规范目标与更高安全水平）
res = pf.compute(h_steps=8, bisect_iter=10)
dt = time.time() - t0

print(f"耗时 {dt:.1f}s")
print()
print(f"{'目标β':<10}{'可行':<8}{'梁高m':<10}{'配筋率%':<11}{'实际β':<10}{'造价万元':<12}")
print("-" * 92)
for p in res["points"]:
    if p["feasible"]:
        print(
            f"{p['betaTarget']:<10}{'是':<8}{p['girderHeight']:<10.3f}"
            f"{p['rebarRatio']*100:<11.2f}{p['betaAchieved']:<10.2f}{p['cost']:<12.1f}"
        )
    else:
        print(f"{p['betaTarget']:<10}{'否':<8}{'-':<10}{'-':<11}{'-':<10}{'-':<12}")

print()
print("边际成本:")
print("-" * 92)
for m in res["marginalCost"]:
    print(f"  β {m['fromBeta']:.1f} → {m['toBeta']:.1f}: "
          f"造价变化 {m['deltaCost']:+.1f} 万元  "
          f"（{m['costPerBeta']:.1f} 万元/β）" if m["costPerBeta"] is not None else "")

print()
print("结论:", res["conclusion"])

print()
print("=" * 92)
print("合理性检查")
print("=" * 92)

pts = [p for p in res["points"] if p["feasible"]]
check("得到至少 3 个前沿点", len(pts) >= 3, f"{len(pts)} 个")

if len(pts) >= 2:
    # 核心性质：目标 β 越高，造价应不降低（帕累托性）
    monotone = all(
        pts[i + 1]["cost"] >= pts[i]["cost"] - 0.01
        for i in range(len(pts) - 1)
    )
    check("造价随目标 β 单调不减（帕累托性）", monotone,
          "  ".join(f"{p['betaTarget']:.1f}:{p['cost']:.0f}" for p in pts))

    # 实际达到的 β 应不低于目标
    meets = all(p["betaAchieved"] >= p["betaTarget"] - 0.05 for p in pts)
    check("实际 β 满足目标", meets,
          f"最低 {min(p['betaAchieved'] - p['betaTarget'] for p in pts):+.2f}")

    # 造价应有明显梯度（不是一条水平线）
    cost_span = pts[-1]["cost"] - pts[0]["cost"]
    check("造价有区分度", cost_span > 1.0, f"跨度 {cost_span:.1f} 万元")

check("含规范参照线", len(res["referenceLines"]) >= 3,
      f"{len(res['referenceLines'])} 条")
check("含推荐点", res["recommended"] is not None,
      f"β={res['recommended']['betaTarget'] if res['recommended'] else 'None'}")
check("耗时可接受", dt < 180, f"{dt:.1f}s")

print()
print("=" * 92)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 92)
sys.exit(0 if all(results) else 1)
