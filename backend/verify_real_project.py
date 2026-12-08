"""
真实项目回归：3×30m 先简支后连续 T 梁桥

用途
────
这是一个「端到端」验证：用真实工程参数跑通全链路，
检查各模块的数值是否落在工程合理区间。

与单元级验证的区别
──────────────────
其他 verify_*.py 用闭式解校验单个公式；
本脚本检查「多个模块串联后整体是否合理」——
能发现单元测试抓不到的跨模块问题。

实测中发现并修复的问题
──────────────────────
1. 施工方法误判为「支架现浇」→ 改为预制 T 梁优先判「预制拼装」
2. 造价虚高 39%（1304万 vs 实际约600-900万）
   → 单位造价表偏高 + span_cost_factor 误传总长而非跨径
3. 施工阶段只建单跨模型 → 改为按实际跨径数组建模

已知局限（保留并记录，不掩盖）
──────────────────────────────
· 施工阶段 1（简支）按连续梁受力计算，弯矩低估 36%、挠度低估 47%
  → 已在结果中给出 simpleSupportCheck 理论对照
"""

import sys
import io
import json
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)

OUT = Path(__file__).resolve().parent / "real-project-output"
OUT.mkdir(exist_ok=True)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def in_range(v, lo, hi):
    return v is not None and lo <= v <= hi


# ══════════════════════════════════════════════════════════════
# 项目配置（真实工程场景）
# ══════════════════════════════════════════════════════════════

req = BridgeDesignRequest(
    projectInfo=ProjectInfo(
        projectName="某高速公路跨河大桥",
        location="河北省保定市",
        designCompany="某公路勘察设计院",
    ),
    basicParams=BridgeBasicParams(
        totalLength=90.0,
        spanType="multi",
        spanCount=3,
        bridgeType=["CONTINUOUS"],
        girderType="T_BEAM",
        deckWidth=12.0,
        girderHeight=2.0,
        girderHeightMode="manual",
        laneCount=2,
        girdersCount=5,
        girderSpacing=2.4,
    ),
    materialParams=MaterialParams(
        mainGirderConcrete="C50",
        pierConcrete="C40",
        rebarGrade="HRB400",
        usePrestress=True,
        prestressType="strand",
        prestressGrade="1860",
        pavementType="asphalt",
        pavementThickness=10,
    ),
    loadParams=LoadParams(
        vehicleLoadGrade="HIGHWAY_I",
        sidewalkLoad=3.0,
        basicWindSpeed=27.5,
        terrainCategory="B",
        seismicIntensity="7",
        siteCategory="II",
        seismicGroup="FIRST",
        enableDynamicWind=True,
        enableTimeHistory=True,
    ),
    designRequirements=DesignRequirements(
        designLife=100,
        safetyGrade=1,
        environmentCategory="II",
        optimizationGoals=["cost", "safety"],
    ),
)

print("=" * 86)
print("真实项目回归：3×30m 先简支后连续 T 梁桥")
print("=" * 86)

# ══════════════════════════════════════════════════════════════
# 1. 静力分析
# ══════════════════════════════════════════════════════════════

print()
print("① 静力分析")
from app.services.analysis.static_analysis import StaticAnalysisService

static = StaticAnalysisService(req).run()
sm = static["summary"]

print(f"  恒载 {sm.get('deadLoadIntensity', 0):.1f} kN/m，"
      f"截面积 {sm.get('sectionArea', 0):.3f} m²，"
      f"{sm.get('girderCount', 0)} 片梁")

check("恒载集度合理", in_range(sm.get("deadLoadIntensity"), 150, 400),
      f"{sm.get('deadLoadIntensity', 0):.1f} kN/m")
check("截面面积合理", in_range(sm.get("sectionArea"), 3, 12),
      f"{sm.get('sectionArea', 0):.3f} m²")
check("梁片数正确", sm.get("girderCount") == 5, str(sm.get("girderCount")))

# 横向分布
td = static.get("transverseDistribution", {})
if td:
    coefs = td.get("coefficients", [])
    total_eta = sum(coefs)
    print(f"  横向分布 {td.get('method', '')}，系数 {[round(c, 3) for c in coefs]}")
    check("横向分布系数和≈1", abs(total_eta - 1.0) < 0.02, f"{total_eta:.3f}")
    check("控制梁 η 合理", in_range(td.get("maxCoefficient"), 0.2, 0.6),
          f"{td.get('maxCoefficient', 0):.4f}")

# 手算对照：连续梁中跨跨中 ≈ qL²/16
g = sm.get("deadLoadIntensity", 0)
M_hand = g * 30.0 ** 2 / 16
ratio = sm.get("designMoment", 0) / M_hand if M_hand else 0
print(f"  设计弯矩 {sm.get('designMoment', 0):,.0f} kN·m，"
      f"手算恒载 {M_hand:,.0f}，比值 {ratio:.2f}")
