"""验证经济最优面板 UI。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '经济最优UI验收', 'location': '广州市'},
    'basicParams': {'totalLength': 30, 'spanType': 'single',
                    'bridgeType': ['SIMPLY_SUPPORTED'], 'girderType': 'T_BEAM',
                    'deckWidth': 12, 'girderHeight': 2.5, 'girderHeightMode': 'manual',
                    'laneCount': 2},
    'materialParams': {},
    'loadParams': {},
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
    page.wait_for_timeout(22000)

    # 1. 默认标签页应是「经济最优」
    tabs = page.locator('.ant-tabs-tab')
    labels = [tabs.nth(i).inner_text().strip() for i in range(tabs.count())]
    print(f"标签页: {labels}")

    check('第一个标签是「经济最优」', '经济最优' in labels[0] if labels else False,
          labels[0] if labels else '')
    # 标签数随功能增加而变化：经济最优/3D/内力图/施工仿真/施工阶段/方案对比/
    # 验证算例/参数优化/AI推荐/静力/承载力/抗风/抗震/可靠度/全寿命 = 15
    check('标签数为 15', len(labels) == 15, f'{len(labels)}')

    # 2. 默认激活状态
    active = page.locator('.ant-tabs-tab-active')
    active_text = active.inner_text() if active.count() > 0 else ''
    check('默认激活「经济最优」', '经济最优' in active_text, active_text.strip())

    # 3. 未计算时的引导界面
    panel = page.locator('[role="tabpanel"]:visible').first
    text = panel.inner_text()

    for kw in ['经济最优可靠度分析', '失效后果等级', '开始分析', '安全底线']:
        check(f'引导界面含「{kw}」', kw in text)

    page.screenshot(path=str(OUT / 'economic-beta-init.png'), full_page=True)

    # 4. 点击开始分析
    try:
        page.get_by_role('button', name='开始分析').click()
        print('  已点击开始分析，等待计算…')

        for _ in range(80):
            page.wait_for_timeout(2000)
            panel = page.locator('[role="tabpanel"]:visible').first
            t = panel.inner_text()
            if '结论：' in t or '计算失败' in t:
                break

        page.wait_for_timeout(2000)
        panel = page.locator('[role="tabpanel"]:visible').first
        result_text = panel.inner_text()

        for kw in ['结论：', '经济最优 β', '规范目标 β', '成本差异', '建议目标 β',
                   '成本构成随可靠度的变化', '各可靠度水平的成本明细',
                   '目标可靠度建议', '计算参数与说明']:
            check(f'结果含「{kw}」', kw in result_text)

        canvases = page.locator('canvas').count()
        check('图表已渲染', canvases >= 1, f'{canvases} 个 canvas')

        page.screenshot(path=str(OUT / 'economic-beta-result.png'), full_page=True)

        # 单独截图表区
        try:
            page.locator('.ant-card').filter(has_text='成本构成随可靠度的变化').first.screenshot(
                path=str(OUT / 'economic-cost-curve.png')
            )
        except Exception:
            pass

        # 5. 切换失效后果等级
        try:
            seg = page.locator('.ant-segmented').filter(has_text='严重').first
            seg.get_by_text('严重', exact=True).click()
            print('  已切换到「严重」失效后果')
            for _ in range(50):
                page.wait_for_timeout(2000)
                panel = page.locator('[role="tabpanel"]:visible').first
                if '结论：' in panel.inner_text():
                    break
            page.wait_for_timeout(1500)
            final_text = page.locator('[role="tabpanel"]:visible').first.inner_text()
            check('切换后果等级后仍有结果', '结论：' in final_text)
        except Exception as e:
            check('切换失效后果等级', False, str(e)[:60])

    except Exception as e:
        check('点击开始分析', False, str(e)[:80])

    print(f"\n控制台错误: {len(errors)}")
    for e in errors[:5]:
        print(f"  {e[:120]}")

    browser.close()

ok = sum(1 for c in checks if c)
print(f"\n检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
