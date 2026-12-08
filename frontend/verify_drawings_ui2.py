"""验证图纸面板新增下部结构图。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '六图验收', 'location': '河北'},
    'basicParams': {'totalLength': 90, 'spanType': 'multi', 'spanCount': 3,
                    'bridgeType': ['CONTINUOUS'], 'girderType': 'T_BEAM',
                    'deckWidth': 12, 'girderHeight': 2.0, 'girderHeightMode': 'manual',
                    'laneCount': 2, 'girdersCount': 5, 'girderSpacing': 2.4},
    'materialParams': {'mainGirderConcrete': 'C50', 'usePrestress': True},
    'loadParams': {'vehicleLoadGrade': 'HIGHWAY_I', 'seismicIntensity': '7'},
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
    page.wait_for_timeout(26000)

    tabs = page.locator('.ant-tabs-tab')
    labels = [tabs.nth(i).inner_text().strip() for i in range(tabs.count())]

    idx = next((i for i, t in enumerate(labels) if '施工图' in t), None)
    check('存在「施工图」标签', idx is not None)

    if idx is not None:
        tabs.nth(idx).click()
        for _ in range(40):
            page.wait_for_timeout(2000)
            panel = page.locator('[role="tabpanel"]:visible').first
            t = panel.inner_text()
            if 'S-03' in t or '图纸生成失败' in t:
                break

        page.wait_for_timeout(2000)
        panel = page.locator('[role="tabpanel"]:visible').first
        text = panel.inner_text()

        # 分组
        for kw in ['上部结构', '下部结构']:
            check(f'含分组「{kw}」', kw in text)

        # 六张图
        for code, name in [
            ('B-01', '桥梁总体布置图'), ('B-02', '桥梁标准横断面图'),
            ('B-03', '主梁配筋图及钢筋表'), ('S-01', '桥墩配筋图'),
            ('S-02', '桩基大样图'), ('S-03', '承台配筋图'),
        ]:
            check(f'含 {code} {name}', code in text and name in text)

        page.screenshot(path=str(OUT / 'drawings-six.png'), full_page=True)

        # 切到 S-01
        try:
            page.get_by_text('桥墩配筋图').first.click()
            page.wait_for_timeout(2500)
            panel = page.locator('[role="tabpanel"]:visible').first
            t2 = panel.inner_text()
            check('S-01 预览标题', '桥墩配筋图' in t2)
            svgs = panel.locator('svg').count()
            check('S-01 SVG 已渲染', svgs >= 1, f'{svgs} 个')
            page.screenshot(path=str(OUT / 'drawings-s01.png'), full_page=True)
        except Exception as e:
            check('切换 S-01', False, str(e)[:50])

        # 切到 S-02
        try:
            page.get_by_text('桩基大样图').first.click()
            page.wait_for_timeout(2500)
            check('S-02 可切换', True)
        except Exception as e:
            check('切换 S-02', False, str(e)[:50])

    print(f"\n控制台错误: {len(errors)}")
    for e in errors[:5]:
        print(f"  {e[:130]}")

    browser.close()

ok = sum(1 for c in checks if c)
print(f"\n检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
