"""验证纵剖面图生成。"""
import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.drafting.elevation import ElevationDrawing

OUT = (Path(__file__).resolve().parent / "drafting-output" / "verify_drafting")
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
        projectInfo=ProjectInfo(projectName="图纸验收", location="广州市"),
        basicParams=BridgeBasicParams(**base),
        materialParams=MaterialParams(mainGirderConcrete="C50"),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I"),
        designRequirements=DesignRequirements(safetyGrade=2, designLife=100),
    )


print("=" * 88)
print("纵剖面图生成")
print("=" * 88)

cases = [
    ("30m 简支 T 梁", build()),
    ("3×20m 连续梁", build(
        totalLength=60, spanType="multi", spanCount=3,
        bridgeType=["CONTINUOUS"], girderType="BOX_SINGLE", girderHeight=1.8)),
    ("40m 简支箱梁", build(
        totalLength=40, girderType="BOX_SINGLE", girderHeight=2.2)),
]

for name, req in cases:
    print()
    print(f"--- {name} ---")
    try:
        ed = ElevationDrawing(req)
        svg = ed.render(sheet="A2")
        meta = ed.metadata()

        fn = OUT / f"elevation-{name.replace(' ', '-').replace('×', 'x')}.svg"
        fn.write_text(svg, encoding="utf-8")

        print(f"  SVG 长度: {len(svg):,} 字符")
        print(f"  跨径: {meta['spans']}")
        print(f"  总长: {meta['totalLength']} m")
        print(f"  文件: {fn.name}")

        check(f"{name} 生成成功", len(svg) > 2000)
        check(f"{name} 含 svg 标签", "<svg" in svg and "</svg>" in svg)
        check(f"{name} 含跨径标注", any(f"{s:.0f}" in svg for s in meta['spans']))
        check(f"{name} 含标题栏", "桥梁总体布置图" in svg)

    except Exception as e:
        import traceback
        traceback.print_exc()
        check(f"{name} 生成", False, str(e)[:60])

print()
print("=" * 88)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 88)
sys.exit(0 if all(results) else 1)
