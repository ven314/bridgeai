"""验证新增的可靠度与全寿命成本面板在真实界面中的渲染。"""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8118').rstrip('/')
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '新功能验收', 'location': '广州市'},
    'basicParams': {'totalLength': 30, 'spanType': 'single',
                    'bridgeType': ['SIMPLY_SUPPORTED'], 'girderType': 'T_BEAM',
                    'deckWidth': 12, 'girderHeight': 2.5, 'girderHeightMode': 'manual',
                    'laneCount': 2},
    'materialParams': {},
    'loadParams': {'basicWindSpeed': 27.5},
    'designRequirements': {'designLife': 100, 'safetyGrade': 1},
}

report = {'tabs': [], 'errors': [], 'checks': []}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1600, 'height': 1000})
    page.on('console', lambda m: report['errors'].append(m.text) if m.type == 'error' else None)

    page.goto(BASE + '/design')
    page.wait_for_timeout(1500)
    page.evaluate("params => history.replaceState({usr: {params}, key: 'audit'}, '', '/result')", PARAMS)
    page.reload()
    # 完整分析包含可靠度，需等待更久
    page.wait_for_timeout(22000)

    tabs = page.locator('.ant-tabs-tab')
    n = tabs.count()
    report['tabs'] = [tabs.nth(i).inner_text().strip() for i in range(n)]
    print(f"标签页数量: {n}")
    print(f"标签: {report['tabs']}")

    # 逐个截图
    for i in range(n):
        label = tabs.nth(i).inner_text().strip()
        tabs.nth(i).click()
        page.wait_for_timeout(2500)
        safe = ''.join(c if c.isalnum() else '-' for c in label)[:16]
        page.screenshot(path=str(OUT / f'new-{i:02d}-{safe}.png'), full_page=True)

    # 检查可靠度页内容
    rel_idx = next((i for i, t in enumerate(report['tabs']) if '可靠度' in t), None)
    if rel_idx is not None:
        tabs.nth(rel_idx).click()
        page.wait_for_timeout(2000)
        text = page.locator('.ant-tabs-tabpane-active').inner_text()
        for kw in ['可靠指标', '失效概率', '灵敏度', '随机变量', '抗弯']:
            hit = kw in text
            report['checks'].append({'kw': kw, 'page': 'reliability', 'found': hit})
            print(f"  [{'OK' if hit else 'MISS'}] 可靠度页含「{kw}」")
        page.screenshot(path=str(OUT / 'reliability-panel.png'), full_page=True)

    # 检查全寿命成本页
    lc_idx = next((i for i, t in enumerate(report['tabs']) if '全寿命' in t), None)
    if lc_idx is not None:
        tabs.nth(lc_idx).click()
        page.wait_for_timeout(2000)
        text = page.locator('.ant-tabs-tabpane-active').inner_text()
        for kw in ['全生命周期', '总现值', '初期建设费', '大修费', '失效损失', '折现率']:
            hit = kw in text
            report['checks'].append({'kw': kw, 'page': 'lifecycle', 'found': hit})
            print(f"  [{'OK' if hit else 'MISS'}] 全寿命页含「{kw}」")
        page.screenshot(path=str(OUT / 'lifecycle-panel.png'), full_page=True)

    browser.close()

(OUT / 'new-features.json').write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

print()
print(f"控制台错误: {len(report['errors'])}")
for e in report['errors'][:5]:
    print(f"  {e[:120]}")

missed = [c for c in report['checks'] if not c['found']]
print()
print(f"关键字命中: {len(report['checks']) - len(missed)}/{len(report['checks'])}")
sys.exit(0 if not report['errors'] and not missed else 1)
