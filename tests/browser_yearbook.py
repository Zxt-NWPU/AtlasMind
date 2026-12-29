"""Exercise onboarding and PNG export in a disposable, synthetic account."""

import base64
import json
import os
from datetime import datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from playwright.sync_api import expect, sync_playwright
from atlas.api import app, db
from atlas.club import ZONE
from browser_beta_review import local_api
from test_teaching_engine import start, submit


def samples(client):
    path, state = start(client, "paper", "来一道百分点题")
    submit(client, path, state, "10个百分点")
    year = datetime.now(ZONE).year - 1
    with db() as con:
        cid = path.split("/")[-1]
        current = json.loads(
            con.execute("SELECT state FROM coaches WHERE id=?", (cid,)).fetchone()[0]
        )
        first, answer = current["history"][-2:]
        rows = []
        for month, n in enumerate([6, 12, 5, 3, 9, 0, 14, 17, 8, 11, 5, 16], 1):
            for day in range(1, n + 1):
                at = datetime(year, month, day, 15, 0, tzinfo=ZONE).timestamp()
                rows.append(dict(answer, id=uuid4().hex, at=at))
                if day % 4 == 0:
                    rows.append(
                        dict(
                            first,
                            id=uuid4().hex,
                            at=at + 1,
                            artifact=dict(
                                title="私有作品", kind="html", content="<p>示例</p>"
                            ),
                        )
                    )
        current["history"] = rows + current["history"]
        con.execute("UPDATE coaches SET state=? WHERE id=?", (json.dumps(current), cid))
    return year


def run(b, base):
    page = b.new_page(
        viewport=dict(width=390, height=844), is_mobile=True, has_touch=True
    )
    page.set_default_timeout(6500)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    client = TestClient(app)
    token = client.post(
        "/api/auth/register", json=dict(name="小满同学", password="synthetic39")
    ).json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    page.add_init_script("localStorage.atlasToken=" + json.dumps(token))

    def hit(name):
        page.get_by_role("button", name=name, exact=True).click()

    def image(name):
        page.wait_for_timeout(530)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if target := os.getenv("ATLAS_YEAR_SHOTS"):
            page.screenshot(path=Path(target) / (name + ".png"))

    # Intercept file sharing so this test can never open an external target.
    page.add_init_script("""Object.defineProperties(navigator, {
      canShare:{value:({files})=>files[0].type==='image/png'},
      share:{value:async({files})=>{window.shared=[files[0].name,files[0].size]}}
    })""")
    page.goto(base)
    page.locator(".firstTrial button").first.wait_for()
    image("first")
    page.locator(".firstTrial button").first.click()
    page.locator(".tryQuiz button").first.click()
    expect(page.locator("#guideResult p")).to_be_visible()
    hit("关闭")
    assert not client.get("/api/coaches").json()["coaches"]
    hit("成长")
    hit("年度报告")
    page.locator(".yArt").wait_for()
    expect(page.locator(".yCreate")).to_have_text("去选一位私教")
    image("empty")
    hit("返回")
    hit("私教")
    goal = "想在三分钟里讲清我的课程设计"
    page.get_by_label("我的学习目标").fill(goal)
    hit("创建我的第一位私教")
    expect(page.locator("#text")).to_have_value(goal)
    assert not client.get("/api/journal").json()
    hit("返回私教")
    hit("我的")
    hit("编辑个人资料")
    page.locator("[name=display]").fill("小满")
    page.locator("[name=motto]").fill("每天练习一点点")
    hit("纸飞机")
    hit("暮光")
    image("editor")
    hit("保存资料")
    expect(page.locator(".yCopy strong")).to_have_text("小满")
    year = samples(client)
    page.reload()
    hit("我的")
    expect(page.locator(".yCopy strong")).to_have_text("小满")
    image("profile")
    hit("年度报告")
    page.locator(".yYear").select_option(str(year))
    expect(page.locator(".yMonths button")).to_have_count(12)
    expect(page.locator(".yMonth")).to_contain_text("8 月")
    image("year")
    page.locator(".yMonths button").nth(3).click()
    page.locator(".yMonth").click()
    expect(page.locator(".archive .entryRow")).to_have_count(3)
    page.locator(".archive .entryRow").first.click()
    expect(page.locator(".yEntry")).to_be_visible()
    hit("返回")
    expect(page.locator(".archive .entryRow")).to_have_count(3)
    hit("返回")
    expect(page.locator(".yMonth")).to_contain_text("4 月")
    expect(page.locator(".yYear")).to_have_value(str(year))
    page.locator(".yMonths button").nth(5).click()
    expect(page.locator(".yMonth")).to_contain_text("0 天")
    expect(page.locator(".yMonth")).to_be_disabled()
    hit("制作分享卡")
    save = page.locator("[data-save]")
    expect(save).to_be_enabled()
    assert not page.locator("[name=alias]").is_checked()
    image("share")
    hit("星夜")
    page.locator("[name=alias]").check()
    page.locator(".yNote").fill("走过的每一步，都算数。")
    expect(save).to_be_enabled()
    with page.expect_download() as dl:
        save.click()
    result = dl.value
    data = result.path().read_bytes()
    page.evaluate("window.AtlasDevice={saveReviewNamed:(...args)=>window.savedPNG=args}")
    save.click()
    page.wait_for_function("!!window.savedPNG")
    ext, encoded, filename = page.evaluate("window.savedPNG")
    assert ext == "png" and filename == result.suggested_filename
    assert base64.b64decode(encoded, validate=True) == data
    page.evaluate("delete window.AtlasDevice")
    hit("分享")
    assert page.evaluate("window.shared") == [result.suggested_filename, len(data)]
    with Image.open(BytesIO(data)) as png:
        assert png.size == (1080, 1440) and png.format == "PNG"
    if folder := os.getenv("ATLAS_YEAR_SHOTS"):
        result.save_as(Path(folder) / "poster.png")
    hit("关闭")
    hit("返回")
    hit("成长")
    page.locator(".entryRow").first.click()
    page.locator(".yEntry").click()
    expect(save).to_be_enabled()
    expect(page.locator("[name=date]")).not_to_be_checked()
    page.set_viewport_size(dict(width=320, height=568))
    image("entry")
    assert page.evaluate("!document.querySelector('[name=title]')?.checked")
    page.locator("[name=date]").check()
    expect(save).to_be_enabled()
    with page.expect_download() as second:
        save.click()
    assert second.value.suggested_filename == "AtlasMind-card.png"
    assert not errors, errors
    print("Onboarding, learning identity, annual summaries and 1080x1440 PNG passed.")


if __name__ == "__main__":
    with local_api() as base, sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome")
        try:
            run(b, base)
        finally:
            b.close()
