"""验证下部结构面板。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '下部结构验收', 'location': '河北'},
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
    page.wait_for_timeout(25000)

    tabs = page.locator('.ant-tabs-tab')
    labels = [tabs.nth(i).inner_text().strip() for i in range(tabs.count())]
    print(f"标签数: {len(labels)}")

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

        for kw in ['桥墩数', '下部结构造价', '最大利用率', '基础形式',
                   '验算结论', '桥墩验算', '基础验算', '地质剖面',
                   '荷载来源', '造价构成', '适用范围说明']:
            check(f'含「{kw}」', kw in text)

        # 推荐基础
        for kw in ['推荐基础形式', '持力层']:
            check(f'含「{kw}」', kw in text[:3000])

        page.screenshot(path=str(OUT / 'substructure-panel.png'), full_page=True)

        # 切到基础验算
        try:
            page.get_by_text('基础验算').first.click()
            page.wait_for_timeout(2000)
            t2 = page.locator('[role="tabpanel"]:visible').first.inner_text()
            for kw in ['桩', '承载力', '沉降']:
                check(f'基础页含「{kw}」', kw in t2)
            page.screenshot(path=str(OUT / 'substructure-foundation.png'), full_page=True)
        except Exception as e:
            check('切换基础验算', False, str(e)[:50])

        # 切到造价
        try:
            page.get_by_text('造价构成').first.click()
            page.wait_for_timeout(2000)
            t3 = page.locator('[role="tabpanel"]:visible').first.inner_text()
            for kw in ['工程量', '单价', '金额', '合计']:
                check(f'造价页含「{kw}」', kw in t3)
            page.screenshot(path=str(OUT / 'substructure-cost.png'), full_page=True)
        except Exception as e:
            check('切换造价', False, str(e)[:50])

    print(f"\n控制台错误: {len(errors)}")
    for e in errors[:5]:
        print(f"  {e[:130]}")

    browser.close()

ok = sum(1 for c in checks if c)
print(f"\n检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
