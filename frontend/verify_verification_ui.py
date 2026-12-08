"""验证「验证体系」面板。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8118'
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': '验证面板测试', 'location': '广州市'},
    'basicParams': {'totalLength': 30, 'spanType': 'single',
                    'bridgeType': ['SIMPLY_SUPPORTED'], 'girderType': 'T_BEAM',
                    'deckWidth': 12, 'girderHeight': 2.0, 'girderHeightMode': 'manual',
                    'laneCount': 2},
    'materialParams': {'mainGirderConcrete': 'C50'},
    'loadParams': {},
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
    page.wait_for_timeout(25000)

    tabs = page.locator('.ant-tabs-tab')
    labels = [tabs.nth(i).inner_text().strip() for i in range(tabs.count())]
    print(f"标签数: {len(labels)}")

    idx = next((i for i, t in enumerate(labels) if '验证体系' in t), None)
    check('存在「验证体系」标签', idx is not None)

    if idx is not None:
        tabs.nth(idx).click()
        page.wait_for_timeout(5000)

        panel = page.locator('[role="tabpanel"]:visible').first
        text = panel.inner_text()

        for kw in ['验证脚本', '检查项', '覆盖模块', '已知局限',
                   '验证理念', '各模块验证方法与精度', '诚实说明']:
            check(f'含「{kw}」', kw in text)

        # 模块名
        for m in ['核心力学', '可靠度', '施工阶段', '经济性', '施工图', '端到端']:
            check(f'模块「{m}」', m in text)

        # 局限
        for lim in ['施工阶段的简支状态误差', '基本周期的多方法离散',
                    '索支承结构的预应力模型', '分析精度定位']:
            check(f'局限「{lim}」', lim in text[:6000])

        page.screenshot(path=str(OUT / 'verification-panel.png'), full_page=True)

        # 展开第一个模块检查表格
        #
        # Collapse 默认已展开（defaultActiveKey），无需点击。
        # 直接检查表格内容是否在页面中。
        try:
            panel = page.locator('[role="tabpanel"]:visible').first
            t2 = panel.inner_text()
            check('含基准算例脚本', 'verify_benchmarks.py' in t2)
            check('含手算对照描述', '手算' in t2)
            check('含精度数据', '0.055%' in t2)
        except Exception as e:
            check('检查模块表格', False, str(e)[:50])

    print(f"\n控制台错误: {len(errors)}")
    for e in errors[:5]:
        print(f"  {e[:130]}")

    browser.close()

ok = sum(1 for c in checks if c)
print(f"\n检查通过: {ok}/{len(checks)}")
sys.exit(0 if ok == len(checks) and not errors else 1)
