"""验证下部结构新增标签页（水平承载 / 抗震延性）。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '下部结构深验', 'location': '河北'},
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

    idx = next((i for i, t in enumerate(labels) if '下部结构' in t), None)
    check('存在「下部结构」标签', idx is not None)

    if idx is not None:
        tabs.nth(idx).click()
        for _ in range(30):
            page.wait_for_timeout(2000)
            panel = page.locator('[role="tabpanel"]:visible').first
            t = panel.inner_text()
            if '桥墩' in t and ('利用率' in t or '计算失败' in t):
                break

        page.wait_for_timeout(2000)
        panel = page.locator('[role="tabpanel"]:visible').first
        text = panel.inner_text()

        # 新增标签页
        for kw in ['水平承载', '抗震延性']:
            check(f'含标签「{kw}」', kw in text)

        page.screenshot(path=str(OUT / 'substructure-v2.png'), full_page=True)

        # 水平承载
        try:
            page.get_by_text('水平承载', exact=True).first.click()
            page.wait_for_timeout(2500)
            t2 = page.locator('[role="tabpanel"]:visible').first.inner_text()
            for kw in ['桩顶水平位移', '桩身最大弯矩', '特征长度']:
                check(f'水平承载含「{kw}」', kw in t2)
            check('含 m 法说明', 'm 法' in t2 or 'Winkler' in t2)
            page.screenshot(path=str(OUT / 'substructure-lateral.png'), full_page=True)
        except Exception as e:
            check('切换水平承载', False, str(e)[:60])

        # 抗震延性
        try:
            page.get_by_text('抗震延性', exact=True).first.click()
            page.wait_for_timeout(2500)
            t3 = page.locator('[role="tabpanel"]:visible').first.inner_text()
            for kw in ['设防烈度', '轴压比', '塑性铰弯矩']:
                check(f'延性含「{kw}」', kw in t3)
            check('含位移延性比', '位移延性比' in t3)
            page.screenshot(path=str(OUT / 'substructure-ductility.png'), full_page=True)
        except Exception as e:
            check('切换抗震延性', False, str(e)[:60])

    print(f"\n控制台错误: {len(errors)}")
    for e in errors[:5]:
        print(f"  {e[:130]}")

    browser.close()

ok = sum(1 for c in checks if c)
print(f"\n检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
