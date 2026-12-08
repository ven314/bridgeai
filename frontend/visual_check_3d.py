"""Visual regression checks for the concept viewer; API responses are mocked, not engineering checks."""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'visual-checks'
OUT.mkdir(exist_ok=True)
BASE = (sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:3000').rstrip('/')

CASES = [
    ('t-beam', 'SIMPLY_SUPPORTED', 'T_BEAM', 50, 12, 3.13, 'single', 1),
    ('continuous', 'CONTINUOUS', 'BOX_DOUBLE', 150, 16, 3, 'multi', 3),
    ('cable-stayed', 'CABLE_STAYED', 'BOX_SINGLE', 240, 22, 3.0, 'single', 1),
    ('suspension', 'SUSPENSION', 'BOX_SINGLE', 600, 28, 3.5, 'single', 1),
    ('arch', 'ARCH', 'BOX_SINGLE', 120, 16, 2.5, 'single', 1),
    ('truss', 'SIMPLY_SUPPORTED', 'STEEL_TRUSS', 80, 12, 4, 'single', 1),
]


def parameters(case):
    name, bridge_type, girder, length, width, height, layout, count = case
    return {
        'projectInfo': {'projectName': 'Viewer QA: ' + name, 'location': 'test', 'designCompany': ''},
        'basicParams': {'totalLength': length, 'spanType': layout, 'spanCount': count,
                        'bridgeType': [bridge_type], 'girderType': girder, 'deckWidth': width,
                        'girderHeight': height, 'girderHeightMode': 'manual', 'laneCount': 4 if width > 15 else 2,
                        'pierType': 'COLUMN'},
        'materialParams': {'mainGirderConcrete': 'C50'},
        'loadParams': {'basicWindSpeed': 27.5},
        'designRequirements': {'optimizationGoals': ['cost'], 'designLife': 100},
    }


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1600, 'height': 1050}, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.route('**/api/**', lambda route: route.fulfill(
        content_type='application/json', body='[]' if '/recommend' in route.request.url else '{}'))
    measurements = []
    for case in CASES:
        name = case[0]
        page.goto(BASE + '/design')
        page.evaluate("params => history.replaceState({usr: {params}, key: 'visual-check'}, '', '/result')", parameters(case))
        page.reload()
        page.locator('.bridge-viewer').wait_for()
        page.locator('canvas').wait_for()
        page.wait_for_timeout(2500)
        assert page.locator('canvas').evaluate('(c) => c.width > 0 && c.height > 0')
        page.locator('.bridge-viewer').screenshot(path=str(OUT / f'{name}.png'))
        measurements.append({'case': name, 'bounds': page.locator('.bridge-stage').bounding_box()})
        if name == 'cable-stayed':
            page.get_by_role('button', name='白模', exact=True).click()
            page.get_by_role('button', name='摄影棚', exact=True).click()
            page.wait_for_timeout(1200)
            page.locator('.bridge-viewer').screenshot(path=str(OUT / 'cable-clay-studio.png'))
            page.get_by_role('button', name='实材', exact=True).click()
            page.get_by_role('button', name='河岸', exact=True).click()
            for view in ['立面', '端视', '俯视', '透视']:
                page.get_by_role('button', name=view, exact=True).click()
                page.wait_for_timeout(1000)
                assert page.get_by_role('button', name=view, exact=True).get_attribute('aria-pressed') == 'true'
                page.locator('.bridge-viewer').screenshot(path=str(OUT / f'cable-{view}.png'))
            for label in ['车辆尺度', '参考网格', '自动环绕']:
                page.get_by_label(label, exact=True).check()
                page.wait_for_timeout(500)
                page.get_by_label(label, exact=True).uncheck()
            page.get_by_role('button', name='重置视角', exact=True).click()
            page.get_by_role('button', name='全屏查看', exact=True).click()
            page.wait_for_timeout(500)
            assert page.locator('.bridge-viewer').evaluate('(el) => document.fullscreenElement === el || el.classList.contains("is-expanded")')
            page.get_by_role('button', name='退出全屏', exact=True).click()
            page.set_viewport_size({'width': 720, 'height': 1000})
            page.wait_for_timeout(1000)
            page.locator('.bridge-viewer').screenshot(path=str(OUT / 'compact.png'))
            page.set_viewport_size({'width': 1600, 'height': 1050})
    browser.close()
    result = {'errors': errors, 'cases': measurements}
    (OUT / 'results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True))
    if errors:
        raise AssertionError('\n'.join(errors))
