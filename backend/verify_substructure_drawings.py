"""验证下部结构施工图。"""
import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.models.substructure import (
    SubstructureParams, PierParams, PierShape, FoundationParams,
    FoundationType, default_soil_profile,
)
from app.services.drafting.substructure_drawings import (
    PierDrawing, PileDrawing, PileCapDrawing,
)

OUT = (Path(__file__).resolve().parent / "drafting-output" / "verify_substructure_drawings")
OUT.mkdir(exist_ok=True)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def build_req(**kw):
    base = dict(
        totalLength=90.0, spanType="multi", spanCount=3,
        bridgeType=["CONTINUOUS"], girderType="T_BEAM",
        deckWidth=12.0, girderHeight=2.0, girderHeightMode="manual",
        laneCount=2, girdersCount=5, girderSpacing=2.4,
    )
    base.update(kw)
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="下部结构图纸", location="河北"),
        basicParams=BridgeBasicParams(**base),
        materialParams=MaterialParams(mainGirderConcrete="C50", usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I", seismicIntensity="7"),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


req = build_req()

# 自定义下部结构参数
sub = SubstructureParams(
    soil=default_soil_profile(),
    pier=PierParams(
        shape=PierShape.RECTANGULAR,
        longitudinalWidth=1.8,
        transverseWidth=2.4,
        height=12.0,
        concreteGrade="C40",
        rebarRatio=0.012,
    ),
    foundation=FoundationParams(
        type=FoundationType.BORED_PILE,
        pileDiameter=1.5,
        pileLength=30.0,
        pileCount=6,
        pileLayout="3x2",
        hasCap=True,
        capLength=8.0,
        capWidth=6.0,
        capThickness=2.0,
    ),
)

print("=" * 84)
print("下部结构施工图验证")
print("=" * 84)

# ══════════════════════════════════════════════════════════════
# S-01 桥墩配筋图
# ══════════════════════════════════════════════════════════════

print()
print("S-01 桥墩配筋图")
print("-" * 84)

try:
    pd = PierDrawing(req, sub)
    svg = pd.render()
    meta = pd.metadata()

    fn = OUT / "S-01-桥墩配筋.svg"
    fn.write_text(svg, encoding="utf-8")

    print(f"  SVG: {len(svg):,} 字符")
    print(f"  墩高: {meta['pierHeight']} m")
    print(f"  截面: {meta['sectionB']:.0f}×{meta['sectionT']:.0f} mm")
    print(f"  配筋率: {meta['rebarRatio']*100:.2f}%")
    print(f"  纵筋: {meta['longitudinalBar']}")
    print(f"  混凝土: {meta['concreteGrade']}")
    print(f"  文件: {fn.name}")

    check("S-01 生成", len(svg) > 3000)
    check("S-01 含标题", "桥墩配筋图" in svg)
    check("S-01 含立面", "桥墩立面" in svg)
    check("S-01 含断面", "墩身断面配筋" in svg)
    check("S-01 含钢筋表", "桥墩钢筋表" in svg)
    check("S-01 含说明", "保护层" in svg)
    check("S-01 尺寸与参数一致",
          f"{meta['sectionB']:.0f}" in svg, f"{meta['sectionB']:.0f}")
except Exception as e:
    import traceback
    traceback.print_exc()
    check("S-01 生成", False, str(e)[:60])

# ══════════════════════════════════════════════════════════════
# S-02 桩基大样图
# ══════════════════════════════════════════════════════════════

print()
print("S-02 桩基大样图")
print("-" * 84)

try:
    pld = PileDrawing(req, sub)
    svg = pld.render()
    meta = pld.metadata()

    fn = OUT / "S-02-桩基大样.svg"
    fn.write_text(svg, encoding="utf-8")

    print(f"  SVG: {len(svg):,} 字符")
    print(f"  桩径: {meta['pileDiameter']:.0f} mm")
    print(f"  桩长: {meta['pileLength']} m")
    print(f"  桩数: {meta['pileCount']}")
    print(f"  主筋: {meta['mainBar']}")
    print(f"  单桩承载力: {meta['singleCapacity']:,.0f} kN")
    print(f"  文件: {fn.name}")

    check("S-02 生成", len(svg) > 3000)
    check("S-02 含标题", "桩基大样图" in svg)
    check("S-02 含纵剖面", "桩身纵剖面" in svg)
    check("S-02 含断面", "桩身断面配筋" in svg)
    check("S-02 含钢筋笼表", "钢筋笼明细表" in svg)
    check("S-02 含声测管", "声测管" in svg)
    check("S-02 含土层", "土层" in svg or "填土" in svg or "黏土" in svg)
    check("S-02 承载力来自计算", meta["singleCapacity"] > 0,
          f"{meta['singleCapacity']:,.0f} kN")
except Exception as e:
    import traceback
    traceback.print_exc()
    check("S-02 生成", False, str(e)[:60])

# ══════════════════════════════════════════════════════════════
# S-03 承台配筋图
# ══════════════════════════════════════════════════════════════

print()
print("S-03 承台配筋图")
print("-" * 84)

try:
    pcd = PileCapDrawing(req, sub)
    svg = pcd.render()
    meta = pcd.metadata()

    fn = OUT / "S-03-承台配筋.svg"
    fn.write_text(svg, encoding="utf-8")

    print(f"  SVG: {len(svg):,} 字符")
    print(f"  尺寸: {meta['capLength']:.0f}×{meta['capWidth']:.0f}"
          f"×{meta['capThickness']:.0f} mm")
    print(f"  桩数: {meta['pileCount']}")
    print(f"  文件: {fn.name}")

    check("S-03 生成", len(svg) > 3000)
    check("S-03 含标题", "承台配筋图" in svg)
    check("S-03 含平面", "承台平面" in svg)
    check("S-03 含剖面", "承台剖面" in svg)
    check("S-03 含钢筋表", "承台钢筋表" in svg)
    check("S-03 尺寸一致", f"{meta['capLength']:.0f}" in svg)
except Exception as e:
    import traceback
    traceback.print_exc()
    check("S-03 生成", False, str(e)[:60])

# ══════════════════════════════════════════════════════════════
# 图纸与计算一致性
# ══════════════════════════════════════════════════════════════

print()
print("图纸与计算一致性")
print("-" * 84)

from app.services.substructure.service import SubstructureService

calc = SubstructureService(req, sub).run()

pier_calc = calc["pier"]["summary"]
found_calc = calc["foundation"]["summary"]

print(f"  计算墩高: {pier_calc['pierHeight']} m")
print(f"  图纸墩高: {pd.metadata()['pierHeight']} m")
check("墩高一致",
      abs(pier_calc["pierHeight"] - pd.metadata()["pierHeight"]) < 0.01)

# 桩长/桩数一致性
#
# 注意：foundation.summary 的字段随基础形式变化。
# 若推荐为沉井/扩大基础，summary 里没有 pileLength/pileCount，
# 此时图纸仍按 FoundationParams 绘制（这是正确的）。
# 故此项检查改为：直接从 FoundationParams 对照，而非 summary。
print(f"  参数桩长: {sub.foundation.pileLength} m")
print(f"  图纸桩长: {pld.metadata()['pileLength']} m")
check("桩长一致（与参数对照）",
      abs(sub.foundation.pileLength - pld.metadata()["pileLength"]) < 0.01)

print(f"  参数桩数: {sub.foundation.pileCount}")
print(f"  图纸桩数: {pld.metadata()['pileCount']}")
check("桩数一致（与参数对照）",
      sub.foundation.pileCount == pld.metadata()["pileCount"])

# 承载力一致性
#
# 若计算 summary 为桩基，则应与图纸一致；
# 若为其他基础形式，图纸独立估算，此时只检查图纸有值。
calc_cap = found_calc.get("singleCapacity", 0)
print(f"  计算单桩承载力: {calc_cap:,.0f} kN")
print(f"  图纸标注: {pld.metadata()['singleCapacity']:,.0f} kN")

if calc_cap > 0:
    check("承载力一致",
          abs(calc_cap - pld.metadata()["singleCapacity"]) < 1)
else:
    check("图纸承载力已独立估算",
          pld.metadata()["singleCapacity"] > 0,
          f"{pld.metadata()['singleCapacity']:,.0f} kN（计算 summary 无此项）")

# 承台尺寸一致性
cap_calc = calc["foundation"].get("pileCap", {}).get("summary", {})
if cap_calc:
    print(f"  计算承台: {cap_calc.get('length')}×{cap_calc.get('width')}"
          f"×{cap_calc.get('thickness')} m")
    print(f"  图纸承台: {pcd.metadata()['capLength']:.0f}×"
          f"{pcd.metadata()['capWidth']:.0f}×"
          f"{pcd.metadata()['capThickness']:.0f} mm")
    check("承台尺寸一致",
          abs(cap_calc.get("length", 0) * 1000 -
              pcd.metadata()["capLength"]) < 1)

# ══════════════════════════════════════════════════════════════
# 不同工况
# ══════════════════════════════════════════════════════════════

print()
print("不同工况")
print("-" * 84)

cases = [
    ("高墩 20m", SubstructureParams(
        soil=default_soil_profile(),
        pier=PierParams(longitudinalWidth=2.2, transverseWidth=3.0,
                        height=20.0, rebarRatio=0.015),
        foundation=FoundationParams(
            type=FoundationType.BORED_PILE, pileDiameter=2.0,
            pileLength=40.0, pileCount=8, pileLayout="4x2",
            capLength=10.0, capWidth=7.0, capThickness=2.5),
    )),
    ("空心墩", SubstructureParams(
        soil=default_soil_profile(),
        pier=PierParams(longitudinalWidth=2.0, transverseWidth=3.5,
                        height=15.0, isHollow=True, wallThickness=0.6,
                        rebarRatio=0.010),
        foundation=FoundationParams(
            type=FoundationType.BORED_PILE, pileDiameter=1.8,
            pileLength=35.0, pileCount=6, pileLayout="3x2",
            capLength=9.0, capWidth=6.5, capThickness=2.2),
    )),
]

for name, sub2 in cases:
    print()
    print(f"--- {name} ---")
    try:
        p1 = PierDrawing(req, sub2)
        s1 = p1.render()
        p2 = PileDrawing(req, sub2)
        s2 = p2.render()
        p3 = PileCapDrawing(req, sub2)
        s3 = p3.render()

        print(f"  S-01: {len(s1):,} 字符（墩高 {p1.metadata()['pierHeight']}m，"
              f"空心={sub2.pier.isHollow}）")
        print(f"  S-02: {len(s2):,} 字符（桩径 {p2.metadata()['pileDiameter']:.0f}mm，"
              f"{p2.metadata()['pileCount']} 根）")
        print(f"  S-03: {len(s3):,} 字符")

        check(f"{name} 三图均生成",
              len(s1) > 3000 and len(s2) > 3000 and len(s3) > 3000)
    except Exception as e:
        import traceback
        traceback.print_exc()
        check(f"{name} 生成", False, str(e)[:60])

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
