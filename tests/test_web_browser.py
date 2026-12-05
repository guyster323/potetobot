"""Run the shipped HTML and asset routes in Chromium with a mock session and bot API."""

from pathlib import Path
import sys
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import gui_server


def check_page(browser, url):
    page = browser.new_page(viewport={"width": 1366, "height": 900})
    posts = []
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    settings = {"uiLanguage": "ko", "sttLanguage": "ko", "provider": "orca_bots", "characterId": "poteto", "botId": "", "grokBotId": ""}
    choice = {"provider": "orca_bots", "botId": "", "chatId": "", "grokBotId": "", "characterId": "poteto"}
    session = {"state": "stopped", "autoSend": False}
    catalog = gui_server.gui_characters.catalog()
    pots = next(row for row in catalog["characters"] if row["id"] == "poteto")
    pots["uploadable"] = True
    bots = [{"id": "me", "name": "It'sMe"}, {"id": "studio", "name": "Studio Bot"}]

    def mock(route):
        req = route.request
        path = urlsplit(req.url).path
        action = req.post_data_json if req.method == "POST" else None
        status = 200
        if action is not None:
            posts.append((path, action))
        if path == "/api/settings":
            if action is not None:
                settings.update(action)
            body = settings
        elif path == "/api/onboard":
            body = choice
        elif path == "/api/bots":
            grok = parse_qs(urlsplit(req.url).query).get("provider") == ["grok_bot"]
            body = gui_server.gui_providers.GROK_BOUNDARY if grok else {"ok": True, "bots": bots}
        elif path == "/api/ports":
            body = {"windows": {"ports": ["VIRTUAL"]}}
        elif path == "/api/characters":
            body = catalog
        elif path == "/api/route":
            query = parse_qs(urlsplit(req.url).query)
            if query.get("provider") == ["grok_bot"]:
                body = {"status": "accessibility_unarmed", "sendable": False}
            elif query.get("botId") == ["studio"] and not query.get("chatId"):
                body = {"status": "ambiguous", "sendable": False, "chats": [{"id": "design", "title": "Design review"}]}
            else:
                body = {"status": "sendable", "sendable": True, "titles": ["Design review"]}
        elif path == "/api/session-choice":
            choice.update(action)
            body = {"ok": True, "choice": choice}
        elif path == "/api/character":
            if action["id"] == "mint":
                status, body = 400, {"ok": False}
            else:
                choice["characterId"] = action["id"]
                body = {"ok": True, "choice": choice}
        elif path == "/api/session/start":
            if action["port"] != "VIRTUAL":
                status, body = 409, {"state": "failed", "accepted": False, "error": "port busy"}
            else:
                session.update(state="connected", port=action["port"], autoSend=action["autoSend"])
                body = session
        elif path == "/api/session/arm":
            session["autoSend"] = action["autoSend"]
            body = session
        elif path == "/api/session/stop":
            session.update(state="stopped", autoSend=False)
            body = session
        elif path == "/api/session":
            body = session
        elif path == "/api/upload-plan":
            body = {"ok": True, "character": "poteto", "packId": "poteto:test", "sha256": "test"}
        elif path == "/api/grok-link":
            body = {"url": gui_server.gui_providers.grok_prompt_link(action["botId"], action["text"])}
        else:
            errors.append(f"unexpected API request: {req.method} {path}")
            status, body = 404, {}
        route.fulfill(status=status, json=body)

    page.route("**/api/**", mock)

    def wait_for_previews():
        page.wait_for_function("""() => {
            const images = [...document.querySelectorAll('#character-image, #characters img')];
            return images.length > 1 && images.every(image => image.complete && image.naturalWidth > 0);
        }""")

    with page.expect_response("**/api/route?*"):
        page.goto(url)
    expect(page).to_have_title("Potetobot")
    expect(page.locator("#session-state")).to_have_text("연결 안 됨")
    expect(page.get_by_role("radio", name="It'sMe")).to_be_checked()
    expect(page.locator("#character-name")).to_have_text("포테토")
    wait_for_previews()
    assert posts == []
    expect(page.locator("#results")).to_be_hidden()
    expect(page.locator("#advanced")).not_to_have_attribute("open", "")

    page.get_by_role("radio", name="Studio Bot").check()
    page.get_by_role("button", name="Design review").click()
    expect(page.locator("#bot-status")).to_have_text("Design review")
    port = page.locator("#session-port")
    port.fill("BUSY")
    page.locator("#session-start").click()
    expect(page.locator("#session-error")).to_contain_text("이미 사용 중")
    port.fill("VIRTUAL")
    page.locator("#session-start").click()
    expect(page.locator("#session-state")).to_have_text("연결됨")
    path, body = posts[-1]
    assert path == "/api/session/start" and body["chatId"] == "design" and body["autoSend"] is False

    count = len(posts)
    session.update(hear="ready", heard="fixture transcript", cues=["CUE v1 5 speak fixture reply"])
    with page.expect_response("**/api/route?*"):
        page.reload()
    expect(page.locator("#session-state")).to_have_text("연결됨")
    wait_for_previews()
    expect(page.locator("#session-port")).to_have_value("VIRTUAL")
    expect(page.locator("#session-gate")).to_have_text("음성 무발송")
    page.locator("#results summary").click()
    expect(page.locator("#session-transcript")).to_have_text("fixture transcript")
    expect(page.locator("#board-answer")).to_have_text("fixture reply")
    assert len(posts) == count
    page.locator("#session-options summary").click()
    page.locator("#session-approve").click()
    expect(page.locator("#session-gate")).to_have_text("음성 자동 전송 승인됨")
    page.locator("#session-approve").click()
    expect(page.locator("#session-gate")).to_have_text("음성 무발송")
    page.locator("#session-stop").click()
    expect(page.locator("#session-start")).to_be_focused()

    sunny = page.locator('[data-character="sunny"]')
    sunny.focus()
    sunny.press("Enter")
    expect(sunny).to_have_attribute("aria-pressed", "true")
    expect(sunny).to_be_focused()
    page.locator('[data-character="mint"]').click()
    expect(page.locator("#character-status")).to_be_visible()
    expect(sunny).to_have_attribute("aria-pressed", "true")
    page.locator('[data-character="poteto"]').click()
    expect(page.locator("#character-status")).to_be_hidden()

    page.locator("#advanced > summary").click()
    page.locator("#upload-settings > summary").click()
    expect(page.locator("#upload-plan")).to_contain_text("poteto:test")
    expect(page.locator("#upload-write")).to_be_disabled()
    page.locator("#upload-arm").check()
    expect(page.locator("#upload-write")).to_be_enabled()

    page.get_by_role("radio", name="Grok Bot").check()
    expect(page.locator("#bot-status")).to_contain_text("Grok")
    page.locator("#grok-id").fill("fixture")
    page.locator("#grok-settings summary").click()
    expect(page.locator("#grok-docs a").first).to_have_attribute("href", gui_server.gui_providers.GROK_DOCS["bots"])
    page.locator("#grok-text").fill("demo")
    page.locator("#grok-open").click()
    expect(page.locator("#grok-href")).to_have_attribute("href", "grokbot://app/v1/prompt?id=fixture&text=demo")
    assert all(path not in ("/api/upload", "/api/ask") for path, _ in posts)

    settings["uiLanguage"] = "en"
    page.set_viewport_size({"width": 320, "height": 800})
    page.reload()
    expect(page.get_by_role("heading", name="Connection")).to_be_visible()
    wait_for_previews()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.keyboard.press("Tab")
    expect(page.locator(".skip")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#connect")).to_be_focused()
    assert not errors, errors
    page.close()


def main():
    with gui_server.make_server(0) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                try:
                    check_page(browser, f"http://127.0.0.1:{server.server_address[1]}/")
                finally:
                    browser.close()
        finally:
            server.shutdown()
            thread.join()
    print("web browser ok")


if __name__ == "__main__":
    main()
