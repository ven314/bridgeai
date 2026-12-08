"""验证施工工期估算"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.construction import estimate_schedule


def make(span, n=1, methods=None):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=span, spanType="single" if n == 1 else "multi",
            spanCount=None if n == 1 else n,
            bridgeType=["SIMPLY_SUPPORTED"] if n == 1 else ["CONTINUOUS"],
            girderType="BOX_SINGLE", deckWidth=12, laneCount=2,
        ),
        materialParams=MaterialParams(),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(constructionMethods=methods),
    )


print("施工工期估算")
print("=" * 86)
print(f"{'跨径布置':<16}{'方法':<12}{'总工期':<10}{'节段数':<10}{'单节段(天)':<12}")
print("-" * 86)
cases = [
    ("30m 单跨", make(30)),
    ("60m 单跨", make(60)),
    ("120m 单跨", make(120)),
    ("3×30m 连续", make(90, n=3)),
    ("悬臂-120m", make(120, methods=["CANTILEVER"])),
    ("顶推-90m", make(90, methods=["INCREMENTAL_LAUNCHING"])),
    ("预制-90m", make(90, methods=["PRECAST"])),
    ("现浇-90m", make(90, methods=["CAST_IN_SITU"])),
]
for label, req in cases:
    s = estimate_schedule(req)
    print(f"{label:<16}{s.method_name:<12}{s.total_days:>4} 天    {s.segment_count:<10}{s.segment_days:<12}")

print()
print("阶段分解（120m 悬臂浇筑）")
print("-" * 86)
s = estimate_schedule(make(120, methods=["CANTILEVER"]))
for p in s.phases:
    print(f"  {p.name:<10} 第 {p.start_day:>3}~{p.end_day:>3} 天 ({p.duration:>3}天)  "
          f"进度 {p.progress_start:>5.1f}%~{p.progress_end:>5.1f}%  {p.description}")

print()
print("施工提示")
print("-" * 86)
for n in s.notes:
    print(f"  - {n}")