check("设计弯矩含活载放大", in_range(ratio, 1.2, 3.5), f"{ratio:.2f} 倍")

# ══════════════════════════════════════════════════════════════
# 2. 承载力验算
# ══════════════════════════════════════════════════════════════

print()
print("② 承载力验算")
from app.services.analysis.capacity_check import CapacityCheckService

cap = CapacityCheckService(req)
cap_res = cap.run()
csm = cap_res["summary"]

print(f"  As = {cap.As:,.0f} mm²，配筋率 {csm.get('rebarRatio', 0):.3f}%，"
      f"最大利用率 {csm.get('maxRatio', 0):.3f}")

check("配筋率合理", in_range(csm.get("rebarRatio"), 0.2, 3.0),
      f"{csm.get('rebarRatio', 0):.3f}%")
check("承载力满足", csm.get("maxRatio", 0) <= 1.0,
      f"利用率 {csm.get('maxRatio', 0):.3f}")
check("各项均通过", cap_res.get("passed") is True)

# ══════════════════════════════════════════════════════════════
# 3. 抗风抗震
# ══════════════════════════════════════════════════════════════

print()
print("③ 抗风与抗震")
from app.services.analysis.wind_analysis import WindAnalysisService
from app.services.analysis.seismic_analysis import SeismicAnalysisService

wind = WindAnalysisService(req).run()
seis = SeismicAnalysisService(req).run()

fl = wind.get("flutter", {})
print(f"  颤振临界风速 {fl.get('criticalWindSpeed', 0):.1f} m/s，"
      f"安全系数 {fl.get('safetyFactor', 0):.2f}")
check("抗风通过", wind.get("passed") is True)
check("颤振安全系数 > 1.2", fl.get("safetyFactor", 0) > 1.2,
      f"{fl.get('safetyFactor', 0):.2f}")

dc = seis.get("dynamicCharacteristics", {})
T1 = dc.get("fundamentalPeriod", 0)
print(f"  基本周期 T1 = {T1:.3f} s")
# 多方法对照：解析解 0.253 / Rayleigh 0.285 / 经验公式 0.137 /
# 铁路桥规 0.190 / 装配式实测 0.24~0.36 → 取宽区间排除数量级错误
check("基本周期量级正确", in_range(T1, 0.10, 0.60), f"{T1:.3f} s")
check("抗震通过", seis.get("passed") is True)

# ══════════════════════════════════════════════════════════════
# 4. 可靠度
# ══════════════════════════════════════════════════════════════

print()
print("④ 可靠度分析")
from app.services.reliability.bridge_reliability import BridgeReliabilityService

rel = BridgeReliabilityService(req).analyze()
rels = rel["summary"]

print(f"  βmin = {rels.get('minBeta', 0):.2f}（目标 {rels.get('controlTarget', '—')}）")
for ls in rel["limitStates"][:2]:
    print(f"    {ls['name']}: β={ls['beta']:.2f}")

check("β 量级正确", in_range(rels.get("minBeta"), 1.5, 20.0),
      f"{rels.get('minBeta', 0):.2f}")
check("可靠度满足", rels.get("allPassed") is True)

# ══════════════════════════════════════════════════════════════
# 5. 全寿命成本（重点：实测修复过造价偏高）
# ══════════════════════════════════════════════════════════════

print()
print("⑤ 全寿命周期成本")
from app.services.lifecycle import (
    LifeCycleCostService, reliability_to_annual_pf, SOCIAL_DISCOUNT_RATE,
)
from app.data.standards.costs import (
    BRIDGE_TYPE_UNIT_COST, span_cost_factor, main_span,
)

area = 90.0 * 12.0
unit = BRIDGE_TYPE_UNIT_COST.get("CONTINUOUS", 0.68)
spans = [30.0, 30.0, 30.0]
factor = span_cost_factor(main_span(spans))
initial = area * unit * factor
per_m2 = initial * 10000 / area

print(f"  桥面面积 {area:,.0f} m²")
print(f"  单位造价 {unit} 万元/m² × 跨径修正 {factor:.2f}")
print(f"  初始造价 {initial:,.0f} 万元（{per_m2:,.0f} 元/m²）")

# 高速公路桥梁综合造价工程实际 4000~9000 元/m²
check("单位面积造价合理", in_range(per_m2, 3500, 9500), f"{per_m2:,.0f} 元/m²")
check("跨径修正用单跨而非总长", factor <= 1.05, f"{factor:.2f}")

annual_pf = reliability_to_annual_pf(rels.get("minBeta", 4.2), 100)
lcc = LifeCycleCostService(
    initial_cost_wan=initial,
    design_life=100,
    discount_rate=SOCIAL_DISCOUNT_RATE,
    deck_area_m2=area,
    annual_failure_prob=annual_pf,
).compute()
ls = lcc["summary"]

