"""验证导出计算书按钮与计算书内容。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '广州某跨河大桥', 'location': '广州市天河区',
                    'designCompany': '某交通规划设计研究院'},
    'basicParams': {'totalLength': 30, 'spanType': 'single',
                    'bridgeType': ['SIMPLY_SUPPORTED'], 'girderType': 'T_BEAM',
                    'deckWidth': 12, 'girderHeight': 2.5, 'girderHeightMode': 'manual',
                    'laneCount': 2},
    'materialParams': {},
    'loadParams': {'basicWindSpeed': 27.5, 'enableDynamicWind': True},
    'designRequirements': {'designLife': 100, 'safetyGrade': 1},
}

checks = []


def check(label, cond, detail=''):
    checks.append(cond)
    print(f"  [{'OK' if cond else 'MISS'}] {label}  {detail}")


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    ctx = browser.new_context(viewport={'width': 1600, 'height': 1000})
    page = ctx.new_page()
    errors = []
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)

    page.goto(BASE + '/design')
    page.wait_for_timeout(1500)
    page.evaluate(
        "params => history.replaceState({usr: {params}, key: 'a'}, '', '/result')",
        PARAMS,
    )
    page.reload()
    page.wait_for_timeout(22000)

    # 检查按钮存在
    btn = page.get_by_role('button', name='导出计算书')
    check('工具栏有「导出计算书」按钮', btn.count() > 0)
    page.screenshot(path=str(OUT / 'toolbar-book-btn.png'))

    # 点击并等待新窗口
    try:
        with ctx.expect_page(timeout=180000) as new_page_info:
            btn.click()
        new_page = new_page_info.value
        new_page.wait_for_load_state('load', timeout=60000)
        new_page.wait_for_timeout(1500)

        content = new_page.content()
        check('新窗口打开成功', len(content) > 5000, f'{len(content):,} 字符')
        for kw in ['桥梁设计计算书', '一、设计依据', '九、结构可靠度分析',
                   '十、全寿命周期成本分析', '十一、计算结论与校核清单']:
            check(f'含「{kw}」', kw in content)

        new_page.screenshot(path=str(OUT / 'book-window.png'), full_page=False)
        new_page.set_viewport_size({'width': 1000, 'height': 1400})
        new_page.wait_for_timeout(500)
        new_page.screenshot(path=str(OUT / 'book-window-full.png'), full_page=True)
        new_page.close()
    except Exception as e:
        check('点击导出计算书', False, str(e)[:80])

    print(f"\n控制台错误: {len(errors)}")
    browser.close()

ok = sum(1 for c in checks if c)
print(f"检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
