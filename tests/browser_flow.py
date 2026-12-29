"""Exercise the real client + SQLite on a temporary loopback port with scripted decisions."""

import os
import socket
import tempfile
import threading
import time
import uvicorn
from playwright.sync_api import sync_playwright
from atlas.web import app
from atlas import model, portraits, appointments
from atlas.api import db
from atlas.domain import Decision


def decide(state, t, profile, attachment):
    rehearsal = (state["exercise"] or {}).get("rehearsal")
    if t.command == "hint":
        if rehearsal:
            clue = (
                "放慢到 60 BPM，先只练这两个和弦。右手保持匀速。"
                if t.hint_level == 2
                else "回听换弦前的一拍，留意右手有没有停下来。"
            )
        else:
            clue = (
                "先说出那个人当时在做什么，再补一个看得见的卡点。"
                if t.hint_level == 2
                else "试着像回放视频一样，描述他停下来的那一秒。"
            )
        return Decision(action="teach", reply=clue), []
    if t.command == "submit" and rehearsal:
        passed = "连续" in t.text
        reason = "两次换弦都跟上了拍子。" if passed else "第二次换弦时停了一拍。"
        return Decision(
            action="review",
            reply=reason,
            outcome="pass" if passed else "retry",
            marks=[
                {
                    "criterion": i,
                    "result": "met" if passed else "partial",
                    "reason": reason,
                }
                for i, _ in enumerate(state["exercise"]["criteria"])
            ],
        ), []
    if t.command == "interview":
        return Decision(
            action="assess",
            reply="先讲清一个真实场景。",
            exercise=dict(
                title="路演第一分钟",
                kind="dialogue",
                prompt="谁会用你的产品？他遇到的麻烦是什么？",
                criteria=["具体人群", "可观察的困难"],
                criterion_ids=[None, "observable_difficulty"]
                if state.get("guide") == "pitch" and state["current"] == "pitch_1"
                else None,
            ),
        ), []
    if (state["exercise"] or {}).get("kind") == "dialogue" and t.command == "submit":
        if not t.wrap:
            assert "大家" in t.text
            d = Decision(
                action="teach",
                reply="你说的范围很大，我还想知道一个人用它时的具体场景。",
                adjustment=dict(
                    strategy="clarify", why="使用者不明确", next_step="缩小范围"
                ),
            )
            d._follow = dict(
                anchor="大家都能用", question="想想昨天，你亲眼看到谁在哪一步停住了？"
            )
            return d, []
        return Decision(
            action="review",
            outcome="retry",
            reply="已经有了明确的人群。再把「不方便」换成看得见的动作。",
            adjustment=dict(
                strategy="scaffold",
                why="缺少可观察的事实。",
                next_step="像拍视频一样，写下他停住的那一秒。",
                supplement=dict(
                    title="分清事实与感受",
                    lesson=dict(
                        objective="描述一个能被镜头拍到的动作",
                        steps=["试着去掉形容词"],
                        criteria=["能直接观察"],
                        minutes=3,
                    ),
                ),
            ),
            marks=[
                dict(criterion=0, result="met", reason="明确了刚练琴的新手"),
                dict(criterion=1, result="missing", reason="还不知道他哪里不方便"),
            ],
        ), []
    if t.extend_route:
        plan = state["plan"]
        return Decision(
            action="revise",
            reply="试一次陌生问题。",
            plan=dict(
                goal=plan["goal"],
                stage="陌生问题",
                nodes=[
                    *plan["nodes"],
                    dict(
                        id="new",
                        title="回应新问题",
                        requires=["pitch_3"],
                        lesson=dict(
                            objective="回应一个未做准备的问题",
                            steps=["先听再回答"],
                            criteria=["正面回应"],
                        ),
                    ),
                ],
            ),
        ), []
    if state.get("guide") == "pitch":
        if "提醒我复习" in t.text:
            return Decision(
                action="teach",
                reply="每周一三五晚八点，确认一下时间。",
                routine=dict(days=[1, 3, 5], clock="20:00", minutes=20),
            ), []
        if t.command == "submit":
            assert t.responses == ["刚学琴的新手", "关掉视频就接不上下一小节。"]
            return Decision(
                action="review",
                reply="这次说清了谁在哪一步遇到麻烦。",
                adjustment=dict(
                    strategy="transfer",
                    why="能描述问题了",
                    next_step="换一个使用场景",
                    revisit="换成一位刚开始学摄影的学生，你会怎么讲他遇到的困难？",
                ),
                outcome="pass",
                marks=[
                    dict(criterion=0, result="met", reason="限定了初学者"),
                    dict(criterion=1, result="met", reason="描述了关掉视频后的表现"),
                ],
            ), []
        assert "逐题挑战" in t.text
        return Decision(
            action="assess",
            reply="我们来模拟一次答辩。",
            exercise=dict(
                kind="scenario",
                title="评委席上的两次追问",
                prompt="你只有一分钟介绍练琴助手。评委想知道你的项目解决了谁的真实困难。",
                items=["你最想服务哪一类人？", "他们在哪个瞬间需要帮助？"],
                criteria=["说出具体人群", "描述看得见的困难"],
                criterion_ids=[None, "observable_difficulty"]
                if state["current"] == "pitch_1"
                else None,
            ),
        ), []
    if t.resource_node:
        assert t.search and t.resource_node in state["scopes"] and not t.topic_node
        return Decision(action="teach", reply="先慢速练第四拍[1]"), [
            dict(url="https://example.org", title="慢速跟拍", summary="从第四拍开始")
        ]
    if not state["plan"]:
        if not state["history"]:
            return Decision(action="ask", reply="你上次卡在哪里？"), []
        assert t.quote_id == state["history"][0]["id"]
        return Decision(
            action="create",
            reply="开始看数据。",
            name="小析",
            plan=dict(
                goal="独立分析销售报表",
                stage="检查表结构",
                nodes=[
                    dict(id="a", title="加载表格"),
                    dict(id="b", title="绘制图表", requires=["a"]),
                ],
            ),
        ), []
    if t.command == "submit":
        raise AssertionError("客观题提交不应调用模型")
    return Decision(
        action="assess",
        reply="把步骤排好。",
        exercise=dict(
            kind="order",
            title="读表",
            prompt="先做哪一步？",
            items=["查看行数", "打开表格"],
            criteria=["先打开"],
            answer_key=[1, 0],
        ),
        artifact=dict(
            kind="html",
            title="翻卡",
            content="<details><summary>为什么？</summary>读入后才能统计。</details><script>parent.alert(1)</script>",
        ),
    ), []


