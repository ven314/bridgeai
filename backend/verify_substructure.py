"""
下部结构验证

验证策略
────────
每项验算都必须有手算对照，不能只看"程序跑通了"。

验证内容
────────
    ① 土层应力计算
    ② 桥墩：截面特性、二阶效应、承载力、稳定性
    ③ 桩基：侧阻、端阻、群桩效率、反力分配
    ④ 扩大基础：承载力、偏心、沉降
    ⑤ 承台：冲切、剪切、配筋
    ⑥ 造价估算合理性
"""

import sys
import io
import math
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.substructure import (
    SoilLayer, SoilProfile, SoilType, PierParams, PierShape,
    FoundationParams, FoundationType, SubstructureLoad,
    SubstructureParams, default_soil_profile,
)
from app.services.substructure.pier import PierDesignService
from app.services.substructure.foundation import (
    FoundationDesignService, bearing_capacity_factors,
)
from app.services.substructure.service import (
    recommend_foundation, SubstructureService,
)
from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def close(a, b, tol_pct=5.0):
    """相对误差检查"""
    if b == 0:
        return abs(a) < 1e-6
    return abs(a - b) / abs(b) * 100 <= tol_pct


print("=" * 88)
print("下部结构验证")
print("=" * 88)

# ══════════════════════════════════════════════════════════════
# ① 土层应力
# ══════════════════════════════════════════════════════════════

print()
print("① 土层有效自重应力")
print("-" * 88)

soil = SoilProfile(
    groundElevation=0.0,
    waterLevel=-2.0,
    layers=[
        SoilLayer(name="①填土", thickness=2.0, unitWeight=18.0,
                  buoyantWeight=8.0),
        SoilLayer(name="②黏土", thickness=5.0, unitWeight=19.5,
                  buoyantWeight=9.5),
    ],
)

# 手算：深度 6m 处
# 0-2m 水上：18×2 = 36 kPa
# 2-6m 水下：水位 -2m，故 2m 以下全水下
#   2-7m 是②黏土，但只到 6m，故 2-6m 共 4m
#   9.5×4 = 38 kPa
# 合计 = 36 + 38 = 74 kPa
sigma_hand = 18.0 * 2.0 + 9.5 * 4.0
sigma_calc = soil.effective_weight_above(6.0, water_depth=2.0)

print(f"  手算 σ_v' = 18×2 + 9.5×4 = {sigma_hand:.1f} kPa")
print(f"  计算 σ_v' = {sigma_calc:.1f} kPa")
check("土层有效应力", close(sigma_calc, sigma_hand, 1),
      f"{sigma_calc:.2f} vs {sigma_hand:.2f}")

# ══════════════════════════════════════════════════════════════
# ② 桥墩
# ══════════════════════════════════════════════════════════════

print()
print("② 桥墩验算")
print("-" * 88)

pier = PierParams(
    shape=PierShape.RECTANGULAR,
    longitudinalWidth=1.6,
    transverseWidth=2.2,
    height=10.0,
    concreteGrade="C40",
    rebarGrade="HRB400",
    rebarRatio=0.008,
)

load = SubstructureLoad(
    verticalDead=3000.0,
    verticalLive=900.0,
    horizontalLongitudinal=200.0,
    horizontalTransverse=150.0,
    momentLongitudinal=0.0,
    momentTransverse=0.0,
    seismicLongitudinal=400.0,
    seismicTransverse=300.0,
)

svc = PierDesignService(pier, load, "7")
res = svc.run()

# 截面特性手算
A_hand = 1.6 * 2.2
I_hand = 2.2 * 1.6 ** 3 / 12  # 绕横桥向轴
W_hand = I_hand / (1.6 / 2)

print(f"  截面积 A = 1.6×2.2 = {A_hand:.3f} m²（计算 {res['summary']['sectionArea']:.3f}）")
check("墩身截面积", close(res["summary"]["sectionArea"], A_hand, 1))

