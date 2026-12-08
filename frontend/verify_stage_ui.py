"""验证施工阶段受力面板。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '施工阶段UI验收', 'location': '广州市'},
    'basicParams': {'totalLength': 40, 'spanType': 'single',
                    'bridgeType': ['CONTINUOUS'], 'girderType': 'BOX_SINGLE',
                    'deckWidth': 12, 'girderHeight': 2.4, 'girderHeightMode': 'manual',
                    'laneCount': 2},
    'materialParams': {},
    'loadParams': {'basicWindSpeed': 27.5},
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
    print(f"标签页: {labels}")

    idx = next((i for i, t in enumerate(labels) if '施工阶段' in t), None)
    check('存在「施工阶段受力」标签', idx is not None)

    if idx is not None:
        tabs.nth(idx).click()
        # 等待分析完成
        for _ in range(40):
            page.wait_for_timeout(1500)
            panel = page.locator('[role="tabpanel"]:visible').first
            txt = panel.inner_text()
            if '控制阶段' in txt or '失败' in txt:
                break

        page.wait_for_timeout(1500)
        panel = page.locator('[role="tabpanel"]:visible').first
        text = panel.inner_text()

        for kw in ['施工方法', '悬臂浇筑', '施工阶段最大弯矩', '控制阶段',
                   '施工阶段内力与变形演化', '各施工阶段明细',
                   '成桥状态弯矩分布', '计算参数', '分析说明', '本分析的限定']:
            check(f'含「{kw}」', kw in text)

        for kw in ['墩顶弯矩', '挠度', '体系转换']:
            check(f'表格含「{kw}」', kw in text)

        canvases = page.locator('canvas').count()
        check('图表已渲染', canvases >= 2, f'{canvases} 个 canvas')

        page.screenshot(path=str(OUT / 'construction-stages.png'), full_page=True)
        # 单独截图表区域
        charts = page.locator('canvas')
        if charts.count() > 0:
            page.locator('.ant-card').filter(has_text='施工阶段内力').screenshot(
                path=str(OUT / 'stage-evolution-chart.png')
            )

    print(f"\n控制台错误: {len(errors)}")
    for e in errors[:4]:
        print(f"  {e[:110]}")

    browser.close()

ok = sum(1 for c in checks if c)
print(f"\n检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
