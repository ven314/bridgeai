"""把 PDF 渲染成 PNG 验证内容是否正确。"""
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "backend" / "drafting-output"
pdfs = sorted(OUT.glob("*.pdf"))

print(f"找到 {len(pdfs)} 个 PDF")

try:
    import pypdfium2 as pdfium
    print("使用 pypdfium2 渲染")
except ImportError:
    print("pypdfium2 不可用")
    sys.exit(1)

for pdf_file in pdfs:
    try:
        pdf = pdfium.PdfDocument(str(pdf_file))
        page = pdf[0]
        # 渲染为 2 倍分辨率
        bitmap = page.render(scale=2.5)
        pil = bitmap.to_pil()
        png = pdf_file.with_suffix('.pdf.png')
        pil.save(str(png))
        print(f"  {pdf_file.name} → {png.name} ({pil.width}x{pil.height})")
        pdf.close()
    except Exception as e:
        print(f"  {pdf_file.name} 失败: {e}")

print("完成")
