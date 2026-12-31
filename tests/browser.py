"""Проверка локальной сборки. Запуск после build.py, нужен Chrome."""

from pathlib import Path

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True)
    for width, height in [(1440, 960), (390, 844)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        errors = []
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        page.on(
            "console", lambda msg, errors=errors: errors.append(msg.text) if msg.type == "error" else None
        )
        page.goto((root / "index.html").as_uri())
        print(width, errors, flush=True)
        expect(page.locator("#modules button")).to_have_count(6)
        if width == 390:
            page.click("#theme")
        page.screenshot(path=str(root / "generated" / f"home-{width}.png"))
        page.locator("#modules button").filter(has_text="InsectFight").click()
        expect(page.locator("#card")).to_contain_text("globalgamemanagers.assets#12212")
        page.locator("#card button").filter(has_text="Скрипты").first.click()
        expect(page.locator("#card")).to_contain_text("Assembly-CSharp")
        page.click("#back")
        expect(page.locator("#card")).to_contain_text("ConfigVarIsInsectFightWin")
        page.click("#close")
        page.click("#tutorial")
        expect(page.locator("#count")).to_contain_text("/ 50")
        page.click("#next")
        expect(page.locator("#count")).to_contain_text("31–50")
        page.click("#tab-catalog")
        page.select_option("#group", "bugs")
        page.select_option("#sub", "fight")
        expect(page.locator("#count")).to_contain_text("/ 5")
        page.select_option("#status", "mention")
        expect(page.locator("#count")).to_contain_text("/ 5")
        for fmt in ["json", "csv"]:
            with page.expect_download() as info:
                page.click("#" + fmt)
            assert info.value.path().stat().st_size > 100
        page.click("#tab-images")
        expect(page.locator("#list img").first).to_be_visible()
        page.locator("#list button").first.click()
        page.wait_for_function("document.querySelector('#card img')?.naturalWidth > 0")
        page.click("#close")
        page.click("#tab-research")
        page.select_option("#section", "notes")
        page.select_option("#status", "hypothesis")
        expect(page.locator("#list button")).to_have_count(1)
        page.click("#brand")
        page.fill("#q", "GameLaunch")
        expect(page.locator("#list button").first).to_be_visible()
        page.locator("#list button").first.click()
        page.locator("#card button").filter(has_text="Экземпляр").first.click()
        expect(page.locator("#card")).to_contain_text("level0#7")
        page.click("#close")
        page.click("#tab-research")
        page.select_option("#section", "coverage")
        expect(page.locator("#list button")).to_have_count(6)
        page.select_option("#section", "text_layers")
        expect(page.locator("#list button")).to_have_count(4)
        page.select_option("#section", "official_strings")
        expect(page.locator("#list button")).to_have_count(0)
        page.select_option("#section", "localization_scripts")
        page.fill("#q", "TextMapDocId")
        expect(page.locator("#list button")).to_have_count(1)
        page.fill("#q", "")
        if page.evaluate(
            "DATA.content_evidence[2].length && DATA.build[2].some(r=>r[0]==='listening_samples')"
        ):
            page.select_option("#section", "content_evidence")
            page.locator("#list button").first.press("Enter")
            duration = page.locator("#card audio").evaluate(
                """audio => new Promise((resolve,reject) => {
                    audio.onloadedmetadata=()=>resolve(audio.duration);
                    audio.onerror=()=>reject(new Error(audio.error.message));
                    audio.preload='metadata';
                    audio.load();
                })""",
                timeout=8000,
            )
            assert duration > 0
            page.locator("#card button").filter(has_text="ASR").first.click()
            expect(page.locator("#card")).to_contain_text("transcript")
            page.keyboard.press("Escape")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        print("OK", width)
        page.close()
    browser.close()
