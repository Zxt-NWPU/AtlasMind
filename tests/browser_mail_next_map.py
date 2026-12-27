"""Synthetic Chrome checks for cross-layer edge clearance and preserved panels."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import sync_playwright
from atlas import model
from atlas.web import app
from browser_map import seed

BASELINE = "28f5b5d"
ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs/mobile/mail-20261227-next"
MEASURE = """() => {
  const graph=layout(mapFocus,true), links=[...document.querySelectorAll('.edges>path[data-from]')];
  const collisions=[];
  for(const edge of links){
    const from=edge.dataset.from, to=edge.dataset.to, a=graph.points.get(from), b=graph.points.get(to);
    if(b.row-a.row<=1)continue;
    const total=edge.getTotalLength();
    for(const [id,p] of graph.points){
      if(id===from||id===to)continue;
      for(let at=0;at<=total;at+=1){
        const c=edge.getPointAtLength(at);
        if(c.x>p.x-p.nw/2+.6 && c.x<p.x+p.nw/2-.6 && c.y>p.y+.6 && c.y<p.y+p.height-.6){
          collisions.push({from,to,node:id});break;
        }
      }
    }
  }
  return {nodes:graph.points.size,edges:links.length,collisions};
}"""


def run(base):
    TARGET.mkdir(parents=True, exist_ok=True)
    baseline = subprocess.run(["git", "show", BASELINE + ":apps/reference/map.js"],
                              cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")
    report = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--mute-audio"])
        for phase in ("before", "after"):
            context = browser.new_context(base_url=base, viewport={"width": 390, "height": 820},
                                          reduced_motion="reduce", has_touch=True)
            if phase == "before":
                context.route("**/map.js*", lambda route: route.fulfill(body=baseline, content_type="text/javascript"))
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(10000)
            page.goto("/")
            if phase == "before":
                auth = page.request.post("/api/auth/register", data=dict(name="地图测试", password="isolated-test")).json()
                seed()
            page.evaluate("token=>localStorage.setItem('atlasToken',token)", auth["token"])
            page.reload()
            page.locator(".inbox").wait_for()
            for width, font, height in ((320,16,640),(390,16,820),(432,20,820)):
                page.set_viewport_size(dict(width=width,height=height))
                page.evaluate("font=>document.documentElement.style.fontSize=font+'px'", font)
                page.evaluate("enter('map40')")
                page.locator(".stage").click()
                page.locator(".orbit.selected").wait_for()
                page.evaluate("mapView('n9','all')")
                page.wait_for_timeout(180)
                metrics = page.evaluate(MEASURE)
                report.append(dict(phase=phase,width=width,font=font,**metrics))
                if phase == "after":
                    assert not metrics["collisions"], metrics
                    assert metrics["nodes"] == 40 and metrics["edges"] > 39
                    page.locator(".dockFold").click()
                    page.evaluate("mapSelect('n10')")
                    assert page.locator(".dockFold").get_attribute("aria-expanded") == "false"
                    page.locator(".mapSwitch").click()
                    assert page.locator(".dockFold").get_attribute("aria-expanded") == "false"
                    page.locator(".dockFold").click()
                    assert page.locator(".dockFold").get_attribute("aria-expanded") == "true"
                    page.get_by_label("定位当前", exact=True).click()
                    page.wait_for_timeout(350)
                    assert page.evaluate("mapFocus") == "n1"
                    page.evaluate("mapView('n9','all');mapTrace()")
                    assert page.evaluate("tracedRoute().includes('n0') && tracedRoute().includes('n3') && tracedRoute().includes('n5')")
                    page.get_by_label("放大",exact=True).click()
                    page.get_by_label("缩小",exact=True).click()
                    page.get_by_label("适应全图",exact=True).click()
                    page.evaluate("mapView('n30','near',true)")
                    page.wait_for_timeout(350)
                    assert page.locator(".mapDock h3").inner_text().startswith("节点30")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    page.screenshot(path=str(TARGET / f"after-long-{width}.png"))
                page.evaluate("mapView('n9','near',true)")
                page.wait_for_timeout(200)
                page.screenshot(path=str(TARGET / f"{phase}-complex-{width}.png"))
                page.evaluate("mapView('n9','all');fitMap()")
                page.wait_for_timeout(200)
                page.screenshot(path=str(TARGET / f"{phase}-overview-{width}.png"))
                page.evaluate("mapBack()")
                page.locator(".conversation").wait_for()
            assert not errors, errors
            context.close()
        browser.close()
    (TARGET / "map-metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    model.decide = lambda *_args, **_kw: (_ for _ in ()).throw(AssertionError("map called model"))
    with tempfile.TemporaryDirectory() as temp, socket.socket() as sock:
        os.environ["ATLAS_DB"] = str(Path(temp) / "map.db")
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs=dict(sockets=[sock]), daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(.05)
        try:
            run(f"http://127.0.0.1:{sock.getsockname()[1]}")
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Mail next map passed")
