"""
全链路管线验证

验证目的
────────
确保拱桥和刚构桥走完整设计流程时，每个环节都得到正确结果。

背景
────
v3.9.0 引入有限元和简单桥型后，下游管线仍是按梁桥写的。
审计发现 3 个断裂：

    ① 拱桥承载力按「纯弯」算 → 利用率 3.454（超 3.4 倍）
       正确应为「偏心受压」，利用率 0.05~0.7
    ② 拱桥可靠度崩溃（max() empty）→ 后又出现 β = -8217
       正确应为有限值（负值表示该极限状态不满足）
    ③ 刚构承载力未纳入墩身内力

本脚本把这些固化为回归检查。
"""

import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def build(bt, L, g, h, sc=None, w=12.0):
    bp = dict(
        totalLength=L, spanType="multi" if sc else "single",
        bridgeType=[bt], girderType=g, deckWidth=w,
        girderHeight=h, girderHeightMode="manual", laneCount=2,
    )
    if sc:
        bp["spanCount"] = sc
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="管线", location="x"),
        basicParams=BridgeBasicParams(**bp),
        materialParams=MaterialParams(mainGirderConcrete="C50",
                                      usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I",
                              seismicIntensity="7"),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


print("=" * 84)
print("全链路管线验证")
print("=" * 84)

# ══════════════════════════════════════════════════════════════
# ① 拱桥承载力：必须是偏压，不是纯弯
# ══════════════════════════════════════════════════════════════

print()
print("① 拱桥承载力（偏心受压）")
print("-" * 84)

from app.services.analysis.capacity_check import CapacityCheckService

req_arch = build("ARCH", 100, "BOX_SINGLE", 1.5)
cap = CapacityCheckService(req_arch)
cr = cap.run()
csm = cr["summary"]

print(f"  方法: {cr.get('method', '—')}")
print(f"  轴力: {csm['designAxial']:,.0f} kN")
print(f"  弯矩: {csm['designMoment']:,.0f} kN·m")
print(f"  偏心距: {csm['eccentricity']:.1f} mm")
print()
print(f"  {'验算项':<18}{'需求':<14}{'能力':<14}{'利用率':<10}{'结论'}")
print("  " + "-" * 62)

all_checks = cr["flexure"] + cr["shear"]
for c in all_checks:
    print(f"  {c['name']:<18}{c['demand']:<14,.1f}{c['capacity']:<14,.1f}"
          f"{c['ratio']:<10.3f}{'✓' if c['passed'] else '✗'}")

check("拱桥走偏压分支", cr.get("bridgeType") == "ARCH")
check("验算含轴力项", csm["designAxial"] > 0,
      f"{csm['designAxial']:,.0f} kN")

# 偏压承载力利用率应很小（轴压远比需求大）
ecc_check = next((c for c in all_checks
                  if "偏压" in c["name"]), None)
check("偏压承载力利用率<0.5",
      ecc_check is not None and ecc_check["ratio"] < 0.5,
      f"{ecc_check['ratio'] if ecc_check else 'N/A'}")

# 不再有纯弯的荒谬利用率
check("无纯弯荒谬结果", csm["maxRatio"] < 3.0,
      f"maxRatio={csm['maxRatio']}")

# 偏心距验算存在
ecc_e = next((c for c in all_checks if "偏心距" in c["name"]), None)
check("含偏心距验算", ecc_e is not None)

# ══════════════════════════════════════════════════════════════
# ② 拱桥可靠度：不崩溃，给出有限值
# ══════════════════════════════════════════════════════════════

print()
print("② 拱桥可靠度")
print("-" * 84)

from app.services.reliability.bridge_reliability import BridgeReliabilityService

try:
    rel = BridgeReliabilityService(req_arch).analyze()
    rs = rel["summary"]
    states = rel["limitStates"]

    print(f"  βmin = {rs['minBeta']:.2f}")
    print(f"  极限状态数 = {len(states)}")
    print()
    print(f"  {'状态':<20}{'β':<10}{'目标':<10}{'结论'}")
    print("  " + "-" * 50)
    for st in states:
        print(f"  {st['name']:<20}{st['beta']:<10.2f}"
              f"{st['betaTarget']:<10.1f}"
              f"{'✓' if st['passed'] else '✗'}")

    check("拱桥可靠度不崩溃", True)
    check("含拱桥专用极限状态",
          any("拱" in s["name"] for s in states),
          f"{len(states)} 个")
    # β 应为有限值（不能是 -8217 这种失控值）
    check("β 为有限合理值", abs(rs["minBeta"]) < 20,
          f"{rs['minBeta']:.2f}")
