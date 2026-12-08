"""核实腹板宽度与抗剪承载力的合理性"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.analysis.capacity_check import CapacityCheckService


def make(span, gtype, width=12, height=None):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=span, spanType="single", bridgeType=["SIMPLY_SUPPORTED"],
            girderType=gtype, deckWidth=width, laneCount=2, girderHeight=height,
        ),
        materialParams=MaterialParams(),
        loadParams=LoadParams(),
        designRequirements=DesignRequirements(),
    )


print("腹板宽度与抗剪承载力（30m 跨径，桥宽 12m）")
print("=" * 88)
print(f"{'梁型':<16}{'梁高(m)':<10}{'腹板总宽(m)':<14}{'设计剪力kN':<14}{'抗剪能力kN':<14}{'比值':<8}{'判定'}")
print("-" * 88)

for gtype in ("BOX_SINGLE", "T_BEAM", "I_BEAM", "STEEL_TRUSS"):
    for h in (2.0, 2.5, 3.0):
        req = make(30, gtype, height=h)
        c = CapacityCheckService(req)
        r = c._check_shear()[0]
        mark = "OK" if r["passed"] else "FAIL"
        print(
            f"{gtype:<16}{h:<10.1f}{r['webWidth']/1000:<14.2f}"
            f"{r['demand']:<14.0f}{r['capacity']:<14.0f}{r['ratio']:<8.2f}{mark}"
        )

print()
print("工程校核参考：")
print("  T梁桥 30m 跨径，通常设置 5 根 T 梁，腹板总宽约 5×0.30 = 1.5m")
print("  箱梁桥 12m 宽，单箱双室，3 道腹板 × 0.4m ≈ 1.2m")
print("  抗剪承载力 Vcs = 0.45e-3 × Σbw(mm) × h0(mm) × √fck")
print("  例如 bw=1200mm, h0=2400mm, fck=32.4: Vcs ≈ 0.45e-3×1200×2400×5.69 ≈ 7375 kN")
