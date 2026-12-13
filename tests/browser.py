"""Offline acceptance, private temporary state and synthetic feeds."""

import os, tempfile, threading
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import app, store as s, collect, workers

with tempfile.TemporaryDirectory() as root:
    s.DATA = Path(root)
    os.environ["ATLAS_PASSWORD"] = "sample-password"
    app.boot()
    titles = [
        "La mission océanographique dévoile la première carte des grands fonds",
        "Une nouvelle liaison ferroviaire entre les capitales européennes",
        "Le Japon présente son prochain observatoire spatial",
        "La restauration du musée entre dans sa dernière phase",
        "Le sommet sur la biodiversité ouvre ses portes",
        "Les énergies renouvelables progressent en Europe",
        "Des milliers de lecteurs réunis au salon du livre",
        "Les résultats de la journée sportive",
    ]
    for k, title in enumerate(titles):
        f = s.rows("select * from feeds where active=1")[k]
        data = f"<rss><channel><item><title>{title}</title><link>https://example.org/{k}</link><description>Après deux années en mer, les chercheurs publient leurs premiers relevés. Leurs données permettront de mieux comprendre les écosystèmes marins.</description></item></channel></rss>"
        with patch.object(
            collect, "download", return_value=(data.encode(), {}, f["url"])
        ):
            collect.poll(f, s.cfg())
    s.run("update stories set score=95 where id=1")
    workers.maintain()
    server = make_server("127.0.0.1", 0, app.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        b = pw.chromium.launch(
            executable_path=os.getenv("CHROME", "/usr/bin/chromium"),
            args=["--no-sandbox"],
        )
        p = b.new_page(viewport={"width": 1360, "height": 1000})
        p.set_default_timeout(4000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("console", lambda msg: print(msg.text) if msg.type == "error" else None)
        p.goto(f"http://127.0.0.1:{server.server_port}")
        p.fill("[name=password]", os.environ["ATLAS_PASSWORD"])
        p.click("button.primary")
        p.wait_for_selector(".lead")
        p.screenshot(path="/tmp/atlas.png")
        p.set_viewport_size(dict(width=375, height=812))
        p.screenshot(path="/tmp/atlas-mobile.png")
        p.set_viewport_size(dict(width=1360, height=1000))
        p.click(".lead .article")
        p.click("dialog [data-act=save]")
        p.click("[data-view=saved]")
        p.wait_for_selector(".list article")
        p.click("[data-view=editions]")
        p.wait_for_selector("details")
        p.click("[data-view=admin]")
        p.wait_for_selector(".metrics")
        p.screenshot(path="/tmp/admin.png")
        p.click("[data-id=ai]")
        p.click("[data-act=slow]")
        p.click("#settings .primary")
        p.wait_for_selector('#toast:text("enregistrées")')
        assert s.cfg()["hourly"] == 8
        p.click("[data-id=sources]")
        p.click("[data-act=edit]")
        for k, v in dict(
            name="Test", category="Divers", url="https://example.org/rss"
        ).items():
            p.fill("dialog [name=" + k + "]", v)
        p.click("dialog .primary")
        p.wait_for_selector("#modal", state="hidden")
        assert s.one("select id from feeds where name='Test'")
        p.set_viewport_size(dict(width=375, height=812))
        for selector in [
            "[data-id=schedule]",
            "[data-id=desk]",
            "[data-id=account]",
            "[data-id=pilot]",
            "[data-view=live]",
            "nav [data-view=home]",
        ]:
            p.click(selector)
            p.wait_for_timeout(200)
            assert p.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), selector
        p.screenshot(path="/tmp/mobile.png")
        print(errors)
        assert not errors
        b.close()
    server.shutdown()
