"""检查界面渲染、可访问性与主要交互是否有问题。"""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:4173').rstrip('/')
OUT = Path(__file__).resolve().parent / 'ui-audit'
OUT.mkdir(exist_ok=True)

PARAMS = {
    'projectInfo': {'projectName': 'UI 审查', 'location': '广州市'},
    'basicParams': {'totalLength': 240, 'spanType': 'single', 'bridgeType': ['CABLE_STAYED'],
                    'girderType': 'BOX_DOUBLE', 'deckWidth': 22, 'girderHeight': 3.2,
                    'girderHeightMode': 'manual', 'laneCount': 4},
    'materialParams': {}, 'loadParams': {'basicWindSpeed': 30, 'enableDynamicWind': True},
    'designRequirements': {},
}

report = {'pages': [], 'consoleErrors': [], 'networkFailures': [], 'a11y': []}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1600, 'height': 1000})
    page.on('console', lambda m: report['consoleErrors'].append(m.text) if m.type == 'error' else None)
    page.on('requestfailed', lambda r: report['networkFailures'].append(f'{r.url} :: {r.failure}'))

    # ── 设计页 ──
    page.goto(BASE + '/design')
    page.wait_for_timeout(2500)
    page.screenshot(path=str(OUT / 'design.png'), full_page=True)
    report['pages'].append({'page': 'design', 'title': page.title()})

    # 检查按钮是否有可读名称、输入框是否有标签
    a11y = page.evaluate("""() => {
      const btns = [...document.querySelectorAll('button')].map(b => ({
        text: (b.innerText || '').trim().slice(0, 30),
        aria: b.getAttribute('aria-label'),
        title: b.getAttribute('title'),
      }));
      const unnamed = btns.filter(b => !b.text && !b.aria && !b.title);
      const inputs = [...document.querySelectorAll('input')].map(i => ({
        id: i.id, name: i.name, placeholder: i.placeholder,
        labelled: !!(i.labels && i.labels.length) || !!i.getAttribute('aria-label') || !!i.closest('label'),
      }));
      const unlabelled = inputs.filter(i => !i.labelled && !i.placeholder && !i.name && !i.id);
      return { buttons: btns.length, unnamedButtons: unnamed, inputs: inputs.length, unlabelledInputs: unlabelled.length };
    }""")
    report['a11y'].append({'page': 'design', **a11y})

    # ── 结果页 ──
    page.evaluate("params => history.replaceState({usr: {params}, key: 'audit'}, '', '/result')", PARAMS)
    page.reload()
    page.wait_for_timeout(6000)
    page.screenshot(path=str(OUT / 'result-3d.png'), full_page=True)

    # 遍历所有标签页
    tabs = page.locator('.ant-tabs-tab').all()
    report['pages'].append({'page': 'result', 'tabs': len(tabs)})
    for i in range(len(tabs)):
        t = page.locator('.ant-tabs-tab').nth(i)
        label = (t.inner_text() or '').strip()
        t.click()
        page.wait_for_timeout(2200)
        safe = ''.join(c if c.isalnum() else '-' for c in label)[:16]
        page.screenshot(path=str(OUT / f'tab-{i:02d}-{safe}.png'), full_page=True)
        # 检查标签页内容是否为空
        empty = page.evaluate("""() => {
          const pane = document.querySelector('.ant-tabs-tabpane-active');
          if (!pane) return 'no-pane';
          const text = (pane.innerText || '').trim();
          return text.length < 20 ? 'nearly-empty:' + text.length : 'ok';
        }""")
        if empty != 'ok':
            report['pages'].append({'tab': label, 'issue': empty})

    # ── 移动端 ──
    page.set_viewport_size({'width': 430, 'height': 932})
    page.goto(BASE + '/design')
    page.wait_for_timeout(2000)
    page.screenshot(path=str(OUT / 'design-mobile.png'), full_page=True)
    overflow = page.evaluate(
        "() => document.documentElement.scrollWidth > window.innerWidth + 1")
    report['pages'].append({'page': 'design-mobile', 'horizontalOverflow': overflow})

    browser.close()

(OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(report, ensure_ascii=False, indent=2))