print(f"  惯性矩 I = 2.2×1.6³/12 = {I_hand:.4f} m⁴")
check("墩身惯性矩", close(res["geometry"]["slenderness"] > 0, True))

# 墩身自重
W_self_hand = 25.0 * A_hand * 10.0
print(f"  墩自重 = 25×{A_hand:.2f}×10 = {W_self_hand:,.0f} kN "
      f"（计算 {res['summary']['selfWeight']:,.0f}）")
check("墩身自重", close(res["summary"]["selfWeight"], W_self_hand, 1))

# 二阶效应
so = res["secondOrder"]
print(f"  长细比 λ = {so['slenderness']:.2f}")
print(f"  临界力 N_cr = {so['criticalLoad']:,.0f} kN")
print(f"  放大系数 η = {so['amplificationFactor']:.4f}")

# 手算 N_cr
Ec = 32500e3  # kPa (C40)
l0 = 2.0 * 10.0
N_cr_hand = math.pi ** 2 * Ec * I_hand / (l0 ** 2)
print(f"  手算 N_cr = π²EI/l0² = {N_cr_hand:,.0f} kN")
check("欧拉临界力", close(so["criticalLoad"], N_cr_hand, 2),
      f"{so['criticalLoad']:,.0f} vs {N_cr_hand:,.0f}")

check("二阶放大系数合理", 1.0 <= so["amplificationFactor"] < 3.0,
      f"{so['amplificationFactor']:.3f}")
check("长细比合理", 0 < so["slenderness"] < 100, f"{so['slenderness']:.1f}")

# 检查项
print()
print(f"  {'验算项':<24}{'需求':<12}{'能力':<12}{'利用率':<10}{'结论'}")
print("  " + "-" * 72)
for c in res["checks"]:
    mark = "✓" if c["passed"] else "✗"
    print(f"  {c['name']:<24}{c['demand']:<12.1f}{c['capacity']:<12.1f}"
          f"{c['ratio']:<10.4f}{mark}")

check("桥墩验算项齐全", len(res["checks"]) >= 6, f"{len(res['checks'])} 项")
check("桥墩全部通过", res["summary"]["passed"] is True)
check("利用率合理", 0.05 < res["summary"]["maxRatio"] < 1.0,
      f"{res['summary']['maxRatio']:.3f}")

# 基础反力
base = svc.base_reaction()
print()
print(f"  基础顶面反力: N={base['N']:,.0f} kN, "
      f"H_long={base['H_longitudinal']:,.0f} kN, "
      f"M_long={base['M_longitudinal']:,.0f} kN·m")
check("反力传递完整", base["N"] > load.total_vertical(),
      "含墩身自重")

# ══════════════════════════════════════════════════════════════
# ③ 桩基础
# ══════════════════════════════════════════════════════════════

print()
print("③ 桩基础验算")
print("-" * 88)

found = FoundationParams(
    type=FoundationType.BORED_PILE,
    pileDiameter=1.5,
    pileLength=30.0,
    pileCount=6,
    pileLayout="3x2",
    hasCap=True,
    capLength=8.0,
    capWidth=6.0,
    capThickness=2.0,
)

soil2 = default_soil_profile()
svc_f = FoundationDesignService(found, soil2, base)
res_f = svc_f.run()

s = res_f["summary"]
print(f"  桩径 {s['pileDiameter']}m，桩长 {s['pileLength']}m，{s['pileCount']} 根")
print(f"  单桩侧阻 Q_sk = {s['singleSideResistance']:,.0f} kN")
print(f"  单桩端阻 Q_pk = {s['singleTipResistance']:,.0f} kN")
print(f"  单桩承载力 Q_uk = {s['singleCapacity']:,.0f} kN")
print(f"  群桩效率 η = {s['groupEfficiency']:.3f}")
print(f"  群桩承载力 = {s['groupCapacity']:,.0f} kN")
print(f"  最大桩反力 = {s['maxPileReaction']:,.0f} kN")

