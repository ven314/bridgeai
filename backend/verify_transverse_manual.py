"""验证横向分布手动覆盖功能。"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.static_analysis import StaticAnalysisService

results = []


def check(label, cond, detail=""):
    results.append(cond)
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def build(**kw):
    base = dict(
        totalLength=30, spanType="single",
        bridgeType=["SIMPLY_SUPPORTED"], girderType="T_BEAM",
        deckWidth=12, laneCount=2, girderHeight=2.5,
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


print("=" * 84)
print("测试 1：默认自动计算")
print("=" * 84)
req = build()
s = StaticAnalysisService(req)
td = s.transverse_distribution()
print(f"  梁数={td['girderCount']}  间距={td['spacing']}m")
print(f"  方法={td['method']}")
print(f"  跨中 η={td['maxCoefficient']:.4f}  支点 η={td['supportMaxCoefficient']:.4f}")
print(f"  手动覆盖={td['manuallyOverridden']}")
check("默认不标记手动", not td["manuallyOverridden"])
check("梁数合理", 3 <= td["girderCount"] <= 10, f"{td['girderCount']}")

print()
print("=" * 84)
print("测试 2：手动指定梁数与间距")
print("=" * 84)
req2 = build(girdersCount=6, girderSpacing=2.0)
s2 = StaticAnalysisService(req2)
td2 = s2.transverse_distribution()
print(f"  梁数={td2['girderCount']}  间距={td2['spacing']}m")
print(f"  跨中 η={td2['maxCoefficient']:.4f}")
check("梁数按指定", td2["girderCount"] == 6, f"{td2['girderCount']}")
check("间距按指定", abs(td2["spacing"] - 2.0) < 1e-6, f"{td2['spacing']}")

print()
print("=" * 84)
print("测试 3：手动覆盖分布系数")
print("=" * 84)
req3 = build(transverseEtaMoment=0.55, transverseEtaShear=0.48)
s3 = StaticAnalysisService(req3)
td3 = s3.transverse_distribution()
print(f"  跨中 η={td3['maxCoefficient']:.4f}（计算值 {td3['computedEtaMoment']:.4f}）")
print(f"  支点 η={td3['supportMaxCoefficient']:.4f}（计算值 {td3['computedEtaShear']:.4f}）")
print(f"  标记={td3['manuallyOverridden']}")
print(f"  说明={td3['note'][:60]}")
check("跨中系数按指定", abs(td3["maxCoefficient"] - 0.55) < 1e-6)
check("支点系数按指定", abs(td3["supportMaxCoefficient"] - 0.48) < 1e-6)
check("标记为手动覆盖", td3["manuallyOverridden"])
check("保留计算值供对照",
      td3["computedEtaMoment"] != td3["maxCoefficient"])

print()
print("=" * 84)
print("测试 4：手动覆盖影响单梁内力")
print("=" * 84)
r_default = StaticAnalysisService(build()).run()
r_custom = StaticAnalysisService(build(transverseEtaMoment=0.60)).run()

m_def = r_default["summary"]["designMomentSingle"]
m_cus = r_custom["summary"]["designMomentSingle"]
print(f"  默认 η 下单梁设计弯矩 = {m_def:.1f} kN·m")
print(f"  指定 η=0.60 时        = {m_cus:.1f} kN·m")
check("覆盖后单梁弯矩改变", abs(m_cus - m_def) > 1.0,
      f"差 {abs(m_cus - m_def):.1f}")
check("η 增大则弯矩增大", m_cus > m_def)

print()
print("=" * 84)
print("测试 5：指定计算方法")
print("=" * 84)
for m in ("lever", "eccentric", "rigid", "auto"):
    s_m = StaticAnalysisService(build(transverseMethod=m))
    td_m = s_m.transverse_distribution()
    print(f"  method={m:<10} → {td_m['method']}  η={td_m['maxCoefficient']:.4f}")
check("指定方法生效",
      StaticAnalysisService(build(transverseMethod="lever"))
      .transverse_distribution()["method"] == "杠杆原理法")

print()
print("=" * 84)
print("测试 6：箱梁不参与分配")
print("=" * 84)
req_box = build(girderType="BOX_SINGLE")
td_box = StaticAnalysisService(req_box).transverse_distribution()
print(f"  箱梁: 梁数={td_box['girderCount']}  η={td_box['maxCoefficient']}")
check("箱梁 η=1.0", td_box["maxCoefficient"] == 1.0)
check("箱梁不标记手动", not td_box["manuallyOverridden"])

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