print(f"  全寿命总现值 {ls['totalPV']:,.0f} 万元（{ls['lifeCycleFactor']:.2f} 倍）")
check("成本系数合理", in_range(ls["lifeCycleFactor"], 1.2, 3.0),
      f"{ls['lifeCycleFactor']:.2f}")

# ══════════════════════════════════════════════════════════════
# 6. 施工阶段（重点：实测修复过方法误判与单跨模型）
# ══════════════════════════════════════════════════════════════

print()
print("⑥ 施工阶段分析")
from app.services.analysis.construction_stage import ConstructionStageService

cs = ConstructionStageService(req).analyze(segments=6)
css = cs["summary"]

print(f"  施工方法 {cs['methodName']}")
print(f"  阶段数 {css['stageCount']}，最大弯矩 {css['maxStageMoment']:,.0f} kN·m")

# 预制 T 梁 + 连续梁 → 必须判为预制拼装
check("施工方法为预制拼装", cs["method"] == "precast", cs["method"])

# 阶段名应体现跨数
stage_names = [s["name"] for s in cs["stages"]]
check("阶段名体现 3 跨",
      any("3 跨" in n for n in stage_names), str(stage_names[:1]))

# 简支理论对照应存在
sc = cs.get("simpleSupportCheck")
check("提供简支理论对照", sc is not None)
if sc:
    print(f"  简支理论 M={sc['M_simple']:,.0f} vs 计算 {sc['M_computed']:,.0f}"
          f"（{sc['M_ratio']:.2f}）")
    check("简支对照比值已记录", 0 < sc["M_ratio"] < 1.0, f"{sc['M_ratio']:.3f}")

if cs.get("creep"):
    cr = cs["creep"]["summary"]
    print(f"  徐变系数 φ(∞) = {cr['phiInfinity']:.3f}")
    check("徐变系数合理", in_range(cr["phiInfinity"], 1.5, 3.5),
          f"{cr['phiInfinity']:.3f}")

if cs.get("prestress"):
    ps = cs["prestress"]["summary"]
    print(f"  预应力损失 {ps['averageLossRatio']:.1f}%")
    check("预应力损失合理", in_range(ps["averageLossRatio"], 10, 30),
          f"{ps['averageLossRatio']:.1f}%")

# ══════════════════════════════════════════════════════════════
# 7. 施工图
# ══════════════════════════════════════════════════════════════

print()
print("⑦ 施工图生成")
from app.services.drafting.elevation import ElevationDrawing
from app.services.drafting.cross_section import CrossSectionDrawing
from app.services.drafting.rebar_drawing import RebarDrawing
from app.services.drafting.details import DetailDrawing

el = ElevationDrawing(req)
csw = CrossSectionDrawing(req)
rb = RebarDrawing(req)
dd = DetailDrawing(req)

svgs = {
    "B-01": el.render(),
    "B-02": csw.render(),
    "B-03": rb.render(),
    "D-01": dd.render_all(),
}
for k, v in svgs.items():
    (OUT / f"{k}.svg").write_text(v, encoding="utf-8")
    print(f"  {k}: {len(v):,} 字符")

check("四张图纸均生成", all(len(v) > 3000 for v in svgs.values()))

meta_d = dd.metadata()
print(f"  支座 {meta_d['bearingSize']}，伸缩缝 {meta_d['expansionGap']:.0f} mm")
bearing_w = int(meta_d["bearingSize"].split("×")[0])
check("支座规格合理", in_range(bearing_w, 200, 800), f"{bearing_w} mm")
check("伸缩缝宽度合理", in_range(meta_d["expansionGap"], 40, 200),
      f"{meta_d['expansionGap']:.0f} mm")

# ══════════════════════════════════════════════════════════════
# 汇总
# ══════════════════════════════════════════════════════════════

print()
print("=" * 86)
passed = sum(results)
total = len(results)
print(f"总体: {passed}/{total} 通过")
if passed < total:
    print(f"  ⚠ 有 {total - passed} 项未通过")
print("=" * 86)

(OUT / "regression.json").write_text(
    json.dumps({
        "project": req.projectInfo.projectName,
        "checks": total,
        "passed": passed,
        "static": {"deadLoad": sm.get("deadLoadIntensity"),
                   "designMoment": sm.get("designMoment")},
        "capacity": {"rebarArea": cap.As,
                     "rebarRatio": csm.get("rebarRatio"),
                     "maxRatio": csm.get("maxRatio")},
        "reliability": {"minBeta": rels.get("minBeta")},
        "lifecycle": {"initialCost": ls["initialCost"],
                      "totalPV": ls["totalPV"],
                      "perM2": round(per_m2)},
        "construction": {"method": cs["methodName"],
                         "simpleSupportCheck": sc},
    }, ensure_ascii=False, indent=2),
    encoding="utf-8",
)

sys.exit(0 if passed == total else 1)
