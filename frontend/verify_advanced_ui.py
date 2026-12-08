"""验证基准算例与方案对比界面。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '高级功能验收', 'location': '广州市'},
    'basicParams': {'totalLength': 30, 'spanType': 'single',
                    'bridgeType': ['SIMPLY_SUPPORTED'], 'girderType': 'T_BEAM',
                    'deckWidth': 12, 'girderHeight': 2.4, 'girderHeightMode': 'manual',
                    'laneCount': 2},
    'materialParams': {'mainGirderConcrete': 'C50', 'usePrestress': True},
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
    page.wait_for_timeout(22000)

    tabs = page.locator('.ant-tabs-tab')
    labels = [tabs.nth(i).inner_text().strip() for i in range(tabs.count())]
    print(f"标签页数: {len(labels)}")
    print(f"标签: {labels}")

    check('含「方案对比」', any('方案对比' in t for t in labels))
    check('含「验证算例」', any('验证算例' in t for t in labels))
    check('标签数为 15', len(labels) == 15, f'{len(labels)}')

    # ── 验证算例 ──
    idx = next((i for i, t in enumerate(labels) if '验证算例' in t), None)
    if idx is not None:
        tabs.nth(idx).click()
        for _ in range(40):
            page.wait_for_timeout(1500)
            panel = page.locator('[role="tabpanel"]:visible').first
            if '基准算例' in panel.inner_text() or '加载失败' in panel.inner_text():
                break

        page.wait_for_timeout(2000)
        panel = page.locator('[role="tabpanel"]:visible').first
        text = panel.inner_text()

        for kw in ['基准算例', '通过算例', '平均误差', '最大误差',
                   'BC-01', 'BC-07', 'BC-08', '分类覆盖']:
            check(f'算例页含「{kw}」', kw in text)

        page.screenshot(path=str(OUT / 'benchmarks.png'), full_page=True)

        # 展开一个算例看手算过程
        try:
            expand = panel.locator('.ant-table-row-expand-icon').first
            expand.click()
            page.wait_for_timeout(1200)
            expanded = panel.inner_text()
            for kw in ['手算过程', '公式', '代入计算', '截面面积', '恒载合计']:
                check(f'展开后含「{kw}」', kw in expanded)
            page.screenshot(path=str(OUT / 'benchmark-detail.png'), full_page=True)
        except Exception as e:
            check('展开算例', False, str(e)[:60])

    # ── 方案对比 ──
    idx2 = next((i for i, t in enumerate(labels) if '方案对比' in t), None)
    if idx2 is not None:
        tabs.nth(idx2).click()
        page.wait_for_timeout(2000)
        panel = page.locator('[role="tabpanel"]:visible').first
        init_text = panel.inner_text()

        for kw in ['方案配置', '配筋余量系数', '评分权重', '开始对比',
                   '添加方案', '方案A', '方案B', '方案C']:
            check(f'对比页含「{kw}」', kw in init_text)

        # 点击开始对比
        try:
            page.get_by_role('button', name='开始对比').click()
            print('  已点击开始对比，等待分析…')

            for _ in range(100):
                page.wait_for_timeout(2000)
                panel = page.locator('[role="tabpanel"]:visible').first
                t = panel.inner_text()
                if '推荐方案' in t or '对比失败' in t:
                    break

            page.wait_for_timeout(2000)
            panel = page.locator('[role="tabpanel"]:visible').first
            result_text = panel.inner_text()

            for kw in ['推荐方案', '多维评分对比', '各维度最优方案',
                       '详细指标对比', '经济性', '安全性', '施工性']:
                check(f'对比结果含「{kw}」', kw in result_text)

            canvases = page.locator('canvas').count()
            check('雷达图已渲染', canvases >= 1, f'{canvases} 个 canvas')

            page.screenshot(path=str(OUT / 'scheme-compare.png'), full_page=True)

        except Exception as e:
            check('执行方案对比', False, str(e)[:80])

    print(f"\n控制台错误: {len(errors)}")
    for e in errors[:5]:
        print(f"  {e[:120]}")

    browser.close()

ok = sum(1 for c in checks if c)
print(f"\n检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
