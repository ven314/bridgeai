"""验证图纸集 PDF 生成。"""
import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.drafting.elevation import ElevationDrawing
from app.services.drafting.cross_section import CrossSectionDrawing
from app.services.drafting.rebar_drawing import RebarDrawing
from app.services.drafting.drawing_set import DrawingSetPdf

OUT = (Path(__file__).resolve().parent / "drafting-output" / "verify_drawing_set")
OUT.mkdir(exist_ok=True)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


req = BridgeDesignRequest(
    projectInfo=ProjectInfo(
        projectName="广州某跨河大桥",
        location="广州市天河区",
        designCompany="某交通规划设计研究院",
    ),
    basicParams=BridgeBasicParams(
        totalLength=30, spanType="single",
        bridgeType=["SIMPLY_SUPPORTED"], girderType="T_BEAM",
        deckWidth=12, laneCount=2, girderHeight=2.0,
        girderHeightMode="manual",
    ),
    materialParams=MaterialParams(mainGirderConcrete="C50", rebarGrade="HRB400"),
    loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I"),
    designRequirements=DesignRequirements(safetyGrade=2, designLife=100),
)

print("=" * 80)
print("图纸集 PDF 生成")
print("=" * 80)

import time
t0 = time.time()

el = ElevationDrawing(req)
cs = CrossSectionDrawing(req)
rb = RebarDrawing(req)

drawings = [
    {"code": "B-01", "name": "桥梁总体布置图", "meta": el.metadata(), "svg": el.render()},
    {"code": "B-02", "name": "桥梁标准横断面图", "meta": cs.metadata(), "svg": cs.render()},
    {"code": "B-03", "name": "主梁配筋图及钢筋表", "meta": rb.metadata(), "svg": rb.render()},
]

t1 = time.time()
print(f"图纸生成: {t1-t0:.2f}s")

set_pdf = DrawingSetPdf(req, drawings)
out_path = OUT / "drawing-set.pdf"
data = set_pdf.build(str(out_path))

t2 = time.time()
print(f"PDF 合成: {t2-t1:.2f}s")
print(f"总耗时: {t2-t0:.2f}s")
print()

size_kb = len(data) / 1024
print(f"PDF 大小: {size_kb:.1f} KB")
print(f"文件: {out_path}")

# 验证页数
from pypdf import PdfReader
reader = PdfReader(io.BytesIO(data))
n_pages = len(reader.pages)
print(f"页数: {n_pages}（封面1 + 目录1 + 图纸{len(drawings)}）")

check("PDF 生成成功", len(data) > 10000, f"{size_kb:.1f} KB")
check("页数正确", n_pages == 2 + len(drawings), f"{n_pages} 页")
check("耗时可接受", (t2 - t0) < 10, f"{t2-t0:.2f}s")

# 检查元数据
meta = reader.metadata
print()
print("元数据:")
for k in ("/Title", "/Author", "/Subject", "/Creator"):
    v = meta.get(k, "—") if meta else "—"
    print(f"  {k}: {v}")

check("含标题元数据", meta is not None and "/Title" in (meta or {}))

# 检查各页尺寸
print()
print("各页尺寸:")
for i, page in enumerate(reader.pages):
    w = float(page.mediabox.width) / 2.8346
    h = float(page.mediabox.height) / 2.8346
    label = "封面" if i == 0 else ("目录" if i == 1 else f"图纸{i-1}")
    print(f"  第 {i+1} 页 ({label}): {w:.0f} x {h:.0f} mm")
    check(f"第{i+1}页尺寸正确", abs(w - 594) < 2 and abs(h - 420) < 2,
          f"{w:.0f}x{h:.0f}")

print()
print("=" * 80)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 80)
sys.exit(0 if all(results) else 1)