except Exception as e:
    check("拱桥可靠度不崩溃", False, f"{type(e).__name__}: {e}")

# ══════════════════════════════════════════════════════════════
# ③ 刚构桥：框架分析 + 墩身内力
# ══════════════════════════════════════════════════════════════

print()
print("③ 刚构桥（框架分析）")
print("-" * 84)

from app.services.analysis.static_analysis import StaticAnalysisService

req_rf = build("RIGID_FRAME", 120, "BOX_SINGLE", 2.5, sc=3)
st = StaticAnalysisService(req_rf).run()
sm = st["summary"]

print(f"  方法: {st.get('method', '—')}")
print(f"  主梁弯矩: {sm['designMoment']:,.0f} kN·m")
print(f"  墩身弯矩: {sm.get('designPierMoment', 0):,.0f} kN·m")
print(f"  框架减小: {sm.get('frameReduction', 0):.1f}%")

check("刚构走框架分析", "有限元" in st.get("method", "") or
      "框架" in st.get("method", ""))
check("给出墩身弯矩", sm.get("designPierMoment", 0) > 0,
      f"{sm.get('designPierMoment', 0):,.0f}")
check("主梁弯矩小于梁模型",
      sm["designMoment"] < sm.get("M_beamModel", 1e9),
      f"{sm['designMoment']:,.0f} < {sm.get('M_beamModel', 0):,.0f}")

# ══════════════════════════════════════════════════════════════
# ④ 活载增量口径（关键）
# ══════════════════════════════════════════════════════════════

print()
print("④ 活载增量口径（防翻倍）")
print("-" * 84)

# 拱桥的 live 必须是增量，不能是工况总值
# 否则 dead + live 会翻倍，可靠度得到 β=-8217
live_list = st.get("liveLoad", []) + st.get("liveLoadSingle", [])

arch_st = StaticAnalysisService(req_arch).run()
arch_live = (arch_st.get("live", []) + arch_st.get("liveLoadSingle", []))
arch_dead = (arch_st.get("dead", []) + arch_st.get("deadLoadSingle", []))

if arch_live and arch_dead:
    live_axial = max(abs(x.get("axial", 0)) for x in arch_live)
    dead_axial = max(abs(x.get("axial", 0)) for x in arch_dead)
    total = live_axial + dead_axial

    print(f"  拱桥恒载轴力: {dead_axial:,.1f} kN")
    print(f"  拱桥活载增量: {live_axial:,.1f} kN")
    print(f"  合计: {total:,.1f} kN")
    print(f"  （若活载给总值，合计会翻倍到 36,890）")

    check("活载为增量（非总值）", live_axial < dead_axial * 0.5,
          f"{live_axial:,.1f} < {dead_axial*0.5:,.1f}")
    check("合计轴力合理", total < dead_axial * 1.5,
          f"{total:,.1f}")

# ══════════════════════════════════════════════════════════════
# ⑤ 三桥型全流程无崩溃
# ══════════════════════════════════════════════════════════════

print()
print("⑤ 三桥型全流程")
print("-" * 84)
print()
print(f"  {'桥型':<10}{'静力':<10}{'承载力':<10}{'可靠度':<10}{'计算书':<10}")
print("  " + "-" * 50)

from app.services.calculation_book import CalculationBookService

for name, bt, L, g, h, sc in (
    ("简支梁", "SIMPLY_SUPPORTED", 30, "T_BEAM", 2.0, None),
    ("刚构", "RIGID_FRAME", 120, "BOX_SINGLE", 2.5, 3),
    ("拱桥", "ARCH", 100, "BOX_SINGLE", 1.5, None),
):
    rq = build(bt, L, g, h, sc)
    ok_s = ok_c = ok_r = ok_b = False

    try:
        s_ = StaticAnalysisService(rq).run()
        ok_s = True
    except Exception:
        s_ = {}

    try:
        c_ = CapacityCheckService(rq).run()
        ok_c = True
    except Exception:
        c_ = {}

    try:
        BridgeReliabilityService(rq).analyze()
        ok_r = True
    except Exception:
        pass

    try:
        book = CalculationBookService(rq, {"staticAnalysis": s_,
                                           "capacityCheck": c_})
        html = book.generate()
        ok_b = len(html) > 5000
    except Exception:
        pass

    m = lambda b: "✓" if b else "✗"
    print(f"  {name:<10}{m(ok_s):<10}{m(ok_c):<10}{m(ok_r):<10}{m(ok_b):<10}")

    if bt == "ARCH":
        check("拱桥全流程通过", ok_s and ok_c and ok_r and ok_b)
    elif bt == "RIGID_FRAME":
        check("刚构全流程通过", ok_s and ok_c and ok_r and ok_b)

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
