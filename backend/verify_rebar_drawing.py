"""验证配筋图与钢筋表。"""
import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.drafting.rebar_drawing import RebarDrawing

OUT = (Path(__file__).resolve().parent / "drafting-output" / "verify_rebar_drawing")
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
        projectInfo=ProjectInfo(projectName="配筋验收", location="广州市"),
        basicParams=BridgeBasicParams(**base),
        materialParams=MaterialParams(mainGirderConcrete="C50", rebarGrade="HRB400"),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I"),
        designRequirements=DesignRequirements(safetyGrade=2, designLife=100),
    )


print("=" * 88)
print("配筋图与钢筋表")
print("=" * 88)

cases = [
    ("30m-T梁", build()),
    ("40m-箱梁", build(totalLength=40, girderType="BOX_SINGLE", girderHeight=2.2)),
]

for name, req in cases:
    print()
    print(f"--- {name} ---")
    try:
        rd = RebarDrawing(req)
        svg = rd.render(sheet="A2")
        meta = rd.metadata()

        fn = OUT / f"rebar-{name}.svg"
        fn.write_text(svg, encoding="utf-8")

        print(f"  SVG: {len(svg):,} 字符")
        print(f"  配筋面积: {meta['totalRebarArea']:.0f} mm²")
        # rebarRatio 已是百分数形式（0.352 表示 0.352%）
        print(f"  配筋率: {meta['rebarRatio']:.3f}%")
        print()
        print(f"  {'编号':<6}{'规格':<16}{'形状':<22}{'根数':<8}{'单长':<8}{'总重kg'}")
        print("  " + "-" * 72)
        for it in meta["items"]:
            print(f"  {it['mark']:<6}{it['spec']:<16}{it['shape']:<22}"
                  f"{it['count']:<8}{it['singleLength']:<8.2f}{it['weight']:.0f}")
        print()
        print(f"  钢筋总重: {meta['totalWeight']:.0f} kg（{meta['totalWeightTon']:.2f} t）")

        check(f"{name} 生成", len(svg) > 2000)
        check(f"{name} 含标题", "钢筋表" in svg)
        check(f"{name} 有钢筋项", len(meta["items"]) >= 4)
        check(f"{name} 钢筋总重合理",
              0 < meta["totalWeightTon"] < 500,
              f"{meta['totalWeightTon']:.2f} t")
        # 配筋率应在工程合理区间（0.2~3%），超出说明单位或口径错误
        check(f"{name} 配筋率在合理区间(0.2~3%)",
              0.2 <= meta["rebarRatio"] <= 3.0,
              f"{meta['rebarRatio']:.3f}%")

        # 校验钢筋重量计算
        for it in meta["items"]:
            expect = it["totalLength"] * 0.00617 * (int(it["spec"].split("Φ")[1]) ** 2)
            actual = it["weight"]
            # 单位重表与实际公式有微小差异，允许 10%
            if expect > 0:
                err = abs(actual - expect) / expect * 100
                if err > 10:
                    print(f"    ⚠ {it['mark']} 重量偏差 {err:.1f}%: "
                          f"表值 {actual:.0f} vs 公式 {expect:.0f}")

    except Exception as e:
        import traceback
        traceback.print_exc()
        check(f"{name} 生成", False, str(e)[:60])

print()
print("=" * 88)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 88)
sys.exit(0 if all(results) else 1)
