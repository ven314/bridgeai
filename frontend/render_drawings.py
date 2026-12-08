"""把 SVG 图纸渲染成 PNG 便于检查。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "backend" / "drafting-output"
OUT.mkdir(exist_ok=True)

svgs = sorted(OUT.glob("*.svg"))
print(f"找到 {len(svgs)} 个 SVG")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1600, 'height': 1200})

    for svg_file in svgs:
        html = svg_file.read_text(encoding="utf-8")
        page.set_content(
            f'<html><body style="margin:0;background:#fff">{html}</body></html>',
            wait_until='load',
        )
        page.wait_for_timeout(400)
        png = svg_file.with_suffix('.png')
        page.screenshot(path=str(png), full_page=True)
        print(f"  {svg_file.name} → {png.name}")

    browser.close()
print("完成")
