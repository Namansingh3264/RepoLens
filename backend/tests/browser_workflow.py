"""Browser checks for a running local workspace. Requires Playwright and Chrome."""
import io
import os
from pathlib import Path
import secrets
import uuid
import zipfile

from playwright.sync_api import sync_playwright


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda error: (print(str(error), flush=True), errors.append(str(error))))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        for width, height in [(1440, 900), (768, 1024), (390, 844)]:
            page.set_viewport_size({"width": width, "height": height})
            page.goto("http://127.0.0.1:4173")
            page.get_by_role("heading", name="See inside your codebase.").wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("link", name="Open workspace").click()
        page.locator('input[type=text]').fill("Browser QA")
        page.locator('input[type=email]').fill(f"browser-{uuid.uuid4().hex}@example.com")
        page.locator('input[type=password]').fill(secrets.token_urlsafe(24))
        page.locator('button[type=submit]').click()
        page.wait_for_url("**/dashboard")
        page.get_by_role("button", name="Connect Repository / Upload ZIP").click()
        page.get_by_role("button", name="Upload ZIP", exact=True).click()
        bundle = io.BytesIO()
        with zipfile.ZipFile(bundle,"w") as archive:
            archive.writestr("arithmetic.py", "def triple(value):\n    return value * 3\n")
            archive.writestr("main.py", "from arithmetic import triple\nprint(triple(4))\n")
        page.locator('input[type=file]').set_input_files({"name":"browser-source.zip", "mimeType":"application/zip", "buffer":bundle.getvalue()})
        page.get_by_role("button", name="Upload & Index Codebase").click()
        page.get_by_text("ready", exact=True).first.wait_for(timeout=180000)
        page.set_viewport_size({"width":1440,"height":900})
        page.goto("http://127.0.0.1:4173/chat")
        page.locator("textarea").fill("Where is triple defined?")
        page.locator("textarea").press("Enter")
        page.locator(".citation-card").first.click(timeout=90000)
        page.locator("pre").last.wait_for()
        if os.getenv("REPOLENS_CAPTURE_SCREENSHOTS"):
            page.screenshot(path=str(Path(__file__).resolve().parents[2] / "docs/images/citation-viewer.png"))
        page.goto("http://127.0.0.1:4173/graph")
        page.locator(".react-flow__node").first.click()
        assert page.locator(".react-flow__node").count() == 2
        if os.getenv("REPOLENS_CAPTURE_SCREENSHOTS"):
            page.screenshot(path=str(Path(__file__).resolve().parents[2] / "docs/images/architecture.png"))
        page.goto("http://127.0.0.1:4173/eval")
        page.get_by_role("button",name="Run Retrieval Benchmark").wait_for()
        page.get_by_placeholder("Custom natural language query...").fill("Where is triple defined?")
        page.get_by_placeholder("Expected files (comma separated)...").fill("arithmetic.py")
        page.locator("button[type=submit]").click()
        page.get_by_role("button",name="Run Retrieval Benchmark").click()
        page.get_by_text("Precision @ 5",exact=True).wait_for()
        page.keyboard.press("Control+k")
        page.get_by_placeholder("Type a command or search repositories...").fill("Technical Documentation")
        page.get_by_role("button", name="Technical Documentation").click()
        page.get_by_role("button", name="Generate README").click()
        page.get_by_role("heading", name="Repository inventory").wait_for()
        page.get_by_label("Toggle theme").click()
        assert page.locator("html").evaluate("el => el.classList.contains('light')")
        page.get_by_title("User Profile & Settings").click()
        page.get_by_role("button", name="Log Out of Account").click()
        page.wait_for_url("**/login")
        page.evaluate("navigator.serviceWorker.ready")
        assert page.evaluate("navigator.serviceWorker.controller !== null")
        assert not errors, errors
        page.evaluate("localStorage.clear()")
        page.context.set_offline(True)
        page.goto("http://127.0.0.1:4173/")
        page.locator(".hero-copy h1").wait_for()

        print("Passed three viewport sizes, signup, mobile ZIP upload, chat, source viewer, graph, benchmark screen and browser error checks.")
        browser.close()


if __name__ == "__main__":
    main()
