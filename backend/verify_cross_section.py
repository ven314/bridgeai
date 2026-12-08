"""验证横剖面图。"""
import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.drafting.cross_section import CrossSectionDrawing

OUT = (Path(__file__).resolve().parent / "drafting-output" / "verify_cross_section")
OUT.mkdir(exist_ok=True)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def build(**kw):
    base = dict(
        totalLength=30, spanType="single",
        bridgeType=["SIMPLY_SUPPORTED"], girderType="T_BEAM",
        deckWidth=12, laneCount=2, girderHeight=2.0,
        girderHeightMode="manual",
    )
    base.update(kw)
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="横断面验收", location="广州市"),
        basicParams=BridgeBasicParams(**base),
        materialParams=MaterialParams(mainGirderConcrete="C50", pavementThickness=10),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I"),
        designRequirements=DesignRequirements(safetyGrade=2, designLife=100),
    )


print("=" * 88)
print("横剖面图生成")
print("=" * 88)

cases = [
    ("T梁-12m宽", build()),
    ("箱梁-12m宽", build(girderType="BOX_SINGLE", girderHeight=2.4)),
    ("T梁-宽桥16m", build(deckWidth=16, laneCount=4, girderHeight=2.2)),
]

for name, req in cases:
    print()
    print(f"--- {name} ---")
    try:
        cs = CrossSectionDrawing(req)
        svg = cs.render(sheet="A2")
        meta = cs.metadata()

        fn = OUT / f"cross-{name}.svg"
        fn.write_text(svg, encoding="utf-8")

        print(f"  SVG: {len(svg):,} 字符")
        print(f"  桥面宽: {meta['deckWidth']} mm")
        print(f"  梁高: {meta['girderHeight']} mm")
        print(f"  梁片数: {meta['girderCount']}")
        print(f"  文件: {fn.name}")

        check(f"{name} 生成", len(svg) > 2000)
        check(f"{name} 含标题", "标准横断面" in svg)
        check(f"{name} 含尺寸标注", f"{meta['deckWidth']:.0f}" in svg)

    except Exception as e:
        import traceback
        traceback.print_exc()
        check(f"{name} 生成", False, str(e)[:60])

print()
print("=" * 88)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 88)
sys.exit(0 if all(results) else 1)
