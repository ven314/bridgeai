"""
非梁桥下部结构行为审计

背景
────
现有 SubstructureService 的荷载提取只考虑：
    · 竖向：恒载 + 活载
    · 水平：制动力 + 风 + 地震
    · 弯矩：水平力 × 墩高

这对梁桥是正确的，但对以下桥型会**严重低估水平力**：
    · 拱桥：拱脚水平推力可达竖向反力的 0.5~2 倍
    · 斜拉桥：索塔承受索力的水平分量
    · 悬索桥：主缆在塔顶产生巨大水平分力
    · 刚构桥：墩梁固结，温度与收缩产生水平力

本脚本验证：现有模块对这些桥型会算出什么，是否安全。
"""

import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.substructure.service import SubstructureService


def build(**kw):
    base = dict(
        totalLength=90.0, spanType="single",
        bridgeType=["SIMPLY_SUPPORTED"], girderType="T_BEAM",
        deckWidth=12.0, girderHeight=2.0, girderHeightMode="manual",
        laneCount=2, girdersCount=5, girderSpacing=2.4,
    )
    base.update(kw)
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="桥型审计", location="×"),
        basicParams=BridgeBasicParams(**base),
        materialParams=MaterialParams(mainGirderConcrete="C50",
                                      usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I",
                              seismicIntensity="7"),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


print("=" * 88)
print("非梁桥下部结构行为审计")
print("=" * 88)

CASES = [
    ("简支梁桥 30m", build(totalLength=30)),
    ("连续梁桥 3×30m", build(totalLength=90, spanType="multi", spanCount=3,
                          bridgeType=["CONTINUOUS"])),
    ("刚构桥 3×40m", build(totalLength=120, spanType="multi", spanCount=3,
                        bridgeType=["RIGID_FRAME"], girderType="BOX_SINGLE",
                        girderHeight=2.5)),
    ("拱桥 100m", build(totalLength=100, bridgeType=["ARCH"],
                     girderType="BOX_SINGLE", girderHeight=1.5)),
    ("斜拉桥 400m", build(totalLength=400, bridgeType=["CABLE_STAYED"],
                       girderType="BOX_SINGLE", girderHeight=3.0, deckWidth=24)),
    ("悬索桥 800m", build(totalLength=800, bridgeType=["SUSPENSION"],
                       girderType="BOX_SINGLE", girderHeight=3.0, deckWidth=24)),
]

print()
print(f"{'桥型':<18}{'竖向N(kN)':<14}{'水平H(kN)':<14}{'H/N':<10}{'基础形式'}")
print("-" * 88)

rows = []
for label, req in CASES:
    try:
        r = SubstructureService(req).run()
        loads = r["loads"]
        N = loads["deadReaction"] + loads["liveReaction"]
        H = (loads["longitudinalForce"] + loads["seismicLongitudinal"])
        ratio = H / N if N else 0
        rec = r["summary"]["recommendedFoundation"]["typeName"]
        rows.append((label, N, H, ratio, rec))
        print(f"{label:<18}{N:<14,.0f}{H:<14,.0f}{ratio:<10.3f}{rec}")
    except Exception as e:
        print(f"{label:<18}ERROR: {type(e).__name__}: {e}")

print()
print("=" * 88)
print("工程实际对照")
print("=" * 88)
print("""
各桥型的水平力与竖向力之比（H/N）经验值：

    简支梁桥：  0.02 ~ 0.08   （仅制动力 + 地震）
    连续梁桥：  0.03 ~ 0.10
    刚构桥：    0.05 ~ 0.15   （温度、收缩产生附加水平力）
    拱桥：      0.50 ~ 2.00   （拱脚水平推力，可能超过竖向反力）
    斜拉桥：    ——             （索塔承受不平衡索力）
    悬索桥：    ——             （主缆水平分力）

关键结论
────────
拱桥的水平推力由**拱的几何**决定：
    H = qL² / (8f)
    其中 f 为矢高，L 为跨径，q 为竖向荷载集度

100m 拱桥，矢跨比 1/5（f=20m），q≈250 kN/m：
    H = 250 × 100² / (8 × 20) = 15,625 kN

而现有模块只按制动力算，量级完全不对。
""")
