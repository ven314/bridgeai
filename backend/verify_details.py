"""验证构造详图。"""
import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.drafting.details import DetailDrawing

OUT = (Path(__file__).resolve().parent / "drafting-output" / "verify_details")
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
        projectInfo=ProjectInfo(projectName="详图验收", location="广州市"),
        basicParams=BridgeBasicParams(**base),
        materialParams=MaterialParams(mainGirderConcrete="C50"),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(safetyGrade=2),
    )


print("=" * 80)
print("构造详图生成")
print("=" * 80)

cases = [
    ("30m-简支T梁", build()),
    ("3x20m-连续箱梁", build(
        totalLength=60, spanType="multi", spanCount=3,
        bridgeType=["CONTINUOUS"], girderType="BOX_SINGLE", girderHeight=1.8)),
    ("100m-大跨", build(totalLength=100, girderType="BOX_SINGLE", girderHeight=5.0)),
]

for name, req in cases:
    print()
    print(f"--- {name} ---")
    try:
        dd = DetailDrawing(req)
        svg = dd.render_all(sheet="A2")
        meta = dd.metadata()

        fn = OUT / f"details-{name}.svg"
        fn.write_text(svg, encoding="utf-8")

        print(f"  SVG: {len(svg):,} 字符")
        print(f"  支座: {meta['bearingSize']}")
        print(f"  伸缩缝: {meta['expansionGap']:.0f} mm")
        print(f"  含 {len(meta['details'])} 张详图")

        check(f"{name} 生成", len(svg) > 3000)
        check(f"{name} 含 D-01", "D-01" in svg)
        check(f"{name} 含 D-02", "D-02" in svg)
        check(f"{name} 含 D-03", "D-03" in svg)
        check(f"{name} 含支座说明", "板式橡胶支座" in svg)
        check(f"{name} 含伸缩缝说明", "伸缩缝" in svg)

        # 伸缩缝宽度合理性：跨径越大缝越宽
        gap = meta["expansionGap"]
        check(f"{name} 伸缩缝宽度合理", 40 <= gap <= 200, f"{gap:.0f} mm")

    except Exception as e:
        import traceback
        traceback.print_exc()
        check(f"{name} 生成", False, str(e)[:60])

# 跨径与伸缩量的关系验证
print()
print("=" * 80)
print("伸缩量随跨径变化（应单调递增）")
print("=" * 80)
print(f"  {'跨径(m)':<10}{'伸缩缝(mm)'}")
print("  " + "-" * 24)
gaps = []
for L in (20, 30, 50, 80, 120, 200):
    req = build(totalLength=L)
    dd = DetailDrawing(req)
    gap = dd.expansion_gap if hasattr(dd, 'expansion_gap') else dd.expansion_gap
    gaps.append(gap)
    print(f"  {L:<10}{gap:<10.0f}")

check("伸缩量随跨径单调不减",
      all(gaps[i + 1] >= gaps[i] for i in range(len(gaps) - 1)),
      f"{gaps[0]:.0f} → {gaps[-1]:.0f}")

print()
print("=" * 80)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 80)
sys.exit(0 if all(results) else 1)
