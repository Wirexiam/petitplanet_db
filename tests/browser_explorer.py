"""Локальная проверка каталога после python -m ppdb.explorer."""

import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True)
    for width, height in [(1440, 960), (390, 844)]:
        page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
        errors = []
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        page.on(
            "console", lambda msg, errors=errors: errors.append(msg.text) if msg.type == "error" else None
        )
        page.goto((root / "index.html").as_uri())
        page.click(".explorer")
        canvas = page.locator("canvas")
        expect(canvas).to_be_visible()
        before = canvas.evaluate("c=>c.toDataURL()")
        canvas.press("ArrowRight")
        assert before != canvas.evaluate("c=>c.toDataURL()")
        if width < 500:
            page.click("#theme")
        page.screenshot(path=str(root / "generated" / f"explorer-{width}.png"))
        with page.expect_download(timeout=6000) as save:
            page.get_by_text("OBJ ↓").click()
        assert b"\nf " in save.value.path().read_bytes()
        page.select_option("#type", "MonoScript")
        page.fill("#search", "TextMapDocId")
        expect(page.locator("#list button")).to_have_count(1)
        expect(page.locator("#card")).to_contain_text("KMPullDefine")
        with page.expect_download(timeout=6000) as save:
            page.get_by_text("JSON ↓").click()
        assert json.loads(save.value.path().read_bytes())["id"] == "9454"
        page.fill("#search", "")
        page.select_option("#type", "Sprite")
        page.locator("#card img").evaluate("img=>img.decode()")
        with page.expect_download(timeout=6000) as save:
            page.get_by_text("PNG ↓").click()
        assert save.value.path().read_bytes().startswith(b"\x89PNG")
        page.locator(".refs button").first.click()
        page.keyboard.press("Escape")
        expect(page.locator("#card .badge")).to_have_text("Sprite")
        page.select_option("#type", "TextAsset")
        with page.expect_download(timeout=6000) as save:
            page.get_by_text("TextAsset ↓").click()
        assert save.value.path().stat().st_size > 0
        page.click("#audit")
        page.check("#duplicates")
        expect(page.locator("#list button")).to_have_count(4)
        expect(page.locator("#card")).to_contain_text("SHA-256")
        with page.expect_download(timeout=6000) as save:
            page.click("#csv")
        assert len(save.value.path().read_text("utf-8-sig").splitlines()) == 5
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        print("OK", width)
        page.close()
    browser.close()
