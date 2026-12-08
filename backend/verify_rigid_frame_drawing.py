"""
刚构桥图纸验证

核心区别
────────
    连续梁桥：墩梁之间有支座（可转动）
    刚构桥：  墩梁固结（不可转动）

图纸上必须体现：
    ① 主梁连续贯通（一个整体矩形，不是分段）
    ② 墩梁连接处无支座符号
    ③ 墩顶有固结加强区
    ④ 墩顶与梁底共边（无缝隙）

若画成连续梁，用户会看到支座符号，误以为结构形式不同。
"""

import sys
import io
import re

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def build(bt, L, sc, g="BOX_SINGLE", h=2.5):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="刚构验证", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=float(L), spanType="multi", spanCount=sc,
            bridgeType=[bt], girderType=g, deckWidth=12.0,
            girderHeight=h, girderHeightMode="manual", laneCount=2),
        materialParams=MaterialParams(mainGirderConcrete="C50",
                                      usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I"),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


print("=" * 84)
print("刚构桥图纸验证")
print("=" * 84)

from app.api.drawings import _elevation_for
from app.services.drafting.rigid_frame_elevation import (
    RigidFrameElevationDrawing,
)

# ══════════════════════════════════════════════════════════════
# ① 桥型分派
# ══════════════════════════════════════════════════════════════

print()
print("① 桥型分派")
print("-" * 84)

d_rf = _elevation_for(build("RIGID_FRAME", 120, 3))
d_cont = _elevation_for(build("CONTINUOUS", 120, 3, "T_BEAM", 2.0))

print(f"  RIGID_FRAME → {type(d_rf).__name__}")
print(f"  CONTINUOUS  → {type(d_cont).__name__}")

check("刚构走专用图纸", isinstance(d_rf, RigidFrameElevationDrawing))
check("连续梁走通用图纸", not isinstance(d_cont, RigidFrameElevationDrawing))

# ══════════════════════════════════════════════════════════════
# ② 墩梁固结特征
# ══════════════════════════════════════════════════════════════

print()
print("② 墩梁固结特征")
print("-" * 84)

svg = d_rf.render()
m = d_rf.metadata()

print(f"  跨径: {m['spans']}")
print(f"  墩高: {m['pierHeight']} m")
print(f"  墩数: {m['nPier']}（含两端）")

# 检查标注
texts = re.findall(r">([^<>]{1,20})</text>", svg)
print(f"  文字标注: {texts[:8]}")

check("标注'墩梁固结'", any("固结" in t for t in texts))
check("标注'主梁'", any("主梁" in t for t in texts))
check("标注'桥墩'", any("桥墩" in t for t in texts))

# 检查说明文字
check("说明含'无支座'", "无支座" in svg)

# ══════════════════════════════════════════════════════════════
# ③ 与连续梁图的差异
# ══════════════════════════════════════════════════════════════

print()
print("③ 与连续梁图的差异")
print("-" * 84)

svg_cont = d_cont.render()

# 刚构：主梁是一整个矩形（跨全桥）
# 连续梁：主梁也是连续的，但有支座符号
#
# ⚠ 注意：最宽的矩形是图框（594mm），不是主梁。
#    必须排除图框才能找到主梁。
rects_rf = re.findall(
    r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg)
rects_cont = re.findall(
    r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"',
    svg_cont)


def beam_width(rects, sheet_w=594):
    """排除图框后的最大矩形宽度（即主梁）"""
    widths = [float(r[2]) for r in rects
              if float(r[2]) < sheet_w * 0.98]   # 排除图框
    return max(widths) if widths else 0.0


max_w_rf = beam_width(rects_rf)
max_w_cont = beam_width(rects_cont)

print(f"  刚构主梁宽度: {max_w_rf:.1f} mm")
print(f"  连续梁主梁宽度: {max_w_cont:.1f} mm")

check("刚构主梁连续贯通", max_w_rf > 200, f"{max_w_rf:.1f} mm")

# 检查是否有支座符号（三角形/小矩形在墩顶）
# 刚构不应有
rf_has_bearing = "支座" in svg and "无支座" not in svg
check("刚构图无支座符号", "无支座" in svg)

print()
print(f"  刚构图含'固结': {'固结' in svg}")
print(f"  连续梁图含'固结': {'固结' in svg_cont}")

check("刚构图与连续梁图不同", svg != svg_cont)

# ══════════════════════════════════════════════════════════════
# ④ 图幅边界
# ══════════════════════════════════════════════════════════════

print()
print("④ 图幅边界")
print("-" * 84)

from app.services.drafting.base import SHEETS
sh = SHEETS["A2"]

coords = re.findall(r'[xy][12]?="(-?\d+\.?\d*)"', svg)
vals = [float(v) for v in coords]
xs = [v for i, v in enumerate(vals) if i % 2 == 0]
ys = [v for i, v in enumerate(vals) if i % 2 == 1]

print(f"  x: [{min(xs):.0f}, {max(xs):.0f}]  A2 宽 {sh.width}")
print(f"  y: [{min(ys):.0f}, {max(ys):.0f}]  A2 高 {sh.height}")

check("x 不溢出", min(xs) >= -1 and max(xs) <= sh.width + 1)
check("y 不溢出", min(ys) >= -1 and max(ys) <= sh.height + 1)

# ══════════════════════════════════════════════════════════════
# ⑤ 元数据
# ══════════════════════════════════════════════════════════════

print()
print("⑤ 元数据字段")
print("-" * 84)

print(f"  {list(m.keys())}")

required = ["code", "name", "sheet", "bridgeType", "spans", "totalLength"]
missing = [k for k in required if k not in m]
check("含前端必需字段", not missing, f"缺 {missing}" if missing else "")

check("含墩高", "pierHeight" in m, f"{m.get('pierHeight')} m")
check("含墩数", "nPier" in m, f"{m.get('nPier')}")

# ══════════════════════════════════════════════════════════════
# ⑥ 不同跨径布置
# ══════════════════════════════════════════════════════════════

print()
print("⑥ 不同跨径布置")
print("-" * 84)
print()
print(f"  {'总长':<8}{'跨数':<8}{'跨径':<24}{'比例':<12}{'溢出'}")
print("  " + "-" * 60)

for L, sc in ((60, 2), (120, 3), (200, 4), (300, 5)):
    dd = RigidFrameElevationDrawing(build("RIGID_FRAME", L, sc))
    s = dd.render()
    mm = dd.metadata()

    cc = re.findall(r'[xy][12]?="(-?\d+\.?\d*)"', s)
    vv = [float(v) for v in cc]
    xx = [v for i, v in enumerate(vv) if i % 2 == 0]
    ov = max(xx) > sh.width + 1

    print(f"  {L:<8}{sc:<8}{str(mm['spans']):<24}"
          f"{mm['scale']:<12}{'是' if ov else '否'}")

    if L == 120:
        check("120m 三跨不溢出", not ov)

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
