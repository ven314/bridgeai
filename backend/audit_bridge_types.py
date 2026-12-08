"""检查各桥型的静力分析结果，看拱桥上部结构是否缺失。"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.static_analysis import StaticAnalysisService


def build(bt, L, g, h, w=12.0, sc=None):
    bp = dict(
        totalLength=L, spanType="multi" if sc else "single",
        bridgeType=[bt], girderType=g, deckWidth=w,
        girderHeight=h, girderHeightMode="manual", laneCount=2,
    )
    if sc:
        bp["spanCount"] = sc
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="x", location="x"),
        basicParams=BridgeBasicParams(**bp),
        materialParams=MaterialParams(mainGirderConcrete="C50",
                                      usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I"),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


CASES = [
    ("简支梁桥", "SIMPLY_SUPPORTED", 30, "T_BEAM", 2.0, 12.0, None),
    ("连续梁桥", "CONTINUOUS", 90, "T_BEAM", 2.0, 12.0, 3),
    ("刚构桥", "RIGID_FRAME", 120, "BOX_SINGLE", 2.5, 12.0, 3),
    ("拱桥", "ARCH", 100, "BOX_SINGLE", 1.5, 12.0, None),
    ("斜拉桥", "CABLE_STAYED", 400, "BOX_SINGLE", 3.0, 24.0, None),
    ("悬索桥", "SUSPENSION", 800, "BOX_SINGLE", 3.0, 24.0, None),
]

print("=" * 92)
print("各桥型静力分析结果")
print("=" * 92)
print()
print(f"{'桥型':<12}{'跨径':<8}{'恒载kN/m':<12}{'设计弯矩kN·m':<16}{'设计剪力kN':<14}{'方法'}")
print("-" * 92)

for name, bt, L, g, h, w, sc in CASES:
    try:
        r = StaticAnalysisService(build(bt, L, g, h, w, sc)).run()
        s = r.get("summary", {})
        print(f"{name:<12}{L:<8}{s.get('deadLoadIntensity', 0):<12.1f}"
              f"{s.get('designMoment', 0):<16,.0f}"
              f"{s.get('designShear', 0):<14,.0f}"
              f"{r.get('method', '—')}")
    except Exception as e:
        print(f"{name:<12}ERROR: {type(e).__name__}: {e}")

print()
print("=" * 92)
print("问题诊断")
print("=" * 92)
print("""
如果拱桥/斜拉桥的弯矩值与简支梁相近，说明：
    静力分析对所有桥型都套用「简支梁/连续梁」模型，
    没有考虑拱桥的拱肋受力、斜拉桥的索力分担。

这意味着：
    · 拱桥的拱圈弯矩、轴力完全没算
    · 斜拉桥的主梁弯矩被严重高估（实际由索承担大部分）
    · 后续的承载力验算、配筋、可靠度全部基于错误内力

这是比「下部结构水平力低估」更根本的问题。
""")