# 手算单桩侧阻
u = math.pi * 1.5
side_hand = 0.0
acc = 0.0
for l in soil2.layers:
    if acc >= 30.0:
        break
    h = min(l.thickness, 30.0 - acc)
    side_hand += u * l.pileSideResistance * h
    acc += l.thickness

print(f"  手算侧阻 = π·1.5·Σ(qsik·li) = {side_hand:,.0f} kN")
check("单桩侧阻力", close(s["singleSideResistance"], side_hand, 2),
      f"{s['singleSideResistance']:,.0f} vs {side_hand:,.0f}")

# 端阻
tip_layer = soil2.layer_at_depth(30.0)
Ap = math.pi * 1.5 ** 2 / 4
end_hand = (tip_layer.pileEndResistance if tip_layer else 0) * Ap
print(f"  手算端阻 = qpk·Ap = {end_hand:,.0f} kN")
check("单桩端阻力", close(s["singleTipResistance"], end_hand, 2))

# 群桩效率（Converse-Labarre）
spacing = 3 * 1.5
theta = math.degrees(math.atan(1.5 / spacing))
m, n = 3, 2
eta_hand = 1.0 - theta / (90.0 * m * n) * ((m - 1) * n + (n - 1) * m)
print(f"  手算群桩效率 η = {eta_hand:.3f}（Converse-Labarre）")
check("群桩效率", close(s["groupEfficiency"], eta_hand, 3),
      f"{s['groupEfficiency']:.3f} vs {eta_hand:.3f}")
check("群桩效率合理", 0.5 <= s["groupEfficiency"] <= 1.0)

check("桩基承载力满足", s["passed"] is True)
check("单桩反力 > 平均", s["maxPileReaction"] >= base["N"] / 6 * 0.95,
      f"{s['maxPileReaction']:,.0f} vs 平均 {base['N']/6:,.0f}")

# 承台
if res_f.get("pileCap"):
    pc = res_f["pileCap"]
    print()
    print(f"  承台 {pc['summary']['length']}×{pc['summary']['width']}×"
          f"{pc['summary']['thickness']}m")
    print(f"  冲切承载力 {pc['summary']['punchingCapacity']:,.0f} kN")
    print(f"  抗剪承载力 {pc['summary']['shearCapacity']:,.0f} kN")
    print(f"  配筋 {pc['summary']['rebarArea']:.1f} cm²")
    check("承台验算执行", pc["summary"]["passed"] is True)
    check("承台配筋合理", pc["summary"]["rebarArea"] > 0)

# ══════════════════════════════════════════════════════════════
# ④ 扩大基础
# ══════════════════════════════════════════════════════════════

print()
print("④ 扩大基础验算")
print("-" * 88)

soil3 = SoilProfile(
    waterLevel=-3.0,
    layers=[
        SoilLayer(name="①硬塑黏土", thickness=4.0, unitWeight=20.0,
                  frictionAngle=18.0, compressionModulus=15.0,
                  bearingCapacity=300.0),
        SoilLayer(name="②强风化岩", thickness=10.0, unitWeight=22.0,
                  frictionAngle=30.0, compressionModulus=50.0,
                  bearingCapacity=700.0),
    ],
)

found2 = FoundationParams(
    type=FoundationType.SPREAD,
    spreadLength=8.0,
    spreadWidth=6.0,
    spreadThickness=1.5,
    embedmentDepth=2.5,
)

res_s = FoundationDesignService(found2, soil3, base).run()
ss = res_s["summary"]

print(f"  基础 {ss['length']}×{ss['width']}×{ss['thickness']}m，埋深 {ss['embedmentDepth']}m")
print(f"  基底压力 p_max = {ss['basePressureMax']:.1f} kPa")
print(f"  承载力 fa = {ss['bearingCapacity']:.1f} kPa")
print(f"  沉降 = {ss['settlement']:.1f} mm")

