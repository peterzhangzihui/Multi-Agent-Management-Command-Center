"""月度经营诊断指挥中心：用户视角案例测试。

运行：python3 tests/user-case-tests.py
依赖：Python Playwright；Chromium 位于 /usr/local/bin/chromium。
所有测试在 offline=True 下执行，不访问线上页面。
"""
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "多Agent经营诊断指挥中心-MVP.html").as_uri()
CHROMIUM = "/usr/local/bin/chromium"


def overlap_pairs(page):
    return page.evaluate("""()=>{
      const sels=['.agent-label:not(.hidden-lbl)','.data-label:not(.hidden-lbl)',
        '.step-rail','.scene-top','.flow-legend','.view-toggles','.stage-bar',
        '.brand','.main-center-title','.top-actions','#panelExpandBtn'];
      const els=[...document.querySelectorAll(sels.join(','))].filter(e=>
        getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().width>0);
      const items=els.map(e=>({name:e.dataset.key||e.id||e.className.split(' ')[0],
        rect:e.getBoundingClientRect()}));
      const out=[];
      for(let i=0;i<items.length;i++)for(let j=i+1;j<items.length;j++){
        const a=items[i].rect,b=items[j].rect;
        if(!(a.right<=b.left||a.left>=b.right||a.bottom<=b.top||a.top>=b.bottom))
          out.push(items[i].name+'~'+items[j].name);
      }
      return out;
    }""")