def run(page):
    def snap(name):
        if path := os.getenv("ATLAS_TEST_SHOTS"):
            page.screenshot(path=path + "/" + name + ".png")

    def changed_preference_response(route):
        response = route.fetch()
        payload = response.json()
        payload["profile"]["preference"] = "后台已更新全局偏好"
        route.fulfill(response=response, json=payload)

    errors = []
    coach_creates = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda request: coach_creates.append(request.url)
            if request.method == "POST" and request.url.endswith("/api/coaches") else None)
    page.set_default_timeout(6000)

    def hit(text):
        page.get_by_text(text, exact=True).first.click()

    def label(text):
        page.get_by_label(text, exact=True).first.click()

    def chat_tools(section):
        label("更多工具")
        page.locator(".sheet").get_by_text(section, exact=True).click()

    def latest_practice():
        label("练习记录")
        page.locator(".practiceRecordRow").first.click()
        page.locator(".practiceDetail").wait_for()

    def send(txt):
        page.get_by_label("消息", exact=True).fill(txt)
        label("发送")
        page.locator(".wait").wait_for(state="detached")

    page.locator(".welcome .portraitCrop img").wait_for()
    page.wait_for_function("document.querySelector('.welcome h1 img')?.naturalWidth > 0")
    assert page.locator(".portraitCrop img").evaluate(
        """async img => {
          await img.decode();
          const box = img.parentElement.getBoundingClientRect();
          const photo = img.getBoundingClientRect();
          return photo.left <= box.left && photo.right >= box.right &&
            photo.top <= box.top && photo.bottom >= box.bottom;
        }"""
    )
    snap("signin")
    hit("第一次来，创建账号")
    page.locator("input[name=name]").fill("测试用户")
    page.locator("input[name=password]").fill("only-for-test")
    hit("注册并进入")
    page.locator(".emptyInbox").wait_for()
    assert page.locator(".emptyInbox button").count() == 2
    assert page.get_by_label("创建我的第一位私教", exact=True).count() == 1
    assert page.get_by_role("button", name="选择已有场景", exact=True).count() == 1
    snap("first")
    hit("成长")
    page.locator("#agenda").get_by_text("创建第一位私教", exact=True).wait_for()
    assert page.locator(".agendaBasis").count() == 0
    hit("私教")
    label("创建我的第一位私教")
    page.locator(".newIntro").wait_for()
    snap("chatstart")
    field = page.get_by_label("消息", exact=True)
    assert page.locator(".chatComposer").get_by_role("button", name="联网").count() == 0
    chat_tools("对话设置")
    assert page.get_by_text("联网", exact=True).get_attribute("aria-pressed") == "true"
    label("关闭")
    field.focus()
    composing = "我想练习数据分析"
    ime = page.context.new_cdp_session(page)
    ime.send(
        "Input.imeSetComposition",
        dict(text=composing, selectionStart=0, selectionEnd=len(composing)),
    )
    assert field.input_value() == composing
    field.dispatch_event("keydown", dict(key="Enter", ctrlKey=True, isComposing=True))
    assert page.locator(".mine").count() == 0
    ime.send("Input.insertText", dict(text=composing))
    text = composing + "，金额是￥１２３．５０。\n《账本》𠮷🎵 <b>原文</b>"
    field.fill(text)
    page.reload()
    page.locator(".row").first.click()
    assert field.input_value() == text
    field.press("Control+Enter")
    page.locator(".wait").wait_for(state="detached")
    assert page.locator(".mine").first.text_content() == text
    assert not page.locator(".mine b").count()
    thread = page.locator(".conversation")
    assert (
        thread.locator(".fromLearner").first.get_attribute("aria-label") == "测试用户"
    )
    assert thread.locator(".fromCoach").first.get_attribute("aria-label")
    assert thread.locator(".messageSender:visible").count() >= 2
    assert thread.get_by_role("button", name="消息操作").first.is_visible()
    thread.get_by_role("button", name="消息操作").first.click()
    assert page.get_by_role("button", name="复制", exact=True).is_visible()
    label("关闭")
    for width in (320, 390, 432):
        page.set_viewport_size({"width": width, "height": 820})
        assert thread.evaluate("""thread => {
            const groups = [...thread.querySelectorAll('.chatMessage')];
            const bar = document.querySelector('.chatTop');
            const form = document.querySelector('.chatComposer');
            return [thread,bar,form].every(el=>el.scrollWidth<=el.clientWidth) &&
              groups.every(group => {
                const row = group.getBoundingClientRect();
                const body = group.querySelector('.messageBody').getBoundingClientRect();
                return group.classList.contains('fromLearner')
                  ? Math.abs(row.right - body.right) < 1
                  : Math.abs(row.left - body.left) < 1;
            });
        }"""), width
    label("私教记忆")
    page.get_by_role("button", name="学习偏好", exact=True).click()
    page.locator("#editGlobalPref").wait_for()
    preference_view = page.locator(".sheet")
    assert "全局偏好" in preference_view.inner_text()
    assert "的偏好" in preference_view.inner_text()
    page.locator("#editGlobalPref").click()
    preference = page.locator("#globalPrefForm textarea")
    preference.fill("先展示实际依据，再解释下一步")
    page.route("**/api/preferences", lambda route: route.fulfill(
        status=502, json={"detail": "合成保存失败"}), times=1)
    page.locator("#globalPrefForm button").click()
    page.locator("#globalPrefForm [role=alert]").wait_for()
    assert preference.input_value() == "先展示实际依据，再解释下一步"
    page.unroute("**/api/preferences")
    page.route("**/api/coaches", changed_preference_response, times=1)
    page.locator("#globalPrefForm button").click()
    page.wait_for_function("document.querySelector('#globalPrefForm [role=alert]').textContent.includes('全局偏好已变化')")
    assert "全局偏好已变化" in page.locator("#globalPrefForm [role=alert]").inner_text()
    assert preference.input_value() == "先展示实际依据，再解释下一步"
    page.unroute("**/api/coaches")
    page.locator("#globalPrefForm button").click()
    preference_view.get_by_text("先展示实际依据，再解释下一步", exact=True).wait_for()
    label("关闭")
    page.set_viewport_size({"width": 390, "height": 820})
    snap("chat-layout")
    hit("你上次卡在哪里？")
    page.locator(".conversation .response .reply").first.click(button="right")
    snap("message-menu")
    # Closing the disposable message menu must also stop its speech playback.
    import io
    import wave

    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(b"\x00\x00" * 80000)
    page.route(
        "**/speech/**",
        lambda route: route.fulfill(body=audio.getvalue(), content_type="audio/wav"),
    )
    hit("朗读")
    page.wait_for_function("player && !player.paused")
    label("关闭")
    page.wait_for_function("player === null")
    assert "play()" not in page.locator("#notice").inner_text()
    page.locator(".fromCoach .messageMore").last.click()
    assert page.get_by_text("朗读", exact=True).is_visible()
    hit("引用")
    assert page.locator("#quoted").inner_text() == "你上次卡在哪里？"
    send("读取销售表")
    assert page.locator("blockquote").first.inner_text() == "你上次卡在哪里？"
    field.fill("保留尚未发送的草稿")
    chat_tools("对话设置")
    hit("联网")
    assert page.get_by_text("联网", exact=True).get_attribute("aria-pressed") == "false"
    hit("联网")
    label("关闭")
    assert field.input_value() == "保留尚未发送的草稿"
    label("更多工具")
    assert not page.get_by_text("联网", exact=True).is_visible()
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 700})
        assert page.locator(".chatMenu").evaluate(
            "el => el.scrollWidth <= el.clientWidth"
        )
    page.set_viewport_size({"width": 390, "height": 820})
    snap("chat-tools")
    label("关闭")
    assert field.input_value() == "保留尚未发送的草稿"
    field.fill("")
    label("练习记录")
    page.get_by_text("暂无练习记录", exact=True).wait_for()
    label("关闭")
    hit("查看知识地图")
    assert (
        page.locator(".orbit.future").first.get_attribute("aria-label")
        == "绘制图表，待解锁"
    )
    page.locator(".orbit.future").first.click()
    assert page.locator(".dockTitle h3").inner_text() == "绘制图表"
    assert page.locator(".orbit.selected").get_attribute("aria-pressed") == "true"
    hit("查看详情")
    hit("其他操作")
    hit("就此节点问私教")
    assert field.input_value() == "帮我讲讲「绘制图表」"
    field.fill("")
    page.locator(".stage").click()
    hit("看全图")
    label("放大")
    label("缩小")
    hit("学习路线")
    label("返回")
    send("给我一个排序挑战和一张翻卡")
    page.locator(".file").first.click()
    frame = page.frame_locator("iframe")
    frame.locator("summary").click()
    assert frame.locator("script").count() == 0
    label("返回")
    page.locator(".conversation").wait_for()
    for order in [(0, 1), (1, 0)]:
        hit("进入挑战")
        assert "先打开" not in page.locator("body").inner_text()
        for i in order:
            page.locator("#options button").nth(i).click()
        if order == (0, 1):
            page.locator("#answer").fill("先数一遍")
            page.reload()
            page.locator(".row").first.click()
            hit("进入挑战")
            assert page.locator("#answer").input_value() == "先数一遍"
            assert page.locator("#options .selected").count() == 2
            choices = page.locator("#options .choice")
            choices.first.press("ArrowDown")
            assert page.evaluate("attempt.picks") == [1, 0]
            assert choices.last.get_attribute("data-item") == "0"
            choices.last.press("ArrowUp")
            assert page.evaluate("attempt.picks") == [0, 1]
            page.locator("#answer").fill("")
        hit("提交给私教")
        page.locator(".wait").wait_for(state="detached")
    latest_practice()
    hit("本关通过")
    label("关闭")
    assert "绘制图表" in page.locator(".stage").get_attribute("aria-label")
    page.emulate_media(reduced_motion="no-preference")
    page.locator(".stage").click()
    page.locator(".graph").wait_for()
    page.locator(".unlockSpark animateMotion").wait_for(state="attached")
    assert page.locator(".unlockSpark animateMotion").count() == 1
    hit("看全图")
    assert page.locator(".unlockSpark").count() == 0
    page.emulate_media(reduced_motion="reduce")
    page.reload()
    page.locator(".graph").wait_for()
    assert page.locator(".unlockSpark").count() == 0
    label("返回")
    page.locator(".row").first.click()
    latest_practice()
    hit("本关通过")
    label("关闭")
    assert page.locator(".mine").first.text_content() == text
    assert page.locator("blockquote").first.inner_text() == "你上次卡在哪里？"
    for width in (320, 360, 412):
        page.set_viewport_size({"width": width, "height": 700})
        assert page.evaluate(
            "document.querySelector('.promptBox').scrollWidth<=document.querySelector('.promptBox').clientWidth"
        )
        page.locator(".stage").click()
        assert page.evaluate(
            "document.querySelector('main').scrollWidth<=document.querySelector('main').clientWidth"
        )
        label("返回")
    page.set_viewport_size({"width": 390, "height": 820})
    page.get_by_label("消息操作", exact=True).last.click()
    hit("收藏")
    page.locator('.chatMenu button[aria-pressed="true"]').get_by_text(
        "取消收藏"
    ).wait_for()
    label("关闭")
    label("返回私教")
    hit("成长")
    page.locator(".week").wait_for()
    assert page.locator(".dates .active").count() == 1
    assert page.locator(".pathRow").count() == 1
    page.locator(".agendaItem").first.wait_for()
    hit("5 分钟")
    page.locator(".agendaItem").first.wait_for()
    snap("growth")
    page.locator("h2 button").filter(has_text="日程").click()
    page.locator(".reviewDay").wait_for()
    label("关闭")
    page.locator(".compareLine").first.click()
    hit("首次作答")
    assert page.locator(".comparisons article").count() == 2
    assert "顺序正确" in page.locator(".compareSummary").inner_text()
    snap("compare")
    label("返回")
    page.locator(".shortcuts").wait_for()
    page.locator(".shortcuts button").last.click()
    page.locator(".entryRow").first.click()
    page.locator(".journalPost").wait_for()
    label("返回")
    page.locator(".archive").wait_for()
    label("返回")
    hit("我的")
    page.locator(".prefNote").click()
    page.locator(".daysInput label").nth(2).click()
    page.locator("#pref").fill("先示范，再让我自己练。每次只练一个动作。")
    hit("保存")
    page.locator(".sheet").wait_for(state="detached")
    assert page.locator("[data-weekly]").inner_text() == "3 天"
    page.locator(".prefNote").click()
    assert page.locator("#pref").input_value() == "先示范，再让我自己练。每次只练一个动作。"
    page.locator(".sheet .ic").first.click()
    assert "先示范" not in page.locator(".prefNote").inner_text()
    snap("profile")
    hit("私教来信")
    page.locator(".coachPick").first.click()
    page.locator("#setRoutine input[type=time]").fill("20:15")
    snap("routine")
    hit("确认约定")
    page.locator(".sheet").wait_for(state="detached")
    with db() as con:
        due = con.execute("SELECT due FROM appointments").fetchone()[0]
        appointments.deliver(con, due + 7 * 86400)
    hit("私教")
    page.locator(".thread.unread").wait_for()
    snap("unread")
    page.locator(".thread.unread .row").click()
    page.locator(
        '.letter .letterMain[onclick="beginLetter(this.dataset.id)"]'
    ).wait_for()
    snap("letter")
    label("私教记忆")
    hit("学习记忆")
    page.locator("#stay textarea").fill("周末可以用电脑，平时只带手机。")
    hit("记住")
    page.locator(".sheet").wait_for(state="detached")
    label("私教记忆")
    hit("学习记忆")
    recall_text = "周末可以用电脑，平时只带手机。"
    assert page.locator("#stay textarea").input_value() == recall_text
    page.locator("#stay textarea").fill("网络失败时保留的编辑草稿")
    page.route("**/remember", lambda route: route.fulfill(status=502, json={
        "detail": "合成网络失败"
    }), times=1)
    hit("记住")
    page.locator("#recallError").wait_for()
    assert "合成网络失败" in page.locator("#recallError").inner_text()
    assert page.locator("#stay textarea").input_value() == "网络失败时保留的编辑草稿"
    page.unroute("**/remember")
    page.locator("#stay textarea").fill("冲突时保留的编辑草稿")
    page.route("**/remember", lambda route: route.fulfill(status=409, json={
        "detail": {"message": "合成版本冲突", "code": "revision_conflict"}
    }), times=1)
    hit("记住")
    page.locator("#recallError").wait_for()
    assert "合成版本冲突" in page.locator("#recallError").inner_text()
    assert page.locator("#recallError button").get_by_text("重新读取当前内容").is_visible()
    assert page.locator("#stay textarea").input_value() == "冲突时保留的编辑草稿"
    page.unroute("**/remember")
    page.locator("#stay textarea").fill(recall_text)
    page.locator("#notice").wait_for(state="hidden")
    snap("memory")
    hit("忘掉这段")
    hit("取消")
    assert "只带手机" in page.locator("#stay textarea").input_value()
    hit("忘掉这段")
    hit("确认清除")
    page.locator(".sheet").wait_for(state="detached")
    label("私教记忆")
    hit("学习记忆")
    assert page.locator("#stay textarea").input_value() == ""
    label("关闭")
    label("私教记忆")
    hit("私教来信")
    hit("停止来信")
    page.locator(".sheet").wait_for(state="detached")
    label("返回私教")
    page.locator(".row").first.wait_for()
    assert page.locator(".thread.unread").count() == 0
    hit("我的")
    page.locator(".identity").wait_for()
    page.reload()
    hit("我的")
    page.get_by_text("3 天", exact=True).wait_for()
    for width in (320, 360, 412):
        page.set_viewport_size({"width": width, "height": 700})
        for tab, selector in [
            ("成长", ".week"),
            ("我的", ".identity"),
            ("私教", ".row"),
        ]:
            page.locator("nav").get_by_text(tab, exact=True).click()
            page.locator(selector).first.wait_for()
            assert page.evaluate(
                "document.querySelector('main').scrollWidth<=document.querySelector('main').clientWidth"
            )
    page.set_viewport_size({"width": 390, "height": 820})
    label("管理私教")
    hit("置顶私教")
    page.locator(".fixedThread").wait_for()
    snap("pinned")
    hit("成长")
    page.locator(".repeatRow").first.click()
    hit("进入挑战")
    hit("复习 · 加载表格")
    for i in (1, 0):
        page.locator("#options button").nth(i).click()
    hit("提交给私教")
    latest_practice()
    hit("复习通过")
    label("关闭")
    assert "绘制图表" in page.locator(".stage").get_attribute("aria-label")
    label("更多工具")
    snap("tools")
    with page.expect_file_chooser() as chooser:
        hit("文件")
    assert chooser.value.is_multiple()
    chooser.value.set_files(
        [
            dict(name="上周账本.csv", mimeType="text/csv", buffer="周一,123".encode()),
            dict(
                name="本周账本.csv",
                mimeType="text/csv",
                buffer="周一,321".encode("gb18030"),
            ),
            dict(name="草稿.txt", mimeType="text/plain", buffer=b"text"),
        ]
    )
    page.locator(".upload").filter(has_text="草稿.txt").locator('button[aria-label^="移除 "]').click()
    page.locator(".upload button:first-child").nth(1).click()
    hit("周一,321")
    label("关闭")
    field.fill("比较一下两周的变化")
    snap("uploads")
    page.route(
        "**/turn",
        lambda route: route.fulfill(status=502, json={"detail": "模拟失败"}),
        times=1,
    )
    label("发送")
    hit("模拟失败")
    assert field.input_value() == "比较一下两周的变化"
    assert page.locator(".upload").count() == 2
    label("发送")
    page.locator(".original").nth(1).click()
    hit("周一,321")
    hit("再次附上")
    assert page.locator(".upload").count() == 1
    page.locator(".upload").filter(has_text="本周账本.csv").locator('button[aria-label^="移除 "]').click()
    assert page.locator(".upload").count() == 0
    label("私教记忆")
    hit("删除私教")
    hit("移至最近删除")
    hit("我的")
    hit("最近删除")
    page.locator(".deletedRow").wait_for()
    snap("recycle")
    hit("恢复")
    hit("暂无已删除的私教")
    label("关闭")
    page.locator("nav").get_by_text("私教", exact=True).click()
    label("管理私教")
    hit("删除私教")
    hit("移至最近删除")
    hit("我的")
    hit("最近删除")
    hit("彻底删除")
    hit("确认彻底删除")
    hit("暂无已删除的私教")
    label("关闭")
    hit("广场")
    page.locator(".guideTile").first.wait_for()
    assert page.locator(".guideTile").count() == 6
    snap("square")
    hit("兴趣")
    assert page.locator(".guideTile").count() == 2
    label("喜欢小禾")
    label_ready = page.get_by_label("取消喜欢小禾", exact=True)
    label_ready.wait_for()
    hit("喜欢")
    assert page.locator(".guideTile").count() == 1
    page.get_by_label("搜索广场", exact=True).fill("答辩")
    hit("还没有合适的教练")
    page.get_by_label("搜索广场", exact=True).fill("")
    page.locator(".guideTasks summary").click()
    hit("尤克里里")
    assert page.locator(".guideTile").count() == 1
    page.locator(".guideTile .tileBody").first.click()
    page.locator(".guidePage").wait_for()
    style = page.locator(".guidePage .moreInfo").first
    assert not style.locator("p").is_visible()
    style.locator("summary").focus()
    page.keyboard.press("Enter")
    assert style.locator("p").is_visible()
    assert style.locator("p").evaluate("e=>parseFloat(getComputedStyle(e).fontSize)>=16")
    snap("guide-expanded")
    style.locator("summary").click()
    snap("mentor")
    hit("试练一道")
    hit("加速多弹几遍")
    page.locator(".correct").wait_for()
    snap("sample")
    page.locator(".panel .primary").click()
    page.locator(".guideQuestion").wait_for()
    assert "加速多弹几遍" in field.input_value()
    field.fill("")
    field.blur()
    snap("welcome")
    hit("开始第一练")
    hit("步骤与达标条件")
    page.get_by_text("达标标准", exact=True).wait_for()
    snap("lesson")
    label("关闭")
    hit("查看知识地图")
    page.locator(".mapMore").wait_for()
    snap("lessonmap")
    page.locator(".orbit.future").first.click()
    page.locator(".mapMore").click()
    hit("步骤与达标条件")
    page.locator(".nodeDetailBody").get_by_text("示范", exact=True).wait_for()
    snap("second")
    hit("其他操作")
    page.locator(".chordLink").click()
    hit("45 BPM")
    hit("开始跟拍")
    page.locator(".chordCards .now").first.wait_for(timeout=9000)
    snap("chords")
    hit("停止跟拍")
    label("关闭")
    page.locator(".mapMore").click()
    hit("资料与笔记")
    hit("写笔记")
    note = "右手不停，先慢练 🎵 <b>第一拍</b>"
    page.locator("#noteField").fill(note)
    hit("保存笔记")
    hit("资料与笔记")
    page.locator(".myNote").click()
    assert page.locator("#noteField").input_value() == note
    hit("取消")
    hit("资料与笔记")
    page.locator("#notice").wait_for(state="hidden")
    page.locator(".myNote").evaluate("el=>el.scrollIntoView({block:'center'})")
    snap("notes")
    hit("其他操作")
    hit("训练室")
    hit("节拍器")
    hit("3 拍")
    label("加速")
    assert page.locator("#speed").inner_text() == "61"
    page.get_by_text("开始跟拍", exact=True).click()
    page.locator(".beatDots .pulse").wait_for()
    assert page.locator(".beatDots .pulse").evaluate(
        "el => getComputedStyle(el).transform"
    ) == "none"
    snap("beat")
    hit("停止跟拍")
    label("关闭")
    label("返回")
    hit("查看最新私教")
    page.locator(".mapSourceNotice").wait_for(state="detached")
    label("私教记忆")
    hit("更换头像")
    snap("portraits")
    page.locator("#artIdea").fill("一位机灵的森林精灵")
    hit("让私教设计头像")
    page.locator(".paintWait").wait_for()
    hit("取消预览并重新选择")
    label("关闭")
    page.reload()
    page.locator(".row").filter(has_text="小禾").first.click()
    label("私教记忆")
    hit("更换头像")
    portrait_release.set()
    page.locator("#savePicture").wait_for()
    snap("preview")
    hit("使用新头像")
    page.locator("header .generated").wait_for()
    label("私教记忆")
    hit("更换头像")
    label("头像 8")
    page.locator(".sheet").wait_for(state="detached")
    label("返回私教")
    hit("专注计时")
    hit("1 分钟")
    hit("开始计时")
    hit("暂停")
    hit("重置")
    assert page.locator("#elapsed").inner_text() == "01:00"
    label("关闭")
    hit("翻卡复习")
    page.locator(".sheet .choice").first.click()
    hit("翻看示范")
    hit("下一张")
    snap("flashcard")
    label("关闭")
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 710})
        page.locator("nav").get_by_text("广场", exact=True).click()
        page.locator(".guideTile").first.wait_for()
        assert page.evaluate(
            "document.querySelector('main').scrollWidth<=document.querySelector('main').clientWidth"
        )
        page.locator(".guideTasks summary").click()
        hit("尤克里里")
        page.locator(".guideTile .tileBody").first.click()
        page.locator("footer").get_by_text("继续学习", exact=True).click()
        page.locator(".guideIntro").wait_for()
        label("返回私教")
        page.locator(".row").first.wait_for()
        assert page.locator(".thread").count() == 1
    page.locator(".thread").first.click()
    label("私教记忆")
    hit("我的笔记")
    page.locator(".bookList .myNote").click()
    page.locator(".nodeReadings summary").first.click()
    hit("查找更多资料")
    page.locator("#text").wait_for()
    assert "学习资料" in page.locator("#text").input_value()
    label("发送")
    page.locator(".wait").wait_for(state="detached")
    page.locator(".response").first.wait_for()
    label("私教记忆")
    hit("我的笔记")
    page.locator(".bookList .myNote").click()
    hit("资料与笔记")
    hit("学习资料 · 1")
    page.locator(".nodeDetailBody .nodePast").get_by_role("button", name="慢速跟拍", exact=True).click()
    page.locator(".refList a.highlight").wait_for()
    label("关闭")
    page.set_viewport_size({"width": 390, "height": 820})
    label("返回私教")
    page.locator("nav").get_by_text("广场", exact=True).click()
    page.locator(".guideTile").get_by_text("项目答辩", exact=True).click()
    creates_before_join = len(coach_creates)
    page.locator(".actionFoot .primary").dblclick()
    page.locator(".guideIntro").wait_for()
    page.wait_for_timeout(120)
    assert len(coach_creates) == creates_before_join + 1, coach_creates[creates_before_join:]
    hit("临场对练")
    page.locator(".livePaper").wait_for()
    snap("opening")
    page.locator("#answer").fill("我们的产品大家都能用。")
    hit("回答")
    page.locator(".replyLead").wait_for()
    assert page.locator(".replyLead q").inner_text() == "大家都能用"
    page.locator("#answer").fill("刚练琴的新手用着不方便。")
    page.reload()
    page.locator(".row").filter(has_text="言澈").first.click()
    page.locator(".continueLive").click()
    assert page.locator("#answer").input_value() == "刚练琴的新手用着不方便。"
    snap("follow")
    hit("给我提示")
    page.locator(".clueText").wait_for()
    assert (
        page.locator("#helped").is_disabled() and page.locator("#helped").is_checked()
    )
    assert page.locator("#answer").input_value() == "刚练琴的新手用着不方便。"
    snap("hint")
    hit("再提示一点")
    page.get_by_text("具体做法", exact=True).wait_for()
    assert page.locator(".clueText").count() == 2
    assert page.locator("#answer").input_value() == "刚练琴的新手用着不方便。"
    snap("hint-two")
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 740})
        assert page.locator(".livePage").evaluate("x=>x.scrollWidth<=x.clientWidth")
    page.set_viewport_size({"width": 390, "height": 820})
    label("回看")
    page.locator(".roundLog").wait_for()
    label("关闭")
    hit("答完这问就点评")
    latest_practice()
    page.locator(".coachMove button").wait_for()
    snap("adapt")
    hit("回看整轮问答")
    assert page.locator(".roundLog li").count() == 2
    assert page.locator(".roundLog .replayHint").count() == 2
    snap("replay")
    label("关闭")
    latest_practice()
    page.locator(".coachMove button").click()
    hit("步骤与达标条件")
    page.get_by_text("达标标准", exact=True).wait_for()
    label("关闭")
    chat_tools("对话设置")
    hit("撤销路线调整")
    page.locator('.stage[aria-label*="一句话说清痛点"]').wait_for()
    chat_tools("更多练法")
    hit("逐题挑战")
    hit("进入挑战")
    field = page.locator("#answer")
    hit("揭开下一问")
    assert page.locator(".caseNumber").inner_text().startswith("第 1 问")
    field.fill("刚学琴的新手")
    hit("揭开下一问")
    field.fill("关掉视频就接不上下一小节。")
    hit("上一问")
    assert field.input_value() == "刚学琴的新手"
    hit("揭开下一问")
    assert field.input_value() == "关掉视频就接不上下一小节。"
    page.locator("#notice").wait_for(state="hidden")
    page.reload()
    page.locator(".row").filter(has_text="言澈").first.click()
    hit("进入挑战")
    assert field.input_value() == "关掉视频就接不上下一小节。"
    assert page.locator(".caseNumber").inner_text().startswith("第 2 问")
    snap("scenario")
    hit("提交全部回答")
    latest_practice()
    page.locator(".practiceDetail .rubric").wait_for()
    assert page.locator(".practiceDetail .rubric .met").count() == 2
    hit("本关通过")
    snap("feedback")
    label("关闭")
    for _ in range(2):
        chat_tools("更多练法")
        page.locator(".sheet").get_by_text("逐题挑战", exact=True).click()
        hit("进入挑战")
        field.fill("刚学琴的新手")
        hit("揭开下一问")
        field.fill("关掉视频就接不上下一小节。")
        hit("提交全部回答")
        page.locator("#answer").wait_for(state="detached")
    page.locator(".stageEnd").wait_for()
    snap("graduation")
    hit("拓展下一阶段")
    page.locator('.stage[aria-label*="回应新问题"]').wait_for()
    chat_tools("对话设置")
    hit("撤销路线调整")
    page.locator(".stageEnd").wait_for()
    chat_tools("更多练法")
    hit("一分钟答辩")
    hit("开始计时")
    hit("暂停")
    hit("换一题")
    page.locator(".talkLab .dial b").get_by_text("1:00", exact=True).wait_for()
    snap("cue")
    hit("带到对话里练")
    assert "怎么证明" in page.locator("#text").input_value()
    send("每周一三五晚八点提醒我复习20分钟")
    hit("确认时间")
    assert page.locator("#setRoutine input[type=time]").input_value() == "20:00"
    hit("确认约定")
    page.locator(".sheet").wait_for(state="detached")
    label("返回私教")
    page.locator(".inbox").wait_for()
    with db() as con:
        due = con.execute("SELECT due FROM appointments").fetchone()[0]
        appointments.deliver(con, due + 7 * 86400)
    page.reload()
    page.locator(".unread .row").filter(has_text="言澈").click()
    page.locator(
        '.letter .letterMain[onclick="beginLetter(this.dataset.id)"]'
    ).wait_for()
    snap("question")
    hit("回答这道题")
    page.locator(".livePaper h2").filter(has_text="摄影").wait_for()
    hit("结束对练")
    hit("确认结束")
    page.locator(".stageEnd").wait_for()
    label("返回私教")
    hit("广场")
    page.locator(".guideTile").get_by_text("论文读图", exact=True).click()
    hit("读图盲测")
    hit("只要用甲组的练法就一定进步")
    page.locator(".chartLab .miss").wait_for()
    snap("blind")
    hit("再来一张")
    assert page.locator(".chartLab .correct").count() == 0
    label("关闭")
    hit("加入我的私教")
    chat_tools("更多练法")
    hit("读图盲测")
    hit("第 4 周甲组比乙组多答对 1 题")
    hit("请私教追问")
    assert "甲组4题" in page.locator("#text").input_value()
    label("返回私教")
    hit("广场")
    page.locator(".guideTile").get_by_text("手机摄影", exact=True).click()
    hit("加入我的私教")
    chat_tools("更多练法")
    hit("构图对照")
    for j, f in enumerate(("workshop.webp", "pilot.webp")):
        page.locator(".pairFiles input").nth(j).set_input_files(
            str(Path(__file__).parents[1] / "apps/reference" / f)
        )
        page.locator(".slot img").nth(j).wait_for()
    hit("中心线")
    page.locator(".lines.center").wait_for()
    hit("三分线")
    page.locator(".slot").first.click()
    snap("pair")
    hit("附到对话草稿")
    assert page.locator(".upload").count() == 2
    assert "拍了两张照片" in page.locator("#text").input_value()
    assert not page.locator(".response").count()
    label("返回私教")
    hit("广场")
    page.locator(".guideTile").get_by_text("数据分析", exact=True).click()
    hit("数据找错")
    hit("订单增加全是新客带来的")
    assert page.locator(".chartLab .correct").count() == 1
    label("关闭")
    label("返回")
    page.locator(".guideTile").get_by_text("英语即兴", exact=True).click()
    hit("英语接话")
    assert page.locator(".talkLab .dial b").inner_text() == "0:30"
    hit("给我一点提示")
    hit("换一题")
    assert not page.locator(".talkLab details").evaluate("x=>x.open")
    label("关闭")
    label("返回")
    hit("私教")
    page.locator(".row").filter(has_text="小禾").first.click()
    label("更多工具")
    hit("反复练习")
    hit("自定练习")
    page.get_by_label("练习名称", exact=True).fill("副歌前四小节")
    page.get_by_label("练习内容", exact=True).fill("用 60 BPM 弹副歌前四小节。")
    page.get_by_label("练习标准", exact=True).fill("换弦时拍子不断")
    snap("rehearsal-form")
    page.locator(".rehearsalForm").get_by_role("button", name="开始练习").click()
    answer = page.get_by_label("练习作答", exact=True)
    answer.fill("换到第二个和弦时停了一拍。")
    with page.expect_file_chooser() as chooser:
        hit("附上作品")
    chooser.value.set_files(
        {
            "name": "第一遍.txt",
            "mimeType": "text/plain",
            "buffer": "拍子停了一下。".encode(),
        }
    )
    hit("提交给私教")
    latest_practice()
    page.locator(".rehearsalActions").last.wait_for()
    page.reload()
    page.locator(".row").filter(has_text="小禾").first.click()
    latest_practice()
    page.locator(".rehearsalActions").last.get_by_text("再练这段", exact=True).click()
    assert (
        page.locator(".rehearsalPage .reply").inner_text()
        == "用 60 BPM 弹副歌前四小节。"
    )
    standards = page.locator(".rehearsalPage .moreInfo").filter(has_text="练习标准")
    assert not standards.locator("li").is_visible()
    standards.locator("summary").click()
    assert standards.locator("li").inner_text() == "换弦时拍子不断"
    standards.locator("summary").click()
    answer.fill("第二次换弦的节拍也连续了。")
    hit("给我提示")
    hit("再提示一点")
    page.get_by_text("具体做法", exact=True).wait_for()
    assert answer.input_value() == "第二次换弦的节拍也连续了。"
    assert (
        page.locator("#helped").is_disabled() and page.locator("#helped").is_checked()
    )
    snap("rehearsal-hints")
    hit("提交给私教")
    latest_practice()
    page.get_by_text("借助提示完成", exact=True).wait_for()
    page.locator(".rehearsalActions").last.get_by_text("再练这段", exact=True).click()
    answer.wait_for()
    assert not page.locator("#helped").is_checked()
    assert page.get_by_role("button", name="给我提示", exact=True).is_visible()
    answer.fill("没看提示，右手连续扫完四小节。")
    hit("提交给私教")
    page.locator(".conversation").wait_for()
    assert page.locator(".conversation > .actions").count() == 0
    assert page.locator(".conversation .tools").count() == 0
    assert page.locator(".conversation .rehearsalActions").count() == 0
    assert (
        page.locator(
            ".conversation .rubric, .conversation .level, .conversation .messageTask"
        ).count()
        == 0
    )
    assert page.locator(".chatComposer button").count() == 3
    snap("chat-concentrated")
    # Long press opens a message menu while moving the finger cancels it.
    reply = page.locator(".conversation .response .reply").last
    reply.scroll_into_view_if_needed()
    bounds = reply.bounding_box()
    touch = page.context.new_cdp_session(page)
    point = {"x": bounds["x"] + 10, "y": bounds["y"] + 10, "id": 1}
    touch.send(
        "Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [point]}
    )
    page.locator(".sheet").get_by_text("练习详情", exact=True).wait_for()
    touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    hit("练习详情")
    page.locator(".sheet .rehearsalActions").wait_for()
    page.get_by_text("本次达标", exact=True).wait_for()
    snap("practice-detail")
    label("关闭")
    bounds = reply.bounding_box()
    point = {"x": bounds["x"] + 10, "y": bounds["y"] + 10, "id": 1}
    touch.send(
        "Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [point]}
    )
    touch.send(
        "Input.dispatchTouchEvent",
        {"type": "touchMove", "touchPoints": [{**point, "y": point["y"] - 20}]},
    )
    touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(650)
    assert page.locator(".sheet").count() == 0
    latest_practice()
    page.locator(".rehearsalActions").last.get_by_text("前后对照", exact=True).click()
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 820})
        assert page.locator(".comparisons").evaluate(
            "x => x.scrollWidth <= x.clientWidth"
        )
    page.set_viewport_size({"width": 390, "height": 820})
    assert (
        page.locator("#twoAttempts article")
        .first.get_by_text("借助提示完成")
        .is_visible()
    )
    page.locator("#oldTurn").select_option("2")
    page.get_by_role("button", name="第一遍.txt").wait_for()
    hit("原题与练习标准")
    page.locator(".sameTask").get_by_text("换弦时拍子不断").wait_for()
    snap("rehearsal-comparison")
    # Only explicit, unique criteria can establish a change.
    assert page.evaluate("""() => {
      const old = {exercise:{criteria:['拍子','音准']}, marks:[
        {title:'拍子',result:'partial'}, {title:'音准',result:'missing'}]};
      const recent = {exercise:{criteria:['拍子','新项']}, marks:[
        {title:'拍子',result:'met'}, {title:'新项',result:'met'}]};
      const a = comparisonMarks(old), b = comparisonMarks(recent);
      const result = comparisonSummary(old,recent);
      return result.includes('拍子') && !result.includes('音准') && !result.includes('新项')
        && a.get('拍子').result === 'partial' && b.get('拍子').result === 'met'
        && !a.has('新项') && !comparisonMarks({exercise:{criteria:['拍子']}}).size;
    }""")
    page.evaluate("() => me()")
    assert page.evaluate("passedChallenges().every(e => !e.rehearsal)")
    assert page.evaluate("""() => {
      const saved = events;
      try {
        const e = {coach:'a',node:'n',scope:'v',outcome:'pass'};
        events = [e, {...e,coach:'b'}, {...e,node:'m'}, {...e,scope:'old'},
          {...e,scope:null}, {...e,rehearsal:true}, {...e,outcome:'retry'}];
        const grouped = pairs();
        return grouped.length === 4 && grouped[0].length === 2 &&
          grouped.slice(1).every(g => g.length === 1);
      } finally { events = saved; }
    }""")
    hit("学习记忆")
    page.locator(".recallPick").first.wait_for()
    snap("coach-memory")
    page.locator(".sheet .coachPick").first.click()
    page.locator("#stay textarea").wait_for()
    page.locator("#stay textarea").fill("仅这位私教记住：" + "周末有电脑。" * 45)
    page.set_viewport_size({"width": 320, "height": 460})
    page.locator("#stay textarea").focus()
    hit("记住")
    page.locator(".sheet").wait_for(state="detached")
    hit("学习记忆")
    page.locator(".sheet .coachPick").first.click()
    assert "周末有电脑" in page.locator("#stay textarea").input_value()
    hit("切换私教")
    assert page.locator(".sheet .coachPick").count() > 1
    page.locator(".sheet .coachPick").nth(1).click()
    assert "周末有电脑" not in page.locator("#stay textarea").input_value()
    hit("切换私教")
    page.locator(".sheet .coachPick").first.click()
    assert "周末有电脑" in page.locator("#stay textarea").input_value()
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 820})
        assert page.locator(".recallContent").evaluate(
            "x => x.scrollWidth <= x.clientWidth"
        )
    label("关闭")
    assert not errors, errors


