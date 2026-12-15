"""Optional Playwright checks against an isolated local test database."""

import os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as driver:
    b = driver.chromium.launch(
        executable_path=os.environ.get("BROWSER_BIN"), args=["--no-sandbox"]
    )
    t = b.new_page(viewport={"width": 1440, "height": 900})
    t.set_default_timeout(6000)
    errors = []
    t.on("pageerror", lambda e: errors.append(str(e)))
    t.on("dialog", lambda d: d.accept())
    t.add_init_script(
        """class FakeMic{start(){setTimeout(()=>{this.onerror?.({error:'no-speech'});this.onend?.()},150)}stop(){}abort(){}} window.SpeechRecognition=FakeMic;"""
    )

    def hit(s):
        t.locator(s).first.click()

    def wait(s):
        t.locator(s).first.wait_for()

    def snap(s):
        t.wait_for_timeout(550)
        if os.environ.get("PREVIEW_DIR"):
            t.screenshot(
                path=str(Path(os.environ["PREVIEW_DIR"]) / (s + ".png")), full_page=True
            )

    def accept():
        wait(".waiting-counter")
        hit(".waiting-counter")
        wait("textarea:enabled")

    def send(text):
        t.fill("textarea", text)
        hit(".compose .solid")
        t.wait_for_function("document.querySelector('textarea')?.value===''")

    def choose():
        hit(".suggest button")
        hit(".compose .solid")
        t.wait_for_function("document.querySelector('textarea')?.value===''")

    def finish():
        hit(".finish")
        hit(".compose .solid")

    t.goto(
        "http://127.0.0.1:" + str(int(sys.argv[1]) if len(sys.argv) > 1 else 8000) + "/"
    )
    wait(".hero")
    hit(".hero .start")
    hit(".tour .between button")
    snap("guide")
    t.locator(".call-sheet select").nth(0).select_option(label="8명")
    t.locator(".call-sheet select").nth(1).select_option(label="어려움")
    hit(".call-sheet>.solid")
    accept()
    assert t.locator(".counter-dots i").count() == 8
    hit(".hint-side>button")
    wait("#coach-panel h3")
    hit("#coach-panel summary")
    hit(".compose .soft")
    t.get_by_text("마이크 다시 시도", exact=False).first.wait_for()
    assert t.locator("#coach-panel details").get_attribute("open") is not None
    t.fill("textarea", "새로고침 테스트")
    t.reload()
    hit(".hero .start")
    wait("textarea")
    assert t.input_value("textarea") == "새로고침 테스트"
    hit("nav button:nth-child(2)")
    assert t.locator(".grid .record:enabled").count() >= 10
    hit(".grid .record")
    hit(".call-sheet>.solid")
    accept()
    assert not t.input_value("textarea")
    hit(".manage .danger")
    hit(".saved .soft")
    wait("textarea")
    assert t.input_value("textarea") == "새로고침 테스트"
    prev = t.locator(".identity h2").inner_text()
    hit(".manage button:nth-child(3)")
    accept()
    assert (
        not t.input_value("textarea") and prev != t.locator(".identity h2").inner_text()
    )
    hit(".manage button:nth-child(2)")
    wait(".saved")
    hit(".quickbar button:nth-child(2)")
    hit(".call-sheet>.solid")
    accept()
    t.set_viewport_size({"width": 1366, "height": 768})
    snap("small")
    print("1366 x 768 - finish button", t.locator(".finish").bounding_box())
    t.set_viewport_size({"width": 1600, "height": 1000})
    hit(".hint-side>button")
    wait("#coach-panel h3")
    hit("#coach-panel summary")
    snap("preview")
    # The glossary search is open by default at the desk.
    assert t.locator(".lexicon").evaluate("d => d.open")
    t.fill(".lexicon input", "금리")
    assert t.locator(".lexicon b").count() >= 3
    t.fill(".lexicon input", "")
    hit(".hint-side>button")
    t.route(
        "**/message",
        lambda route: route.fulfill(status=502, json={"error": "응답 지연 테스트"}),
        times=1,
    )
    hit(".suggest button")
    pending = t.input_value("textarea")
    hit(".compose .solid")
    wait(".recover")
    assert t.input_value("textarea") == pending
    hit(".recover .soft")
    t.wait_for_function("document.querySelector('textarea')?.value===''")
    for _ in range(2):
        choose()
    wait("img.face[src$='1-2.webp']")
    assert "이해 확인" in t.locator(".reading").inner_text()
    snap("success")
    finish()
    accept()
    for _ in range(3):
        choose()
    finish()
    wait(".view-report")
    assert t.locator("details.result").count() >= 8
    snap("report")
    hit(".result .soft")
    wait("textarea")
    send("어떤 연락을 받고 오셨어요?")
    finish()
    wait(".comparison")
    hit("nav button:nth-child(3)")
    hit(".history-entry .danger")
    t.wait_for_function("document.querySelectorAll('.history-entry').length===1")
    hit(".login")
    hit("dialog form .between button")
    user = "desk" + str(time.time_ns())
    t.fill("input[autocomplete=username]", user)
    for i in (0, 1):
        t.locator("dialog input[type=password]").nth(i).fill("TestBank2468!")
    hit("dialog .solid")
    t.wait_for_function(
        "document.querySelector('.login').textContent.includes('로그아웃')"
    )
    hit(".login")
    t.wait_for_function("document.querySelector('.login').textContent==='로그인'")
    assert not errors, errors
    print(
        "PASS - desktop consultation, simulated microphone failure and retry, refresh, practice, swap, demo, simulated HTTP error, report, replay, deletion, sign up and logout"
    )
    b.close()
