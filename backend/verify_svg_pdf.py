"""
SVG → PDF 转换器验证

⚠ 原实现的严重缺陷
─────────────────
初版只读取 drafting-output/ 里已有的 SVG 文件来测试：

    svgs = sorted(OUT.glob("*.svg"))
    for f in svgs: ...

但**它自己从不生成 SVG**。

后果：
    · 干净环境（CI）里目录为空 → 测试 0 个 → "总体: 0/0 通过"
    · 本地环境有历史遗留文件 → 测试 44 项
    · 两种情况都"通过"，但一个什么都没验证

这是最危险的测试形态：**看起来在跑，实际空转**。

实测 v3.11.0：
    本地 656 项，CI 600 项，差 56 项 —— 全部来自这个脚本。

本实现
──────
自己生成图纸 SVG，再验证转换，不依赖任何外部文件。
"""

import sys
import io
import time
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.drafting.svg_pdf import SvgToPdf

OUT = (Path(__file__).resolve().parent / "drafting-output" / "verify_svg_pdf")
OUT.mkdir(parents=True, exist_ok=True)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def build(bt="SIMPLY_SUPPORTED", L=30.0, g="T_BEAM", h=2.0):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="PDF验证", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=L, spanType="single", bridgeType=[bt],
            girderType=g, deckWidth=12.0, girderHeight=h,
            girderHeightMode="manual", laneCount=2),
        materialParams=MaterialParams(mainGirderConcrete="C50",
                                      usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I"),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


print("=" * 80)
print("SVG → PDF 转换验证")
print("=" * 80)

# ── 生成待转换的图纸（不依赖外部文件）──
from app.services.drafting.elevation import ElevationDrawing
from app.services.drafting.cross_section import CrossSectionDrawing
from app.services.drafting.rebar_drawing import RebarDrawing
from app.services.drafting.details import DetailDrawing

req = build()
req_arch = build("ARCH", 100.0, "BOX_SINGLE", 1.5)

sources = []

for name, obj, method in (
    ("elevation", ElevationDrawing(req), "render"),
    ("cross", CrossSectionDrawing(req), "render"),
    ("rebar", RebarDrawing(req), "render"),
    # DetailDrawing 的方法名是 render_all（三张详图合并成一张）
    ("details", DetailDrawing(req), "render_all"),
):
    try:
        svg = getattr(obj, method)()
        sources.append((name, svg))
    except Exception as e:
        print(f"  生成 {name} 失败: {e}")

# 拱桥图（含曲线，测试 path/polygon 转换）
try:
    from app.api.drawings import _elevation_for
    svg_arch = _elevation_for(req_arch).render()
    sources.append(("arch-elevation", svg_arch))
except Exception as e:
    print(f"  生成拱桥图失败: {e}")

# 刚构桥图（墩梁固结）
try:
    from app.api.drawings import _elevation_for
    req_rf = build("RIGID_FRAME", 120.0, "BOX_SINGLE", 2.5)
    req_rf.basicParams.spanType = "multi"
    req_rf.basicParams.spanCount = 3
    svg_rf = _elevation_for(req_rf).render()
    sources.append(("rigid-elevation", svg_rf))
except Exception as e:
    print(f"  生成刚构图失败: {e}")

print(f"\n生成 {len(sources)} 张图纸待转换")
print()

# ── 逐张转换验证 ──
for name, svg in sources:
    print(f"--- {name} ({len(svg):,} 字符) ---")

    t0 = time.time()
    try:
        conv = SvgToPdf(svg)
        pdf_path = OUT / f"{name}.pdf"
        stats = conv.convert(str(pdf_path))
        dt = time.time() - t0

        size_pdf = pdf_path.stat().st_size

        print(f"  耗时 {dt*1000:.0f} ms")
        print(f"  页面 {conv.width_mm:.0f} x {conv.height_mm:.0f} mm")
        print(f"  图元: line={stats.get('line',0)} rect={stats.get('rect',0)} "
              f"circle={stats.get('circle',0)} poly={stats.get('poly',0)} "
              f"path={stats.get('path',0)} text={stats.get('text',0)} "
              f"跳过={stats.get('skipped',0)}")
        print(f"  PDF: {pdf_path.name} ({size_pdf:,} 字节)")

        check(f"{name} 转换成功", size_pdf > 1000, f"{size_pdf:,} B")
        check(f"{name} 耗时 < 3s", dt < 3.0, f"{dt*1000:.0f} ms")
        check(f"{name} 有文字", stats.get("text", 0) > 0,
              f"{stats.get('text',0)} 个")
        check(f"{name} 有图形",
              (stats.get("line", 0) + stats.get("rect", 0)
               + stats.get("poly", 0) + stats.get("path", 0)) > 0)

        # 页面尺寸合理（A0~A4 范围）
        check(f"{name} 页面尺寸合理",
              200 <= conv.width_mm <= 1200 and 200 <= conv.height_mm <= 1200,
              f"{conv.width_mm:.0f}×{conv.height_mm:.0f}")

    except Exception as e:
        import traceback
        traceback.print_exc()
        check(f"{name} 转换", False, str(e)[:60])

# ── 关键：必须有输入，不能空转 ──
print()
print("=" * 80)
print("空转检测")
print("=" * 80)

check("至少生成 4 张图纸", len(sources) >= 4, f"{len(sources)} 张")
check("至少 20 项检查", len(results) >= 20, f"{len(results)} 项")

print()
print("=" * 80)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 80)
sys.exit(0 if all(results) else 1)
