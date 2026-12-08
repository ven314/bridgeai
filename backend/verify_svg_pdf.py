"""测试自研 SVG→PDF 转换器。"""
import sys
import io
import time
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.drafting.svg_pdf import SvgToPdf

OUT = Path(__file__).resolve().parent / "drafting-output"
svgs = sorted(OUT.glob("*.svg"))

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


print(f"测试 {len(svgs)} 个 SVG")
print("=" * 80)

for f in svgs:
    size_kb = f.stat().st_size / 1024
    print(f"\n--- {f.name} ({size_kb:.1f} KB) ---")

    t0 = time.time()
    try:
        svg = f.read_text(encoding="utf-8")
        conv = SvgToPdf(svg)
        pdf_path = f.with_suffix(".pdf")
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

        check(f"{f.stem} 转换成功", size_pdf > 1000)
        check(f"{f.stem} 耗时 < 2s", dt < 2.0, f"{dt*1000:.0f} ms")
        check(f"{f.stem} 有文字", stats.get("text", 0) > 0, f"{stats.get('text',0)} 个")
        check(f"{f.stem} 有图形", (stats.get("line",0) + stats.get("rect",0) +
                                   stats.get("poly",0)) > 0)

    except Exception as e:
        import traceback
        traceback.print_exc()
        check(f"{f.stem} 转换", False, str(e)[:60])

print()
print("=" * 80)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 80)
sys.exit(0 if all(results) else 1)
