"""测量单次分析的耗时，决定可靠度分析的架构（直接调用 vs 代理模型）。"""
import sys
import io
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.capacity_check import CapacityCheckService
from app.services.analysis.wind_analysis import WindAnalysisService
from app.services.analysis.seismic_analysis import SeismicAnalysisService


def build(**kw):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="perf", location="x"),
        basicParams=BridgeBasicParams(**kw),
        materialParams=MaterialParams(),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(),
    )


req = build(totalLength=60, spanType="single", bridgeType=["CONTINUOUS"],
            girderType="BOX_DOUBLE", deckWidth=16, laneCount=4, girderHeight=3.0)

print("单次分析耗时")
print("-" * 50)
for name, svc in [
    ("静力", StaticAnalysisService),
    ("承载力", CapacityCheckService),
    ("抗风", WindAnalysisService),
    ("抗震", SeismicAnalysisService),
]:
    t0 = time.perf_counter()
    n = 5
    for _ in range(n):
        svc(req).run()
    dt = (time.perf_counter() - t0) / n
    print(f"  {name:<8} {dt*1000:7.1f} ms")

# 全链路
t0 = time.perf_counter()
StaticAnalysisService(req).run()
CapacityCheckService(req).run()
dt = (time.perf_counter() - t0) / 1
print(f"  {'静力+承载力':<8} {dt*1000:7.1f} ms  ← 可靠度分析主要依赖这两项")

print()
print("可靠度分析计算量估算")
print("-" * 50)
t0 = time.perf_counter()
for _ in range(5):
    s = StaticAnalysisService(req).run()
    c = CapacityCheckService(req).run()
one = (time.perf_counter() - t0) / 5

print(f"  单次（静力+承载力）: {one*1000:.1f} ms")
print()
for n_call in (20, 50, 100, 200):
    print(f"  直接调用 {n_call:>3} 次: {one*n_call:6.2f} s")
print()
print("结论：FORM 迭代通常需要 20~40 次分析，6 个极限状态")
print("      → 直接调用 120~240 次 ≈ 5~12 s，交互体验不可接受")
print("      → 需要响应面代理模型（采样 40~60 次后，迭代在毫秒级完成）")
