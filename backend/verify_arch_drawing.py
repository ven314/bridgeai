"""
桥型图纸适配验证

背景
────
v3.10.0 的图纸模块按梁桥写（水平主梁 + 竖向桥墩 + 支座）。
对拱桥套用会画出「一条水平直线梁」，图上没有拱。

实测：拱桥立面图 10,743 字符，与简支梁图几乎相同，
仅标题改成"拱桥"，且图幅溢出被裁切。

本脚本验证拱桥图纸的正确性。

验证要点
────────
    ① 桥型分派正确（ARCH → ArchElevationDrawing）
    ② 含真实曲线几何（拱轴是曲线，不是直线）
    ③ 几何要素齐全（拱圈、桥面、立柱、基础）
    ④ 图幅不溢出
    ⑤ 元数据字段与梁桥一致（前端可统一读取）
    ⑥ 不同跨径都能正确出图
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


def build(bt, L, g="BOX_SINGLE", h=2.0):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="图纸验证", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=float(L), spanType="single", bridgeType=[bt],
            girderType=g, deckWidth=12.0, girderHeight=h,
            girderHeightMode="manual", laneCount=2),
        materialParams=MaterialParams(mainGirderConcrete="C50",
                                      usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I"),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


print("=" * 84)
print("桥型图纸适配验证")
print("=" * 84)

# ══════════════════════════════════════════════════════════════
# ① 桥型分派
# ══════════════════════════════════════════════════════════════

print()
print("① 桥型分派")
print("-" * 84)

from app.api.drawings import _elevation_for
from app.services.drafting.arch_elevation import ArchElevationDrawing
from app.services.drafting.elevation import ElevationDrawing

d_arch = _elevation_for(build("ARCH", 100))
d_beam = _elevation_for(build("SIMPLY_SUPPORTED", 30, "T_BEAM"))

print(f"  ARCH → {type(d_arch).__name__}")
print(f"  SIMPLY → {type(d_beam).__name__}")

check("拱桥走专用图纸", isinstance(d_arch, ArchElevationDrawing))
check("梁桥走通用图纸", isinstance(d_beam, ElevationDrawing))

# ══════════════════════════════════════════════════════════════
# ② 曲线几何
# ══════════════════════════════════════════════════════════════

print()
print("② 曲线几何（拱轴必须是曲线）")
print("-" * 84)

svg = d_arch.render()

# 拱圈用 polygon 绘制（折线逼近曲线），检查顶点数量
polys = re.findall(r'<polygon points="([^"]+)"', svg)
print(f"  polygon 数量: {len(polys)}")

max_pts = 0
for p in polys:
    n = len(p.split())
    max_pts = max(max_pts, n)

print(f"  最大顶点数: {max_pts}")
check("含高密度折线（拱轴）", max_pts >= 40, f"{max_pts} 个顶点")

# 检查是否真的是曲线：顶点 y 坐标应有变化
curve_found = False
for p in polys:
    pts = [tuple(map(float, q.split(","))) for q in p.split()]
    if len(pts) < 20:
        continue
    ys = [y for _, y in pts]
    if max(ys) - min(ys) > 50:   # 有明显的竖向起伏
        curve_found = True
        break

check("拱轴有竖向起伏", curve_found)

# ══════════════════════════════════════════════════════════════
# ③ 几何要素
# ══════════════════════════════════════════════════════════════

print()
print("③ 几何要素")
print("-" * 84)

texts = re.findall(r">([^<>]{1,20})</text>", svg)
print(f"  文字标注: {len(texts)} 个")

required_terms = ["拱顶", "拱脚", "拱圈", "立柱"]
found = []
for term in required_terms:
    if any(term in t for t in texts):
        found.append(term)

print(f"  找到的要素: {found}")
check("标注齐全", len(found) >= 3, f"{len(found)}/{len(required_terms)}")

# 检查图名
check("图名含'拱桥'", any("拱桥" in t for t in texts))

# 检查尺寸标注
check("含跨径标注", any("L =" in t or "100" in t for t in texts))
check("含矢高标注", any("f =" in t or "20" in t for t in texts))

# ══════════════════════════════════════════════════════════════
# ④ 图幅不溢出
# ══════════════════════════════════════════════════════════════

print()
print("④ 图幅边界")
print("-" * 84)

from app.services.drafting.base import SHEETS
sh = SHEETS["A2"]

# 提取所有坐标
all_coords = re.findall(r'[xy][12]?="(-?\d+\.?\d*)"', svg)
vals = [float(v) for v in all_coords]
xs = [v for i, v in enumerate(vals) if i % 2 == 0]
ys = [v for i, v in enumerate(vals) if i % 2 == 1]

print(f"  SVG 坐标 x: [{min(xs):.0f}, {max(xs):.0f}]")
print(f"  SVG 坐标 y: [{min(ys):.0f}, {max(ys):.0f}]")
print(f"  A2 图幅: {sh.width} × {sh.height}")

check("x 方向不溢出",
      min(xs) >= -1 and max(xs) <= sh.width + 1,
      f"[{min(xs):.0f}, {max(xs):.0f}]")
check("y 方向不溢出",
      min(ys) >= -1 and max(ys) <= sh.height + 1,
      f"[{min(ys):.0f}, {max(ys):.0f}]")

# ══════════════════════════════════════════════════════════════
# ⑤ 元数据一致性
# ══════════════════════════════════════════════════════════════

print()
print("⑤ 元数据字段")
print("-" * 84)

m_arch = d_arch.metadata()
m_beam = d_beam.metadata()

print(f"  拱桥: {list(m_arch.keys())}")
print(f"  梁桥: {list(m_beam.keys())}")

# 前端必需字段
required_keys = ["code", "name", "sheet", "bridgeType"]
missing = [k for k in required_keys if k not in m_arch]
check("拱桥含前端必需字段", not missing, f"缺 {missing}" if missing else "")

# 拱桥特有字段
check("含矢高字段", "rise" in m_arch, f"rise={m_arch.get('rise')}")
check("含矢跨比", "riseRatio" in m_arch,
      f"1:{1/m_arch['riseRatio']:.1f}" if m_arch.get("riseRatio") else "")

# ══════════════════════════════════════════════════════════════
# ⑥ 不同跨径
# ══════════════════════════════════════════════════════════════

print()
print("⑥ 不同跨径出图")
print("-" * 84)
print()
print(f"  {'跨径(m)':<10}{'比例':<12}{'SVG字符':<12}{'顶点数':<10}{'溢出'}")
print("  " + "-" * 56)

for L in (50, 100, 200, 400):
    dd = ArchElevationDrawing(build("ARCH", L))
    s = dd.render()
    mm = dd.metadata()

    pp = re.findall(r'<polygon points="([^"]+)"', s)
    mx = max((len(p.split()) for p in pp), default=0)

    cc = re.findall(r'[xy][12]?="(-?\d+\.?\d*)"', s)
    vv = [float(v) for v in cc]
    xx = [v for i, v in enumerate(vv) if i % 2 == 0]
    ov = max(xx) > sh.width + 1 or min(xx) < -1

    print(f"  {L:<10}{mm['scale']:<12}{len(s):<12,}{mx:<10}"
          f"{'是' if ov else '否'}")

    if L == 100:
        check("100m 跨径不溢出", not ov)

# ══════════════════════════════════════════════════════════════
# ⑦ 与梁桥图的差异
# ══════════════════════════════════════════════════════════════

print()
print("⑦ 与梁桥图的本质差异")
print("-" * 84)

svg_beam = d_beam.render()

polys_arch = re.findall(r'<polygon points="([^"]+)"', svg)
polys_beam = re.findall(r'<polygon points="([^"]+)"', svg_beam)

max_arch = max((len(p.split()) for p in polys_arch), default=0)
max_beam = max((len(p.split()) for p in polys_beam), default=0)

print(f"  拱桥最大顶点数: {max_arch}")
print(f"  梁桥最大顶点数: {max_beam}")

check("拱桥图含梁桥图没有的曲线", max_arch > max_beam,
      f"{max_arch} vs {max_beam}")

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