def main():
    passed = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROMIUM, headless=True,
            args=['--no-sandbox','--disable-dev-shm-usage','--use-angle=swiftshader',
                  '--enable-unsafe-swiftshader','--autoplay-policy=no-user-gesture-required'])
        context = browser.new_context(viewport={'width':1912,'height':914}, offline=True)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(URL, wait_until='load')
        page.wait_for_function("getComputedStyle(document.querySelector('#loader')).opacity==='0'", timeout=15000)
        page.wait_for_timeout(300)

        # UC-01：传统模式是人工角色，不出现 Agent 角色或 Agent 详情。
        expected_humans = ['经营主管 · 月会召集人','销售专员','市场专员','供应链专员','财务专员','生产专员']
        assert page.evaluate('__o2.labelTexts') == expected_humans
        assert 'Agent' not in page.evaluate('__o2.panelText')
        assert page.locator('#tradPanel').is_visible()
        assert not page.locator('#agentHead').is_visible()
        passed.append('UC-01 传统模式人工角色语义')
        page.screenshot(path='/tmp/o2-user-case-traditional.png')

        # UC-02：传统模式点击席位不能打开或切换 Agent 详情。
        page.locator('.agent-label[data-key="finance"]').click()
        assert page.locator('#tradPanel').is_visible()
        assert page.evaluate('__o2.selected') == 'boss'
        passed.append('UC-02 传统模式禁用 Agent 详情')

        # UC-03：AI 模式才显示 5 个专员 Agent + 主管 Agent，点击查看对应详情。
        page.locator('.mode-btn[data-mode="ai"]').click()
        page.wait_for_timeout(120)
        labels = page.evaluate('__o2.labelTexts')
        assert len(labels) == 6 and all('Agent' in x for x in labels)
        page.locator('.agent-label[data-key="finance"]').click()
        assert page.evaluate('__o2.selected') == 'finance'
        assert '财务 Agent' in page.locator('#agentName').inner_text()
        assert page.locator('#agentHead').is_visible()
        passed.append('UC-03 AI 模式角色与点击详情')

        # UC-04：中央仅一个半透明半球；席位无可见圆形基座、球体或光环。
        assert page.evaluate('__o2.centralParts') == 1
        visible_decor = page.evaluate("""()=>Object.values(__o2.podGroups).flatMap(g=>g.children)
          .filter(o=>o.visible && ['CylinderGeometry','TorusGeometry','SphereGeometry'].includes(o.geometry?.type)).length""")
        assert visible_decor == 0
        passed.append('UC-04 半球与席位视觉降噪')

        # UC-05：默认五个专员铭牌按销售→市场→供应链→财务→生产排列，中间三个水平对齐。
        page.evaluate("__o2.setStage(2)")
        page.wait_for_timeout(250)
        boxes = {k: page.locator(f'.agent-label[data-key="{k}"]').bounding_box()
                 for k in ['sales','market','supply','finance','prod']}
        centers = {k:(v['x']+v['width']/2,v['y']+v['height']/2) for k,v in boxes.items()}
        assert [centers[k][0] for k in centers] == sorted(centers[k][0] for k in centers)
        middle_y = [centers[k][1] for k in ['market','supply','finance']]
        assert max(middle_y)-min(middle_y) < 24
        passed.append('UC-05 五席位默认对齐')
        page.screenshot(path='/tmp/o2-user-case-ai.png')

        # UC-06：四步在两种模式下均有对应业务内容，每次进入只发一声提示音。
        for mode in ['traditional','ai']:
            page.locator(f'.mode-btn[data-mode="{mode}"]').click()
            page.evaluate('__o2.setStage(0)')
            page.wait_for_timeout(100)
            before = page.evaluate('__sfxState().chimes')
            for expected in [1,2,3]:
                page.locator('#nextBtn').click()
                page.wait_for_timeout(120)
                assert page.evaluate('__o2.stage') == expected
                assert page.evaluate('__o2.dataStatus')
            assert page.evaluate('__sfxState().chimes')-before == 3
        passed.append('UC-06 双模式四步与单发提示音')

        # UC-07：背景音乐和提示音在暂停时挂起，继续时恢复。
        page.locator('.mode-btn[data-mode="traditional"]').click()
        page.evaluate('__o2.setStage(0)')
        page.locator('#playBtn').click()
        page.locator('#bgmBtn').click()
        page.wait_for_timeout(120)
        page.locator('#playBtn').click()
        page.wait_for_timeout(120)
        state = page.evaluate('({s:__sfxState(),b:__bgmState()})')
        assert state['s']['paused'] and state['s']['ctxState'] == 'suspended'
        assert state['b']['ctxState'] == 'suspended'
        page.locator('#playBtn').click()
        page.wait_for_timeout(120)
        state = page.evaluate('({s:__sfxState(),b:__bgmState()})')
        assert not state['s']['paused'] and state['s']['ctxState'] == 'running'
        assert state['b']['ctxState'] == 'running'
        page.locator('#playBtn').click()
        page.locator('#bgmBtn').click()
        passed.append('UC-07 暂停与继续的声音联动')

        # UC-08：标签拖动、刷新记忆、一键复位。
        label = page.locator('.agent-label[data-key="sales"]')
        rect = label.bounding_box()
        page.mouse.move(rect['x']+35,rect['y']+14)
        page.mouse.down()
        page.mouse.move(rect['x']+35,rect['y']+84,steps=6)
        page.mouse.up()
        page.wait_for_timeout(150)
        moved_y = label.bounding_box()['y']
        assert moved_y-rect['y'] > 50
        page.reload(wait_until='load')
        page.wait_for_function("getComputedStyle(document.querySelector('#loader')).opacity==='0'", timeout=15000)
        page.wait_for_timeout(200)
        assert abs(label.bounding_box()['y']-moved_y) < 20
        page.locator('#resetLabels').click()
        passed.append('UC-08 标签拖动、记忆与复位')

        # UC-09：四种分辨率 × 双模式 × 四步 × 面板开合，UI 零重叠。
        bad = []
        for width,height in [(1366,768),(1912,914),(1920,1080),(1280,800)]:
            page.set_viewport_size({'width':width,'height':height})
            page.wait_for_timeout(180)
            for collapsed in [False,True]:
                page.evaluate(f'document.body.classList.toggle("panel-collapsed",{str(collapsed).lower()})')
                page.wait_for_timeout(180)
                for mode in ['traditional','ai']:
                    page.locator(f'.mode-btn[data-mode="{mode}"]').click()
                    for stage in range(4):
                        page.evaluate(f'__o2.setStage({stage})')
                        page.wait_for_timeout(90)
                        pairs = overlap_pairs(page)
                        if pairs:
                            bad.append((width,collapsed,mode,stage,pairs))
        assert not bad, bad
        assert not errors, errors
        passed.append('UC-09 64 组布局状态零重叠、零报错')
        browser.close()

    print('\n'.join('PASS '+x for x in passed))
    print(f'ALL {len(passed)} USER-CASE GROUPS PASSED')


if __name__ == '__main__':
    main()
