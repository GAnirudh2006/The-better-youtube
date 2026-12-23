"""Run with an installed Chrome and the development dependencies."""

import threading, tempfile, secrets
from pathlib import Path
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright
from storage import Store, Layer
from app import create_app


def check():
    with tempfile.TemporaryDirectory() as temp:
        server = make_server(
            "127.0.0.1",
            0,
            create_app(Store(Path(temp) / "t.sqlite"), Layer()),
            threaded=True,
        )
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 1360, "height": 900})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route(
                "https://www.youtube-nocookie.com/**",
                lambda route: route.fulfill(status=200, body=""),
            )
            page.goto(url, wait_until="domcontentloaded")
            page.set_default_timeout(10000)
            page.wait_for_timeout(1300)
            print(
                "Loaded preview images",
                page.locator(".thumb img").evaluate_all(
                    "imgs => imgs.filter(i=>i.naturalWidth>=150).length"
                ),
            )
            page.screenshot(path="instance/desktop.png")
            page.get_by_text("Next page", exact=False).click()
            assert "p=2" in page.url
            page.get_by_label("Search videos").fill("cash shortage")
            page.get_by_label("Search method").select_option("semantic")
            page.get_by_role("button", name="Search").click()
            page.locator(".card").first.click()
            assert page.locator("iframe").count() == 1
            page.get_by_text("Sign in", exact=True).first.click()
            page.get_by_text("New here?", exact=False).click()
            page.get_by_label("Username").fill("browser_" + secrets.token_hex(4))
            page.get_by_label("Password").fill(secrets.token_hex(8))
            page.get_by_role("button", name="Create account").click()
            with page.expect_response("**/activity/open") as log:
                page.locator(".card").first.click()
            assert log.value.status == 204
            page.get_by_role("button", name="Watch later").click()
            page.get_by_role("button", name="Like", exact=True).click()
            for link in ["Watch later", "History", "Liked videos", "For you"]:
                page.get_by_role("link", name=link, exact=True).click()
                assert page.locator(".card").count() > 0
            page.get_by_role("button", name="Sign out").click()
            page.set_viewport_size({"width": 390, "height": 844})
            for path in [
                "/",
                "/search?q=music",
                "/login",
                "/video?video_id=3-144RjSRWI",
            ]:
                page.goto(url + path, wait_until="domcontentloaded")
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                ), path
                if path == "/":
                    page.wait_for_timeout(1000)
                    page.screenshot(path="instance/mobile.png")
            assert not errors, errors
            print(
                "Desktop account, history, saved, likes, personalization, search, video, pagination and four mobile width checks passed. External iframe stubbed."
            )
            browser.close()
        server.shutdown()


if __name__ == "__main__":
    check()
