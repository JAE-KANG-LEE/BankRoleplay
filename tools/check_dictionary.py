"""Run against a local test server with a disposable database."""
import os
import sys

from playwright.sync_api import sync_playwright

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get("BROWSER_BIN"))
    page = browser.new_page(viewport={"width":1440, "height":900}, reduced_motion="reduce")
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{port}/glossary/")
    page.wait_for_selector(".term-info")
    page.fill(".book-search input", "보이스 피싱")
    assert page.locator(".term-info h2").inner_text() == "보이스피싱"
    page.locator(".filters button").nth(2).click()
    page.locator(".book-search button").click()
    assert "866" in page.locator(".term-list>small").inner_text()
    page.locator("nav button").first.click()
    page.locator(".quickbar button").nth(1).click()
    page.locator(".call-sheet>.solid").click()
    page.fill("textarea", "답변 보관")
    assert page.locator(".lexicon").evaluate("d => d.open")  # open by default at the desk
    page.fill(".lexicon input", "가산금리")
    page.wait_for_selector(".lexicon a")
    assert page.locator(".lexicon section b").first.inner_text() == "가산금리"
    page.locator("nav button").last.click()
    page.wait_for_selector(".term-info")
    page.click(".shelf-head button.solid")
    page.wait_for_selector("textarea")
    assert page.input_value("textarea") == "답변 보관"
    assert not errors, errors
    browser.close()
    print("Glossary search, topics, in-session lookup, draft recovery PASS")