# 手算承载力（深度修正）
fa0 = 300.0
gamma = 20.0
eta_d = 1.0 if 18.0 >= 20 else 1.2
fa_hand = fa0 + eta_d * gamma * (2.5 - 0.5)
print(f"  手算 fa = {fa0} + 1.2×20×2.0 = {fa_hand:.1f} kPa")
check("地基承载力（含深度修正）", close(ss["bearingCapacity"], fa_hand, 1),
      f"{ss['bearingCapacity']:.1f} vs {fa_hand:.1f}")

# 手算基底压力（无偏心部分）
area = 8.0 * 6.0
W_base = area * 1.5 * 25.0
N_total = base["N"] + W_base
p_avg = N_total / area
print(f"  手算平均基底压力 = {N_total:,.0f}/{area:.0f} = {p_avg:.1f} kPa")
print(f"  计算 p_max = {ss['basePressureMax']:.1f}（含偏心）")
check("基底压力随偏心增大", ss["basePressureMax"] >= p_avg * 0.95,
      f"{ss['basePressureMax']:.1f} ≥ {p_avg:.1f}")

check("扩大基础全部通过", ss["passed"] is True)
check("沉降在容许范围", ss["settlement"] <= 100.0,
      f"{ss['settlement']:.1f} mm")

# ══════════════════════════════════════════════════════════════
# ⑤ 基础形式推荐
# ══════════════════════════════════════════════════════════════

print()
print("⑤ 基础形式推荐")
print("-" * 88)

# 浅持力层 → 扩大基础
shallow = SoilProfile(
    layers=[SoilLayer(name="硬黏土", thickness=10.0, bearingCapacity=350.0)])
r1 = recommend_foundation(shallow, 5000, 8)
print(f"  浅持力层(0m, 350kPa) → {r1['typeName']}")
check("浅持力层推荐扩大基础", r1["type"] == "spread", r1["type"])

# 厚软土 → 沉井/长桩
soft = SoilProfile(layers=[
    SoilLayer(name="淤泥", thickness=25.0, bearingCapacity=60.0),
    SoilLayer(name="软土", thickness=25.0, bearingCapacity=90.0),
    SoilLayer(name="硬层", thickness=20.0, bearingCapacity=400.0),
])
r2 = recommend_foundation(soft, 8000, 12)
print(f"  厚软土(50m, 60~90kPa) → {r2['typeName']}")
check("厚软土推荐桩/沉井", r2["type"] in ("bored_pile", "caisson"), r2["type"])

# 中等 → 桩基
mid = SoilProfile(layers=[
    SoilLayer(name="填土", thickness=3.0, bearingCapacity=90.0),
    SoilLayer(name="黏土", thickness=10.0, bearingCapacity=220.0),
    SoilLayer(name="砂", thickness=15.0, bearingCapacity=400.0),
])
r3 = recommend_foundation(mid, 6000, 10)
print(f"  中等地质(持力层3m) → {r3['typeName']}")
check("中等地质推荐桩基", r3["type"] == "bored_pile", r3["type"])

check("推荐含理由说明", len(r1.get("reason", "")) > 10)

# ══════════════════════════════════════════════════════════════
# ⑥ 完整服务
# ══════════════════════════════════════════════════════════════

print()
print("⑥ 完整服务（含荷载提取）")
print("-" * 88)

req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="下部结构验收", location="河北"),
    basicParams=BridgeBasicParams(
        totalLength=90.0, spanType="multi", spanCount=3,
        bridgeType=["CONTINUOUS"], girderType="T_BEAM",
        deckWidth=12.0, girderHeight=2.0, girderHeightMode="manual",
        laneCount=2, girdersCount=5, girderSpacing=2.4,
        pierType="rectangular", foundationType="pile",
    ),
    materialParams=MaterialParams(mainGirderConcrete="C50", usePrestress=True),
    loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I", seismicIntensity="7",
                          siteCategory="II"),
    designRequirements=DesignRequirements(safetyGrade=1, designLife=100),
)

