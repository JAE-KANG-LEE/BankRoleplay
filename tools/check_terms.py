"""Run against a local test server with a disposable database.

Checks that related terms appear only after the banker presses the button,
stay within three, hide again after the next customer reply, and that
"사전에서 보기" fills the in-desk glossary search.
"""
import os
import sys

from playwright.sync_api import sync_playwright

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.environ.get("BROWSER_BIN"), args=["--no-sandbox"]
    )
    page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page.set_default_timeout(8000)
    errors, calls = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda d: d.accept())
    page.on("request", lambda r: "/terms" in r.url and calls.append(r.url))
    page.goto(f"http://127.0.0.1:{port}/")
    page.locator(".quickbar button").nth(1).click()  # 발표 시연
    page.locator(".call-sheet>.solid").click()
    page.wait_for_selector("textarea:enabled")
    button = page.locator(".term-suggest > button")
    assert "추천 용어 보기" in button.inner_text()
    assert page.locator("#term-suggest-list").count() == 0, "terms shown before click"
    assert not calls, "terms fetched without a click"

    button.click()
    page.wait_for_selector("#term-suggest-list")
    assert len(calls) == 1
    shown = page.locator("#term-suggest-list > section").count()
    assert shown <= 3, shown
    if shown:
        title = page.locator("#term-suggest-list > section b").first.inner_text()
        page.locator("#term-suggest-list > section button").first.click()
        assert page.locator(".lexicon").evaluate("d => d.open")
        assert page.input_value(".lexicon input") == title
    else:
        assert page.locator("#term-suggest-list > p").inner_text().strip()

    page.fill("textarea", "어떤 연락을 받고 송금하러 오셨나요?")
    page.locator(".compose .solid").first.click()
    page.wait_for_selector("textarea:enabled")
    page.wait_for_timeout(300)
    assert page.locator("#term-suggest-list").count() == 0, "stale terms kept after reply"
    assert len(calls) == 1, "terms refetched without a click"
    assert "추천 용어 보기" in button.inner_text()
    button.click()
    page.wait_for_selector("#term-suggest-list")
    assert len(calls) == 2
    button.click()
    assert page.locator("#term-suggest-list").count() == 0
    assert not errors, errors
    browser.close()
    print(f"Related terms on request only ({shown} shown, max 3), hidden after reply PASS")
