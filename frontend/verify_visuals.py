"""验证新增的可视化图表。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '可视化验收', 'location': '广州市'},
    'basicParams': {'totalLength': 30, 'spanType': 'single',
                    'bridgeType': ['SIMPLY_SUPPORTED'], 'girderType': 'T_BEAM',
                    'deckWidth': 12, 'girderHeight': 2.5, 'girderHeightMode': 'manual',
                    'laneCount': 2},
    'materialParams': {'mainGirderConcrete': 'C50', 'usePrestress': False},
    'loadParams': {'basicWindSpeed': 27.5, 'enableDynamicWind': True},
    'designRequirements': {'designLife': 100, 'safetyGrade': 1},
}

checks = []


def check(label, cond, detail=''):
    checks.append(bool(cond))
    print(f"  [{'OK' if cond else 'MISS'}] {label}  {detail}")


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1600, 'height': 1000})
    errors = []
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)

    page.goto(BASE + '/design')
    page.wait_for_timeout(1500)
    page.evaluate(
        "params => history.replaceState({usr: {params}, key: 'a'}, '', '/result')",
        PARAMS,
    )
    page.reload()
    page.wait_for_timeout(24000)

    tabs = page.locator('.ant-tabs-tab')
    labels = [tabs.nth(i).inner_text().strip() for i in range(tabs.count())]

    def goto_tab(keyword):
        idx = next((i for i, t in enumerate(labels) if keyword in t), None)
        if idx is None:
            return None
        tabs.nth(idx).click()
        page.wait_for_timeout(3000)
        return page.locator('[role="tabpanel"]:visible').first

    # ── 静力分析 ──
    print("\n=== 静力分析 ===")
    panel = goto_tab('静力分析')
    if panel:
        text = panel.inner_text()
        check('含「荷载效应构成」', '荷载效应构成' in text)
        check('含「荷载横向分布系数」', '荷载横向分布系数' in text)
        n = panel.locator('canvas').count()
        check('图表已渲染', n >= 2, f'{n} 个 canvas')
        page.screenshot(path=str(OUT / 'vis-static.png'), full_page=True)
        try:
            panel.locator('.ant-card').filter(has_text='荷载效应构成').first.screenshot(
                path=str(OUT / 'chart-load-effect.png'))
            panel.locator('.ant-card').filter(has_text='荷载横向分布系数').first.screenshot(
                path=str(OUT / 'chart-transverse.png'))
        except Exception:
            pass

    # ── 承载力验算 ──
    print("\n=== 承载力验算 ===")
    panel = goto_tab('承载力')
    if panel:
        text = panel.inner_text()
        check('含「截面配筋示意」', '截面配筋示意' in text)
        check('含「四项验算利用率」', '四项验算利用率' in text)
        check('含「需求 vs 抗力」', '需求 vs 抗力' in text)
        n = panel.locator('canvas').count()
        svg = panel.locator('svg').count()
        check('图表与SVG已渲染', n >= 2 and svg >= 1, f'{n} canvas, {svg} svg')
        page.screenshot(path=str(OUT / 'vis-capacity.png'), full_page=True)

    # ── 可靠度 ──
    print("\n=== 可靠度分析 ===")
    panel = goto_tab('可靠度')
    if panel:
        text = panel.inner_text()
        check('含「可靠指标分布」', '可靠指标分布' in text)
        check('含「参数灵敏度」', '参数灵敏度' in text)
        n = panel.locator('canvas').count()
        check('图表已渲染', n >= 2, f'{n} 个 canvas')
        page.screenshot(path=str(OUT / 'vis-reliability.png'), full_page=True)
        try:
            panel.locator('.ant-card').filter(has_text='可靠指标分布').first.screenshot(
                path=str(OUT / 'chart-beta-gauge.png'))
            panel.locator('.ant-card').filter(has_text='参数灵敏度').first.screenshot(
                path=str(OUT / 'chart-sensitivity.png'))
        except Exception:
            pass

    # ── 全寿命成本 ──
    print("\n=== 全寿命成本 ===")
    panel = goto_tab('全寿命成本')
    if panel:
        text = panel.inner_text()
        check('含「各项费用现值」', '各项费用现值' in text or '对数刻度' in text)
        check('含「费用构成占比」', '费用构成占比' in text)
        n = panel.locator('canvas').count()
        check('图表已渲染', n >= 2, f'{n} 个 canvas')
        page.screenshot(path=str(OUT / 'vis-lifecycle.png'), full_page=True)
        try:
            panel.locator('.ant-card').filter(has_text='各项费用现值').first.screenshot(
                path=str(OUT / 'chart-waterfall.png'))
            panel.locator('.ant-card').filter(has_text='费用构成占比').first.screenshot(
                path=str(OUT / 'chart-pie.png'))
        except Exception:
            pass

    print(f"\n控制台错误: {len(errors)}")
    for e in errors[:6]:
        print(f"  {e[:130]}")

    browser.close()

ok = sum(1 for c in checks if c)
print(f"\n检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
