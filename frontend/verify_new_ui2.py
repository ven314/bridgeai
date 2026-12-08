"""验证帕累托图与横向分布编辑器的界面渲染。"""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8118').rstrip('/')
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '新功能UI验收', 'location': '广州市'},
    'basicParams': {'totalLength': 30, 'spanType': 'single',
                    'bridgeType': ['SIMPLY_SUPPORTED'], 'girderType': 'T_BEAM',
                    'deckWidth': 12, 'girderHeight': 2.5, 'girderHeightMode': 'manual',
                    'laneCount': 2},
    'materialParams': {},
    'loadParams': {'basicWindSpeed': 27.5},
    'designRequirements': {'designLife': 100, 'safetyGrade': 1},
}

report = {'errors': [], 'checks': []}


def check(label, cond, detail=''):
    report['checks'].append({'label': label, 'ok': cond, 'detail': detail})
    print(f"  [{'OK' if cond else 'MISS'}] {label}  {detail}")


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1600, 'height': 1000})
    page.on('console', lambda m: report['errors'].append(m.text) if m.type == 'error' else None)

    page.goto(BASE + '/design')
    page.wait_for_timeout(1500)
    page.evaluate("params => history.replaceState({usr: {params}, key: 'audit'}, '', '/result')", PARAMS)
    page.reload()
    page.wait_for_timeout(22000)

    tabs = page.locator('.ant-tabs-tab')
    labels = [tabs.nth(i).inner_text().strip() for i in range(tabs.count())]
    print(f"标签页: {labels}")

    # ── 静力分析页：横向分布编辑器 ──
    static_idx = next((i for i, t in enumerate(labels) if '静力' in t), None)
    if static_idx is not None:
        tabs.nth(static_idx).click()
        page.wait_for_timeout(2500)
        text = page.locator('.ant-tabs-tabpane-active').inner_text()
        for kw in ['荷载横向分布', '计算方法', '跨中最大系数', '支点最大系数', '调整']:
            check(f'静力页含「{kw}」', kw in text)
        page.screenshot(path=str(OUT / 'transverse-panel.png'), full_page=True)

        # 点击「调整」进入编辑态
        try:
            page.get_by_role('button', name='调整').click()
            page.wait_for_timeout(1200)
            edit_text = page.locator('.ant-tabs-tabpane-active').inner_text()
            for kw in ['主梁片数', '梁间距', '恢复自动']:
                check(f'编辑态含「{kw}」', kw in edit_text)
            page.screenshot(path=str(OUT / 'transverse-editing.png'), full_page=True)
            page.get_by_role('button', name='恢复自动').click()
            page.wait_for_timeout(800)
        except Exception as e:
            check('进入编辑态', False, str(e)[:60])

    # ── 参数优化页：三个标签 ──
    opt_idx = next((i for i, t in enumerate(labels) if '参数优化' in t), None)
    if opt_idx is not None:
        tabs.nth(opt_idx).click()
        page.wait_for_timeout(9000)
        # 外层 Tabs 与内层 Tabs 嵌套，用 tabpanel 角色精确定位
        panel = page.locator('[role="tabpanel"]:visible').first
        text = panel.inner_text()
        for kw in ['遗传算法优化', '可靠度优化', '帕累托前沿']:
            check(f'优化页含「{kw}」', kw in text)
        page.screenshot(path=str(OUT / 'optimization-tabs.png'), full_page=True)

        # 切到帕累托
        try:
            page.get_by_role('tab', name='帕累托前沿').click()
            page.wait_for_timeout(1500)
            before = page.locator('[role="tabpanel"]:visible').first.inner_text()
            check('帕累托页初始提示', '尚未计算' in before or '帕累托' in before)

            page.get_by_role('button', name='计算帕累托前沿').click()
            # 等待计算完成（最多 120 秒）
            for _ in range(60):
                page.wait_for_timeout(2000)
                body = page.locator('[role="tabpanel"]:visible').first.inner_text()
                if '边际成本分析' in body or '计算失败' in body:
                    break
            page.screenshot(path=str(OUT / 'pareto-chart.png'), full_page=True)
            final = page.locator('[role="tabpanel"]:visible').first.inner_text()
            for kw in ['帕累托前沿', '边际成本', '规范', '决策建议']:
                check(f'帕累托结果含「{kw}」', kw in final)
            check('图表已渲染', page.locator('canvas').count() > 0,
                  f'{page.locator("canvas").count()} 个 canvas')
        except Exception as e:
            check('帕累托计算', False, str(e)[:80])

    browser.close()

(OUT / 'new-features-2.json').write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

print()
print(f"控制台错误: {len(report['errors'])}")
for e in report['errors'][:5]:
    print(f"  {e[:120]}")

ok = sum(1 for c in report['checks'] if c['ok'])
print()
print(f"检查通过: {ok}/{len(report['checks'])}")
sys.exit(0 if not report['errors'] and ok == len(report['checks']) else 1)
