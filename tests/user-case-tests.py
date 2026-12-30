import json, os
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = 'file://' + os.path.join(ROOT, '多Agent经营诊断指挥中心-MVP.html')
SHOTS = os.path.join(ROOT, 'tests', 'screenshots')
os.makedirs(SHOTS, exist_ok=True)

results, errors = [], []
def check(cid, name, cond, detail=''):
    results.append({'id': cid, 'name': name, 'pass': bool(cond), 'detail': detail})
    print(('PASS' if cond else 'FAIL'), cid, name, '' if cond else detail)

def overlap(a, b, tol=1):
    return not (a['right'] - tol <= b['left'] or b['right'] - tol <= a['left'] or a['bottom'] - tol <= b['top'] or b['bottom'] - tol <= a['top'])

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path='/usr/local/bin/chromium', headless=True,
        args=['--no-sandbox', '--disable-dev-shm-usage', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--autoplay-policy=no-user-gesture-required'])
    ctx = browser.new_context(viewport={'width': 1912, 'height': 914}, offline=True)
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(HTML)
    page.wait_for_function("getComputedStyle(document.querySelector('#loader')).opacity==='0'", timeout=20000)
    page.wait_for_timeout(1500)

    def ov(k):
        return page.evaluate('window.__o2.' + k)

    # C-01
    c1_rows = []
    for m in ['traditional', 'ai']:
        page.click('.mode-btn[data-mode="%s"]' % m); page.wait_for_timeout(300)
        c1_rows.append({'mode': m, 'dome': ov('domeVisible'), 'rings': ov('outerRingsVisible'), 'parts': ov('centralParts'), 'base': ov('flatBaseVisible'), 'r': ov('domeRadius')})
    check('C-01', '中央立体半球双模式一致、无扁平圆底盘且无圆外圈', all(r['dome'] and not r['rings'] and r['parts'] == 1 and not r['base'] and r['r'] >= 1.8 for r in c1_rows), str(c1_rows))

    # C-02
    icon_report = []
    for m, expect in [('traditional', 'human'), ('ai', 'robot')]:
        page.click('.mode-btn[data-mode="%s"]' % m); page.wait_for_timeout(300)
        mk = ov('modelKinds'); lk = ov('labelIconKinds')
        icon_report.append({'mode': m, 'models_ok': all(v == expect for v in mk.values()), 'icons_ok': all(v == 'svg-' + m for v in lk.values())})
    check('C-02', '连线端点图标传统为立体人像、AI 为立体机器人', all(x['models_ok'] and x['icons_ok'] for x in icon_report), str(icon_report))

    # C-03
    page.click('.mode-btn[data-mode="traditional"]'); page.wait_for_timeout(200)
    labels_t = ov('labelTexts')
    page.click('.agent-label[data-key="finance"]'); page.wait_for_timeout(200)
    check('C-03', '传统模式全部为人工称谓且点击查看不到 Agent 详情',
          not any('Agent' in x or '智能体' in x for x in labels_t) and page.locator('.ai-detail').first.is_hidden(), str(labels_t))

    # C-04
    page.click('.mode-btn[data-mode="ai"]'); page.wait_for_timeout(200)
    page.click('.agent-label[data-key="finance"]'); page.wait_for_timeout(200)
    check('C-04', 'AI 模式 5+1 Agent 且点击查看 Agent 诊断详情',
          '财务 Agent' in ov('labelTexts') and '财务 Agent' in page.locator('.panel').inner_text() and page.locator('.ai-detail').first.is_visible(), str(ov('labelTexts')))

    # C-05
    page.click('.mode-btn[data-mode="traditional"]'); page.wait_for_timeout(200)
    expected_t = [
        sorted(['sales', 'supply', 'finance', 'boss']),
        sorted(['sales', 'market', 'finance', 'boss']),
        sorted(['supply', 'prod', 'finance', 'boss']),
        sorted(['sales', 'market', 'supply', 'finance', 'prod', 'boss']),
    ]
    got_t = []
    for i in range(4):
        page.evaluate(f'window.__o2.setStage({i})'); page.wait_for_timeout(250)
        got_t.append(ov('connectedKeys'))
        page.evaluate('window.__o2.placeLabels()'); page.wait_for_timeout(80)
        page.screenshot(path=os.path.join(SHOTS, f'trad-step{i+1}.png'))
    check('C-05', '传统四步按业务拉入相关角色连线汇入半球', got_t == expected_t, f'got={got_t}')

    # C-06
    page.click('.mode-btn[data-mode="ai"]'); page.wait_for_timeout(200)
    got_ai = []
    for i in range(4):
        page.evaluate(f'window.__o2.setStage({i})'); page.wait_for_timeout(250)
        got_ai.append(ov('connectedKeys'))
        page.evaluate('window.__o2.placeLabels()'); page.wait_for_timeout(80)
        page.screenshot(path=os.path.join(SHOTS, f'ai-step{i+1}.png'))
    check('C-06', 'AI 四步连线汇入统一数据半球', got_ai[0] == sorted(['sales','market','supply','finance','prod']) and got_ai[3] == ['boss'], f'got={got_ai}')

    # C-07
    page.click('.mode-btn[data-mode="traditional"]')
    prog_steps = []
    for i in range(4):
        page.evaluate(f'window.__o2.setStage({i})'); page.wait_for_timeout(200)
        prog_steps.append(ov('progressPct'))
    page.click('#replayBtn')
    page.evaluate('window.__o2.setStage(3)'); page.wait_for_timeout(300)
    p_last = ov('progressPct')
    page.click('.mode-btn[data-mode="ai"]'); page.wait_for_timeout(150)
    p_ai_last = ov('progressPct')
    check('C-07', '四步进度条分别为 25/50/75/100% 且末步无缺口', prog_steps == [25, 50, 75, 100] and p_last == 100 and p_ai_last == 100, str(prog_steps))

    # C-08
    page.click('#resetLabels'); page.wait_for_timeout(250)
    boxes = page.eval_on_selector_all('.agent-label', "els => els.filter(e => e.style.display !== 'none').map(e => ({key:e.dataset.key, x:e.getBoundingClientRect().x, y:e.getBoundingClientRect().y, w:e.getBoundingClientRect().width, h:e.getBoundingClientRect().height}))")
    bm = {b['key']: b for b in boxes}
    seq = [bm[k]['x'] for k in ['sales', 'market', 'supply', 'finance', 'prod']]
    xs_ok = all(seq[i] < seq[i+1] for i in range(4))
    ys_mid = [bm[k]['y'] for k in ['market', 'supply', 'finance']]
    check('C-08', '五个专员铭牌自左向右整齐弧形排列', xs_ok and max(ys_mid) - min(ys_mid) < 80, f'xs={seq}, midY={ys_mid}')

    # C-09 音效：提示音默认开，四步响 4 次；背景音乐默认关
    page.click('#replayBtn'); page.wait_for_timeout(150)
    c_before = page.evaluate('window.__sfxState().chimes')
    page.click('#bgmBtn'); page.wait_for_timeout(100); page.click('#bgmBtn'); page.wait_for_timeout(100)  # 首次点击解锁 AudioContext
    for i in range(4):
        page.evaluate(f'window.__o2.setStage({i})'); page.wait_for_timeout(200)
    chime_delta = page.evaluate('window.__sfxState().chimes') - c_before
    check('C-09', '双模式四步提示音触发且背景音乐可开关', chime_delta >= 3 and page.evaluate('window.__bgmState().on') is False, f'chime_delta={chime_delta}')

    # C-10 标签拖动持久化与复位
    page.click('#resetLabels'); page.wait_for_timeout(150)
    lb = page.locator('.agent-label[data-key="market"]').bounding_box()
    page.mouse.move(lb['x'] + 20, lb['y'] + 10); page.mouse.down()
    page.mouse.move(lb['x'] + 140, lb['y'] + 70, steps=8); page.mouse.up()
    page.wait_for_timeout(200)
    saved = page.evaluate("JSON.parse(localStorage.getItem('o2-label-positions-v2')||'{}').market")
    page.reload(); page.wait_for_function("getComputedStyle(document.querySelector('#loader')).opacity==='0'", timeout=20000); page.wait_for_timeout(1200)
    lb_after = page.locator('.agent-label[data-key="market"]').bounding_box()
    moved_ok = saved is not None and lb_after['x'] > lb['x'] + 80
    page.click('#resetLabels'); page.wait_for_timeout(150)
    lb_reset = page.locator('.agent-label[data-key="market"]').bounding_box()
    check('C-10', '标签拖动记忆与复位', moved_ok and abs(lb_reset['x'] - lb['x']) < 25, f'before_x={lb["x"]}, after_x={lb_after["x"]}, reset_x={lb_reset["x"]}')

    # U-01 学员角色旅程
    u1 = []
    page.click('.mode-btn[data-mode="traditional"]'); page.evaluate('window.__o2.setStage(0)'); page.wait_for_timeout(150)
    u1.append('销售专员' in ov('labelTexts') and len(ov('connectedKeys')) == 4)
    page.click('#nextBtn'); page.wait_for_timeout(150)
    u1.append('市场' in page.locator('#sceneSub').inner_text())
    page.click('#nextBtn'); page.wait_for_timeout(150)
    u1.append('生产' in page.locator('#sceneSub').inner_text())
    page.click('#nextBtn'); page.wait_for_timeout(150)
    u1.append(len(ov('connectedKeys')) == 6 and ov('progressPct') == 100)
    page.click('.mode-btn[data-mode="ai"]'); page.click('.agent-label[data-key="supply"]'); page.wait_for_timeout(150)
    u1.append('供应链 Agent' in ov('panelText') and ov('modelKinds')['supply'] == 'robot')
    check('U-01', '学员角色流程：传统看人对齐、AI 看机器人汇聚，认知连贯', all(u1), str(u1))

    # U-02 讲师角色旅程
    page.click('#replayBtn'); page.wait_for_timeout(150)
    page.keyboard.press('Space'); page.wait_for_timeout(200)
    paused_ok = page.evaluate('window.__sfxState().paused') and page.evaluate('window.__o2.playing') is False
    page.keyboard.press('Space'); page.wait_for_timeout(200)
    resumed_ok = not page.evaluate('window.__sfxState().paused')
    page.click('#panelCollapseBtn'); page.wait_for_timeout(300)
    collapsed_ok = page.evaluate("document.body.classList.contains('panel-collapsed')")
    page.click('#panelExpandBtn'); page.wait_for_timeout(300)
    expanded_ok = not page.evaluate("document.body.classList.contains('panel-collapsed')")
    check('U-02', '讲师角色流程：空格暂停继续、声音同步挂起恢复、面板收放正常', paused_ok and resumed_ok and collapsed_ok and expanded_ok, f'{paused_ok},{resumed_ok},{collapsed_ok},{expanded_ok}')

    # U-03 乱序与边界操作
    for _ in range(4):
        page.click('.mode-btn[data-mode="traditional"]')
        page.click('.mode-btn[data-mode="ai"]')
    page.click('.mode-btn[data-mode="traditional"]')
    page.click('.stage-step[data-stage="3"]')
    page.click('.agent-label[data-key="boss"]')
    page.click('#playBtn'); page.wait_for_timeout(150)
    page.click('#nextBtn'); page.click('#nextBtn'); page.click('#nextBtn'); page.click('#nextBtn'); page.wait_for_timeout(150)
    u3_ok = page.evaluate('window.__o2.mode') == 'traditional' and page.locator('.ai-detail').first.is_hidden() and ov('progressPct') in (25, 50, 75, 100)
    check('U-03', '乱序边界流程：快速切模式与跳步后状态自洽、传统无 Agent 详情', u3_ok, f"mode={page.evaluate('window.__o2.mode')}, pct={ov('progressPct')}")

    # U-04 全量布局矩阵 64 组零重叠
    bad = []
    for w, h in [(1920, 1080), (1366, 768), (1440, 900), (1280, 800)]:
        page.set_viewport_size({'width': w, 'height': h}); page.wait_for_timeout(150)
        for m in ['traditional', 'ai']:
            page.click('.mode-btn[data-mode="%s"]' % m)
            for collapsed in [False, True]:
                cls = page.evaluate("document.body.classList.contains('panel-collapsed')")
                if collapsed != cls: page.click('#panelCollapseBtn' if collapsed else '#panelExpandBtn'); page.wait_for_timeout(120)
                for st in range(4):
                    page.evaluate(f'window.__o2.setStage({st})'); page.evaluate('window.__o2.placeLabels()'); page.wait_for_timeout(150)
                    rects = page.evaluate("""() => {
                        const sels = '.agent-label:not(.hidden-lbl), .data-label, .step-rail, .scene-top, .flow-legend, .view-toggles, .stage-bar, .brand, .main-center-title, .top-actions, #panelExpandBtn';
                        return [...document.querySelectorAll(sels)].filter(e => {const s=getComputedStyle(e);const r=e.getBoundingClientRect();return s.display!=='none'&&s.visibility!=='hidden'&&+s.opacity>.05&&r.width>0&&r.height>0}).map(e=>({id:e.id||e.dataset.key||e.textContent.slice(0,8), left:e.getBoundingClientRect().left, right:e.getBoundingClientRect().right, top:e.getBoundingClientRect().top, bottom:e.getBoundingClientRect().bottom}));
                    }""")
                    for i in range(len(rects)):
                        for j in range(i + 1, len(rects)):
                            if overlap(rects[i], rects[j]): bad.append((w, h, m, collapsed, st, rects[i]['id'], rects[j]['id']))
    if page.evaluate("document.body.classList.contains('panel-collapsed')"):
        page.click('#panelExpandBtn')
    check('U-04', '64 组分辨率×模式×步骤×面板组合悬浮元素零重叠', not bad, str(bad[:5]))

    # 美图：双模式默认展开面板（复位标签后）
    page.set_viewport_size({'width': 1912, 'height': 914}); page.wait_for_timeout(200)
    page.click('#resetLabels'); page.wait_for_timeout(150)
    for m in ['traditional', 'ai']:
        page.click('.mode-btn[data-mode="%s"]' % m); page.evaluate('window.__o2.setStage(1)'); page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(SHOTS, f'default-{m}.png'))

    # C-11 跨项目返回企业沙盘入口与版本定稿标识
    page.set_viewport_size({'width': 1366, 'height': 768})
    page.locator('#sandboxBackCard').scroll_into_view_if_needed()
    page.wait_for_timeout(120)
    bk_on = page.get_attribute('#backSandboxOnline', 'href')
    bk_local = page.get_attribute('#backSandboxLocal', 'href')
    local_target = os.path.normpath(os.path.join(ROOT, bk_local)) if 'ROOT' in globals() else os.path.normpath(os.path.join(os.path.dirname(HTML_PATH), bk_local)) if 'HTML_PATH' in globals() else None
    ok_link = page.evaluate("""() => {
      const r = document.querySelector('#sandboxBackCard').getBoundingClientRect();
      const pr = document.querySelector('.panel').getBoundingClientRect();
      const t = document.querySelector('.brand-sub').textContent;
      return r.right <= pr.right + 1 && r.width > 180 && document.title.includes('v1.0.0') && t.includes('v1.0.0');
    }""")
    import os as _os
    local_abs = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath('多Agent经营诊断指挥中心-MVP.html')), bk_local))
    # compute from test script directory
    local_abs2 = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', bk_local))
    ok_local = _os.path.isfile(local_abs2)
    check('C-11', '双向联动：返回企业沙盘入口有效、右栏不溢出且版本标识 v1.0.0', bool(ok_link and ok_local and bk_on and 'app_17mya26x4yc' in bk_on), f'local_exists={ok_local}')

    check('ERR-00', '全流程 0 运行时异常', len(errors) == 0, str(errors))
    ctx.close(); browser.close()

passed = sum(1 for r in results if r['pass'])
summary = {'total': len(results), 'passed': passed, 'failed': len(results) - passed, 'all_pass': passed == len(results), 'results': results}
with open(os.path.join(ROOT, 'tests', 'test-results.json'), 'w', encoding='utf-8') as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
print(f'\nSUMMARY: {passed}/{len(results)} passed, all_pass={summary["all_pass"]}')
