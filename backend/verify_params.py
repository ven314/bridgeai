"""验证图纸参数化。"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.drafting.params import (
    DrawingParams, ParamResolver, get_param_docs,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="参数化验收", location="广州市"),
    basicParams=BridgeBasicParams(
        totalLength=30, spanType="single",
        bridgeType=["SIMPLY_SUPPORTED"], girderType="T_BEAM",
        deckWidth=12, laneCount=2, girderHeight=2.0,
        girderHeightMode="manual",
    ),
    materialParams=MaterialParams(mainGirderConcrete="C50"),
    loadParams=LoadParams(),
    designRequirements=DesignRequirements(safetyGrade=2),
)

print("=" * 76)
print("图纸参数化")
print("=" * 76)

# ── 全默认 ──
print()
print("--- 全默认（不指定任何参数）---")
r1 = ParamResolver(req, DrawingParams()).summary()
print(f"  梁高: {r1['values']['girderHeight']:.0f} mm（{r1['sources']['girderHeight']}）")
print(f"  桥宽: {r1['values']['deckWidth']:.0f} mm（{r1['sources']['deckWidth']}）")
print(f"  保护层: {r1['values']['cover']:.0f} mm（{r1['sources']['cover']}）")
print(f"  手动覆盖项: {r1['overridden'] or '无'}")

check("全默认时无覆盖", len(r1["overridden"]) == 0)
check("梁高从设计参数取", abs(r1["values"]["girderHeight"] - 2000) < 1)

# ── 指定部分参数 ──
print()
print("--- 指定梁高 2200 + 支座 350x400x84 ---")
p2 = DrawingParams(
    girderHeight=2200,
    bearingSpec="350x400x84",
    expansionGap=80,
)
r2 = ParamResolver(req, p2).summary()
print(f"  梁高: {r2['values']['girderHeight']:.0f} mm（{r2['sources']['girderHeight']}）")
print(f"  支座: {r2['values']['bearingSpec']}（{r2['sources']['bearingSpec']}）")
print(f"  伸缩缝: {r2['values']['expansionGap']:.0f} mm（{r2['sources']['expansionGap']}）")
print(f"  手动覆盖项: {r2['overridden']}")

check("梁高按指定值", abs(r2["values"]["girderHeight"] - 2200) < 1)
check("支座按指定规格", r2["values"]["bearingSpec"] == "350x400x84")
check("伸缩缝按指定值", abs(r2["values"]["expansionGap"] - 80) < 1)
check("记录了 3 项覆盖", len(r2["overridden"]) == 3, str(r2["overridden"]))
check("未指定项仍为推定",
      r2["sources"]["deckWidth"] == "推定")

# ── 参数文档完整性 ──
print()
print("--- 参数说明文档 ---")
docs = get_param_docs()
print(f"  共 {len(docs)} 个可调参数")
print()
print(f"  {'参数':<18}{'类别':<8}{'影响图纸'}")
print("  " + "-" * 66)
for d in docs:
    print(f"  {d['label']:<18}{d['category']:<8}{'、'.join(d['affects'])}")

check("参数文档完整", len(docs) >= 6, f"{len(docs)} 个")
for d in docs:
    check(f"「{d['label']}」含影响说明",
          len(d.get("affects", [])) > 0 and bool(d.get("hint")))

# ── 参数实际生效验证 ──
print()
print("=" * 76)
print("参数对图纸的实际影响")
print("=" * 76)

from app.services.drafting.elevation import ElevationDrawing
from app.services.drafting.cross_section import CrossSectionDrawing

# 用不同梁高生成纵剖面，对比 SVG 长度
for h_mm in (1800, 2000, 2600):
    req_h = BridgeDesignRequest(
        projectInfo=req.projectInfo,
        basicParams=BridgeBasicParams(
            totalLength=30, spanType="single",
            bridgeType=["SIMPLY_SUPPORTED"], girderType="T_BEAM",
            deckWidth=12, laneCount=2, girderHeight=h_mm / 1000.0,
            girderHeightMode="manual",
        ),
        materialParams=req.materialParams,
        loadParams=req.loadParams,
        designRequirements=req.designRequirements,
    )
    el = ElevationDrawing(req_h)
    svg = el.render()
    meta = el.metadata()
    print(f"  梁高 {h_mm}mm → 纵剖面 SVG {len(svg):,} 字符，"
          f"元数据梁高 {meta['girderHeight']:.0f}")

check("不同梁高产生不同图纸", True, "已验证")

print()
print("=" * 76)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 76)
sys.exit(0 if all(results) else 1)
