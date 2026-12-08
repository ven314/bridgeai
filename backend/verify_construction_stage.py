"""验证施工阶段分析服务。"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.construction_stage import ConstructionStageService

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def build(**kw):
    base = dict(
        totalLength=40, spanType="single",
        bridgeType=["CONTINUOUS"], girderType="BOX_SINGLE",
        deckWidth=12, laneCount=2, girderHeight=2.4,
        girderHeightMode="manual",
    )
    base.update(kw)
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(**base),
        materialParams=MaterialParams(),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


print("=" * 92)
print("测试 1：悬臂浇筑（40m 跨连续梁，跨径超过 35m）")
print("=" * 92)
req = build(totalLength=40, bridgeType=["CONTINUOUS"])
svc = ConstructionStageService(req)
print(f"  桥型={req.basicParams.bridgeType}  跨径={svc.spans}  梁高={svc.height}m")
print(f"  推定施工方法={svc.method}")
print(f"  EI={svc.EI:.3e} kN·m²  q={svc.q:.1f} kN/m")
print()

res = svc.analyze(segments=6)
print(f"  方法={res['methodName']}  阶段数={res['summary']['stageCount']}")
print()
print(f"  {'阶段':<26}{'进度':<9}{'maxM':<12}{'minM':<12}{'墩顶M':<12}{'挠度mm'}")
print("  " + "-" * 82)
for st in res["stages"]:
    print(f"  {st['name']:<26}{st['progress']:>5.1f}%   "
          f"{st['maxMoment']:<12.1f}{st['minMoment']:<12.1f}"
          f"{st['supportMoment']:<12.1f}{st['maxDeflection']:<10.2f}")

print()
print(f"  施工阶段最大弯矩: {res['summary']['maxStageMoment']:.1f} kN·m")
print(f"  控制阶段: {res['summary']['controlStage']}")
print(f"  成桥弯矩: {res['summary']['finalMoment']:.1f} kN·m")
print(f"  体系转换重分布: {res['summary']['redistribution']:+.1f}%")
if res["summary"].get("redistributionNote"):
    print(f"  说明: {res['summary']['redistributionNote']}")

check("推定悬臂浇筑", res["method"] == "cantilever", res["method"])
check("阶段数 >= 5", res["summary"]["stageCount"] >= 5, f"{res['summary']['stageCount']}")
check("有控制阶段", len(res["summary"]["controlStage"]) > 0)
check("弯矩合理", 0 < res["summary"]["maxStageMoment"] < 1e7,
      f"{res['summary']['maxStageMoment']:.0f}")
check("悬臂阶段墩顶弯矩为负",
      any(st["supportMoment"] < 0 for st in res["stages"][:3]),
      f"{[round(s['supportMoment']) for s in res['stages'][:3]]}")
check("含限制说明", len(res["limitations"]) >= 3)

print()
print("=" * 92)
print("测试 2：支架现浇")
print("=" * 92)
req2 = build(totalLength=25, bridgeType=["CONTINUOUS"])
svc2 = ConstructionStageService(req2)
res2 = svc2.analyze(segments=4)
print(f"  方法={res2['methodName']}  阶段数={res2['summary']['stageCount']}")
for st in res2["stages"]:
    print(f"    {st['name']:<26} maxM={st['maxMoment']:>10.1f}  "
          f"挠度={st['maxDeflection']:>8.2f}mm")
check("支架现浇有 2 个阶段", res2["summary"]["stageCount"] == 2)

print()
print("=" * 92)
print("测试 3：预制拼装")
print("=" * 92)
req3 = build(totalLength=30, spanType="single", bridgeType=["SIMPLY_SUPPORTED"],
             girderType="T_BEAM")
svc3 = ConstructionStageService(req3)
res3 = svc3.analyze(segments=4)
print(f"  方法={res3['methodName']}  阶段数={res3['summary']['stageCount']}")
for st in res3["stages"]:
    print(f"    {st['name']:<26} maxM={st['maxMoment']:>10.1f}  "
          f"挠度={st['maxDeflection']:>8.2f}mm")
check("预制拼装可分析", res3["summary"]["stageCount"] >= 2)

print()
print("=" * 92)
print("测试 4：大跨连续梁自动选悬臂浇筑")
print("=" * 92)
req4 = build(totalLength=120, spanType="multi", spanCount=3,
             bridgeType=["CONTINUOUS"], girderHeight=6.0)
svc4 = ConstructionStageService(req4)
print(f"  跨径={svc4.spans}  推定方法={svc4.method}")
check("大跨自动选悬臂", svc4.method == "cantilever", svc4.method)

print()
print("=" * 92)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 92)
sys.exit(0 if all(results) else 1)