if __name__ == "__main__":
    from base64 import b64encode
    from pathlib import Path

    model.decide = decide
    portraits.credential = lambda: "stub"
    portrait_release = threading.Event()

    def draw_portrait(*_):
        # Hold the scripted result until the loading view and background resume
        # have both been exercised, rather than racing an instant worker.
        assert portrait_release.wait(timeout=20), "portrait resume was not reached"
        return (
            "data:image/webp;base64,"
            + b64encode(
                (
                    Path(__file__).parents[1] / "docs/mobile/portrait-sample.webp"
                ).read_bytes()
            ).decode(),
            "摇响松果沙锤的游吟精灵，先带你听拍再慢速循环过难段。",
        )

    portraits.draw = draw_portrait
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/test.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.05)
        try:
            with sync_playwright() as w:
                b = w.chromium.launch(channel="chrome", args=["--mute-audio"])
                page = b.new_page(
                    viewport={"width": 390, "height": 820}, reduced_motion="reduce"
                )
                page.goto("http://127.0.0.1:" + str(sock.getsockname()[1]))
                page.on("pageerror", lambda error: print("PageError", error))
                try:
                    run(page)
                except Exception:
                    if os.getenv("ATLAS_TEST_SHOTS"):
                        page.screenshot(
                            path=os.path.join(
                                os.environ["ATLAS_TEST_SHOTS"], "failure.png"
                            )
                        )
                    raise
                b.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
        print("Browser flow passed")
