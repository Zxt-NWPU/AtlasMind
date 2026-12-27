"""Additional local mail acceptance checks with disposable data and Chrome."""
import base64
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from uuid import uuid4
import wave

import httpx
from PIL import Image
import uvicorn
from playwright.sync_api import sync_playwright

from atlas import model
from atlas.domain import Decision
from atlas.web import app
from browser_mail_conversation import scripted as normal_reply

STARTED = threading.Event()
RELEASE = threading.Event()
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/mobile/mail-20261227-final-quality"


def scripted(state, turn, *args):
    if turn.text == "等待晚到的合成答复":
        STARTED.set()
        assert RELEASE.wait(15), "late-result scenario was not released"
        return Decision(action="teach", reply="原私教的迟到合成结果"), []
    return normal_reply(state, turn, *args)


def run(browser, base):
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    with httpx.Client(base_url=base, timeout=30) as client:
        def post(path, data):
            r = client.post("/api/" + path, json=data)
            assert r.is_success, (r.status_code, r.text)
            return r.json()

        auth = post("auth/register", {"name":"最终质量合成账号", "password":"only-for-isolated-test"})
        client.headers["Authorization"] = "Bearer " + auth["token"]
        coach = post("coaches", {"guide":"uke"})["id"]
        other = post("coaches", {"guide":"pitch"})["id"]
        path = "coaches/" + coach
        def state():
            return client.get("/api/" + path).json()
        def turn(command="talk", **kw):
            return post(path + "/turn", dict(command=command, revision=state()["revision"], request_id=uuid4().hex, **kw))
        ex = turn("interview")["exercise"]["id"]
        answer = turn("submit", exercise_id=ex, text="读数为十二，单位待核对")["history"][-1]["id"]
        for i in range(65):
            turn(text=f"最终质量合成消息{i}")
        name = state()["name"]
        other_name = client.get("/api/coaches/" + other).json()["name"]
        context = browser.new_context(viewport={"width":390,"height":820}, reduced_motion="reduce")
        page = context.new_page()
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            page.goto(base)
            page.evaluate("t=>localStorage.setItem('atlasToken',t)", auth["token"])
            page.reload()
            page.locator(".thread .row").filter(has_text=name).click()
            page.locator("#text").wait_for()
            page.wait_for_function("chatHistory && !chatHistory.initializing")

            # A05: hold a real history request while repeated top gestures arrive.
            pending = []
            page.route("**/history?limit=20&before=*", lambda route: pending.append(route))
            page.get_by_text("加载更早记录", exact=True).click()
            page.wait_for_function("chatHistory.loading")
            page.locator(".conversation").hover()
            for _ in range(8):
                page.mouse.wheel(0, -600)
            assert len(pending) == 1, len(pending)
            pending.pop().continue_()
            page.wait_for_function("!chatHistory.loading")
            page.unroute("**/history?limit=20&before=*")
            ids = page.locator("article.response").evaluate_all("rows=>rows.map(e=>e.dataset.messageId)")
            assert len(ids) == len(set(ids)) and len(ids) > 20
            results.append("A05 slow history: eight top gestures, one request, unique turns")

            # A04: emulate a delayed tall image settling above a restored anchor.
            # Existing messages have attachment buttons rather than inline long images;
            # this synthetic DOM insert exercises the documented load-settle hook.
            png = io.BytesIO(); Image.new("RGB", (80, 800), "white").save(png, format="PNG")
            image_requests = []
            page.route("**/quality-delayed-image.png", lambda route: image_requests.append(route))
            page.evaluate("() => new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
            page.evaluate("""() => {
              let main=document.querySelector('.conversation'); main.scrollTop=main.scrollHeight/2;
              const old=historyAnchor();chat(old);main=document.querySelector('.conversation');
              const first=main.querySelector('.chatMessage');
              const image=new Image(); image.id='qualityDelayedImage'; image.style.width='80px';
              first.append(image); image.src='/quality-delayed-image.png';
              window.qualityAnchor=old;
            }""")
            page.wait_for_function("document.querySelector('#qualityDelayedImage') && !document.querySelector('#qualityDelayedImage').complete")
            assert len(image_requests) == 1
            image_requests.pop().fulfill(body=png.getvalue(), content_type="image/png")
            page.wait_for_function("document.querySelector('#qualityDelayedImage').naturalHeight===800")
            page.evaluate("() => new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
            page.wait_for_timeout(100)
            anchor = page.evaluate("({before:qualityAnchor,after:historyAnchor()})")
            assert anchor["before"]["id"] == anchor["after"]["id"], anchor
            assert abs(anchor["before"]["offset"] - anchor["after"]["offset"]) <= 3, anchor
            page.unroute("**/quality-delayed-image.png")
            results.append("A04 delayed synthetic long image: restored turn and offset remain stable")

            # Once the reader actually moves, a late image may not restore the
            # obsolete saved position. Track only real restoration calls.
            second_image = []
            page.route("**/quality-user-moved.png", lambda route: second_image.append(route))
            page.evaluate("""() => {
              const saved=historyAnchor();chat(saved);
              const main=document.querySelector('.conversation');
              window.qualityRestoreOriginal=historyRestoreAnchor;
              window.qualityAfterUser=false;window.qualityLateRestores=0;
              historyRestoreAnchor=(anchor)=>{if(qualityAfterUser)qualityLateRestores++;return qualityRestoreOriginal(anchor)};
              const image=new Image();image.id='qualityMovedImage';image.style.width='80px';
              main.querySelector('.chatMessage').append(image);image.src='/quality-user-moved.png';
            }""")
            page.locator('.conversation').hover()
            page.mouse.wheel(0, 350)
            page.evaluate("() => new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
            page.evaluate("qualityAfterUser=true")
            assert len(second_image)==1
            second_image.pop().fulfill(body=png.getvalue(),content_type='image/png')
            page.wait_for_function("document.querySelector('#qualityMovedImage').naturalHeight===800")
            page.evaluate("() => new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
            assert page.evaluate("qualityLateRestores") == 0
            page.evaluate("historyRestoreAnchor=qualityRestoreOriginal")
            page.unroute('**/quality-user-moved.png')
            results.append('A04 reverse case: real user wheel cancels stale image anchoring')

            # A19: use the visible shortcut, not only a direct function call.
            page.get_by_label("更多工具").click()
            page.get_by_role("button", name="最近一次有效作答", exact=True).click()
            detail = page.locator(".practiceDetail")
            detail.wait_for()
            assert "读数为十二" in detail.inner_text() and "请补充单位" in detail.inner_text()
            assert page.evaluate("conversationRecentAnswer().id") == answer
            page.screenshot(path=str(OUT/'recent-answer-390.png'),animations='disabled')
            page.get_by_label("关闭", exact=True).click()
            results.append("A19 visible recent-answer entry: actual exercise, learner answer and feedback")

            # A15: freeze a model result, switch thread, then release it.
            page.locator("#text").fill("等待晚到的合成答复")
            page.get_by_label("发送", exact=True).click()
            assert STARTED.wait(5)
            page.get_by_label("返回私教").click()
            page.locator(".thread .row").filter(has_text=other_name).click()
            page.locator("#text").fill("另一位私教未发送草稿")
            RELEASE.set()
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                if state()["history"][-1].get("reply")=="原私教的迟到合成结果": break
                time.sleep(.05)
            else: raise AssertionError("late reply did not finish in original thread")
            assert page.evaluate("cid") == other
            assert page.locator("#text").input_value()=="另一位私教未发送草稿"
            assert "原私教的迟到合成结果" not in page.locator(".conversation").inner_text()
            results.append("A15 late result remains in original coach without stealing current page/draft")

            # E05: rotate while a real selected file, quote and draft are present.
            page.locator("#text").fill("旋转后保留的多行草稿\n第二行")
            page.evaluate("attach([new File(['isolated file'], '旋转合成.txt',{type:'text/plain'})])")
            for size in ({"width":820,"height":390},{"width":390,"height":820}):
                page.set_viewport_size(size)
                assert page.locator("#text").input_value()=="旋转后保留的多行草稿\n第二行"
                assert page.locator('#attached').inner_text().find('旋转合成.txt')>=0
                assert page.evaluate("attachment.length===1 && attachment[0].name==='旋转合成.txt'")
            page.locator('.lessonBookmark').click()
            page.locator(".orbit.selected").wait_for()
            selected=page.evaluate("mapFocus")
            for size in ({"width":820,"height":390},{"width":390,"height":820}):
                page.set_viewport_size(size)
                assert page.evaluate("mapFocus") == selected
                page.screenshot(path=str(OUT/('map-landscape.png' if size['width']==820 else 'map-portrait.png')),animations='disabled')
            page.get_by_label("返回", exact=True).click()
            assert page.locator("#text").input_value()=="旋转后保留的多行草稿\n第二行"
            assert "旋转合成.txt" in page.locator("#attached").inner_text()
            results.append("E05 browser rotation: draft, chosen file and selected map node preserved")

            # E12: count live object URLs through ten real open/close cycles per type.
            page.evaluate("""() => {
              cfg.omni=true;
              window.qualityUrls=new Set();const create=URL.createObjectURL.bind(URL), revoke=URL.revokeObjectURL.bind(URL);
              URL.createObjectURL=x=>{const u=create(x);qualityUrls.add(u);return u};
              URL.revokeObjectURL=u=>{qualityUrls.delete(u);return revoke(u)};
            }""")
            wav=io.BytesIO()
            with wave.open(wav,'wb') as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b'\0\0'*800)
            with tempfile.TemporaryDirectory(prefix='atlas-silent-video-') as folder:
                video=Path(folder)/'silent.mp4'
                subprocess.run(['ffmpeg','-y','-loglevel','error','-f','lavfi','-i',
                                'color=c=white:s=16x16:d=0.2','-an','-c:v','libx264','-pix_fmt','yuv420p',str(video)],check=True)
                video_bytes=video.read_bytes()
            previews=[('白色图片.png','image/png',png.getvalue()),('静音.wav','audio/wav',wav.getvalue()),('合成.mp4','video/mp4',video_bytes)]
            for filename,mime,data in previews:
                page.evaluate("""({name,mime,data})=>{attachment=[];attach([new File([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],name,{type:mime})])}""",
                              dict(name=filename,mime=mime,data=base64.b64encode(data).decode()))
                page.wait_for_function("qualityUrls.size===0")
                for _ in range(10):
                    page.locator('#attached .upload > button').first.click()
                    page.locator('.filePreview').wait_for()
                    page.get_by_label('关闭',exact=True).click()
                    page.wait_for_function("qualityUrls.size===0 && !document.querySelector('.filePreview')")
                    assert page.locator('.sheet audio,.sheet video,.sheet img').count()==0
            # HTML sandboxed artifact uses a real page, then its own back control.
            page.evaluate("s.history.push({id:'quality-artifact',reply:'合成作品',artifact:{kind:'html',title:'隔离HTML预览',content:'<h1>合成页面</h1><script>window.leaked=true</script>'}});chat()")
            for _ in range(10):
                page.get_by_role('button',name='隔离HTML预览',exact=False).click()
                frame=page.locator('iframe[title="学习作品"]');frame.wait_for()
                assert frame.get_attribute('sandbox') == ''
                page.get_by_label('返回',exact=True).click()
                page.locator('.conversation').wait_for()
                assert page.locator('iframe').count()==0
            results.append("E12 ten image/audio/video/HTML preview cycles: no retained URLs or connected preview nodes")

            # E10: a previous same-origin document cannot restore an authenticated page.
            page.goto(base+'/?quality-back=1')
            page.locator('.inbox').wait_for()
            page.get_by_role('button',name='我的',exact=True).click()
            page.get_by_role('button',name='退出登录',exact=True).click()
            page.locator('.login').wait_for()
            assert page.evaluate("!localStorage.atlasToken && !token && !account && !s")
            page.go_back()
            page.locator('.login').wait_for()
            assert page.locator('.conversation,.inbox,.atlasMap').count()==0
            assert page.evaluate("!localStorage.atlasToken && !token && !account && !s")
            results.append("E10 logout then browser back: no old account page or authenticated state")
            assert not errors,errors
            (OUT/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
            print('\n'.join('PASS '+x for x in results))
        except Exception:
            page.screenshot(path=str(OUT/'failure.png'),animations='disabled')
            print('COMPLETED',json.dumps(results,ensure_ascii=False))
            raise
        finally:
            RELEASE.set()
            context.close()


if __name__=='__main__':
    model.decide=scripted
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        os.environ['ATLAS_DB']=str(Path(folder)/'quality.db')
        sock.bind(('127.0.0.1',0))
        server=uvicorn.Server(uvicorn.Config(app,log_level='error'))
        worker=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True);worker.start()
        while not server.started:
            assert worker.is_alive();time.sleep(.02)
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(channel='chrome',args=['--mute-audio'])
                try:run(browser,'http://127.0.0.1:'+str(sock.getsockname()[1]))
                finally:browser.close()
        finally:
            RELEASE.set();server.should_exit=True;worker.join(timeout=5)
