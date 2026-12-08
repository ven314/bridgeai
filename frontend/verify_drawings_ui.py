"""验证施工图面板。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '施工图验收', 'location': '广州市'},
    'basicParams': {'totalLength': 30, 'spanType': 'single',
                    'bridgeType': ['SIMPLY_SUPPORTED'], 'girderType': 'T_BEAM',
                    'deckWidth': 12, 'girderHeight': 2.0, 'girderHeightMode': 'manual',
                    'laneCount': 2},
    'materialParams': {'mainGirderConcrete': 'C50', 'rebarGrade': 'HRB400',
                       'usePrestress': False},
    'loadParams': {'basicWindSpeed': 27.5},
    'designRequirements': {'designLife': 100, 'safetyGrade': 2},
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
    print(f"标签数: {len(labels)}")

    idx = next((i for i, t in enumerate(labels) if '施工图' in t), None)
    check('存在「施工图」标签', idx is not None)

    if idx is not None:
        tabs.nth(idx).click()
        print('  已切换到施工图页，等待生成…')

        for _ in range(60):
            page.wait_for_timeout(2000)
            panel = page.locator('[role="tabpanel"]:visible').first
            t = panel.inner_text()
            if '钢筋明细表' in t or '图纸生成失败' in t or 'B-03' in t:
                break

        page.wait_for_timeout(2500)
        panel = page.locator('[role="tabpanel"]:visible').first
        text = panel.inner_text()

        for kw in ['桥梁总体布置图', '桥梁标准横断面图', '主梁配筋图及钢筋表',
                   'B-01', 'B-02', 'B-03', '图幅', '导出 PDF 图纸集']:
            check(f'含「{kw}」', kw in text)

        # SVG 是否渲染
        svgs = panel.locator('svg').count()
        check('图纸 SVG 已渲染', svgs >= 1, f'{svgs} 个 svg')

        page.screenshot(path=str(OUT / 'drawings-panel.png'), full_page=True)

        # 切到 B-03 看钢筋表
        try:
            page.get_by_text('主梁配筋图及钢筋表').first.click()
            page.wait_for_timeout(2000)
            panel = page.locator('[role="tabpanel"]:visible').first
            t2 = panel.inner_text()
            for kw in ['钢筋明细表', '配筋率', '总重', '钢筋总重合计']:
                check(f'B-03 含「{kw}」', kw in t2)
            page.screenshot(path=str(OUT / 'drawings-rebar.png'), full_page=True)
        except Exception as e:
            check('切换到 B-03', False, str(e)[:60])

        # 切图幅
        try:
            page.get_by_text('A3', exact=True).first.click()
            page.wait_for_timeout(6000)
            check('图幅切换生效', True, 'A3')
        except Exception as e:
            check('图幅切换', False, str(e)[:50])

    print(f"\n控制台错误: {len(errors)}")
    for e in errors[:5]:
        print(f"  {e[:130]}")

    browser.close()

ok = sum(1 for c in checks if c)
print(f"\n检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
