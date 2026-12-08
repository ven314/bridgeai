"""渲染图纸集 PDF 各页为 PNG。"""
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "backend" / "drafting-output"
pdf_path = OUT / "drawing-set.pdf"

import pypdfium2 as pdfium

pdf = pdfium.PdfDocument(str(pdf_path))
print(f"页数: {len(pdf)}")

labels = ["cover", "toc", "B-01", "B-02", "B-03"]

for i in range(len(pdf)):
    page = pdf[i]
    bmp = page.render(scale=2)
    pil = bmp.to_pil()
    label = labels[i] if i < len(labels) else f"page{i}"
    png = OUT / f"set-{i}-{label}.png"
    pil.save(str(png))
    print(f"  第{i+1}页 → {png.name} ({pil.width}x{pil.height})")

pdf.close()
print("完成")