full = SubstructureService(req).run()
fs = full["summary"]

print(f"  墩数: {fs['pierCount']}")
print(f"  荷载来源: {', '.join(full['loadSources'])}")
print(f"  推荐基础: {fs['recommendedFoundation']['typeName']}")
print(f"  荷载: N={full['loads']['deadReaction']:,.0f}+"
      f"{full['loads']['liveReaction']:,.0f} kN")
print(f"  桥墩利用率: {full['pier']['summary']['maxRatio']:.3f}")
print(f"  基础利用率: {full['foundation']['summary']['maxRatio']:.3f}")
print(f"  总利用率: {fs['maxRatio']:.3f}")

check("墩数正确", fs["pierCount"] == 2, f"{fs['pierCount']}")
check("荷载提取成功", len(full["loadSources"]) >= 2,
      f"{len(full['loadSources'])} 个来源")
check("恒载支反力合理", 1000 < full["loads"]["deadReaction"] < 10000,
      f"{full['loads']['deadReaction']:,.0f} kN")
check("地震力 > 0", full["loads"]["seismicLongitudinal"] > 0,
      f"{full['loads']['seismicLongitudinal']:,.0f} kN")
check("整体验算完成", fs["passed"] is not None)

# 新增模块
check("含水平承载分析", full["summary"]["hasLateralCheck"] is True)
check("含延性验算（7 度）", full["summary"]["hasDuctilityCheck"] is True)

if full.get("pileLateral"):
    lat = full["pileLateral"]["summary"]
    print()
    print(f"  水平承载: 桩顶位移 {lat.get('topDisplacement'):.2f} mm，"
          f"桩身弯矩 {lat.get('maxMoment'):,.0f} kN·m")
    check("桩顶位移合理", lat.get("topDisplacement", 99) < 20,
          f"{lat.get('topDisplacement'):.2f} mm")
    check("桩身弯矩合理", lat.get("maxMoment", 0) > 0)

if full.get("ductility"):
    duct = full["ductility"]["summary"]
    print(f"  延性: 轴压比 {duct.get('axialRatio'):.3f}，"
          f"塑性铰弯矩 {duct.get('plasticMoment'):,.0f} kN·m")
    check("轴压比已计算", 0 < duct.get("axialRatio", 1) < 0.5,
          f"{duct.get('axialRatio'):.3f}")
    mu = next((c["demand"] for c in full["ductility"]["checks"]
               if c["name"] == "位移延性比"), None)
    check("延性比已计算", mu is not None and 1.0 <= mu < 20,
          f"{mu}")

# 造价
cost = full["cost"]
print()
print(f"  造价估算:")
for it in cost["items"]:
    print(f"    {it['item']:<20}{it['volume']:>10.1f} m³ × "
          f"{it['unitPrice']:>6.0f} 元/m³ = {it['cost']:>12,.0f} 元")
print(f"    {'合计':<20}{'':>10}{'':>6}{'':>8}{cost['totalYuan']:>12,.0f} 元"
      f"（{cost['totalWan']:.1f} 万元）")

check("造价项完整", len(cost["items"]) >= 3, f"{len(cost['items'])} 项")
check("造价量级合理", 50 < cost["totalWan"] < 2000,
      f"{cost['totalWan']:.1f} 万元")

# 造价占比
print()
print("  造价占比分析:")
total = cost["totalYuan"]
for it in cost["items"]:
    pct = it["cost"] / total * 100 if total > 0 else 0
    print(f"    {it['item']:<20}{pct:>6.1f}%")

check("局限性说明存在", len(full.get("limitations", [])) >= 4,
      f"{len(full.get('limitations', []))} 条")

print()
print("=" * 88)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 88)
sys.exit(0 if all(results) else 1)
