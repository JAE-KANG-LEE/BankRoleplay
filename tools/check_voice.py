"""Run against a local test server with a disposable database.

Customer voice in the browser, with a scripted speech engine:
- Korean voices that load late are waited for; a voice whose name gives no
  gender (Google 한국의) is used instead of falling back to subtitles.
- Device voices are matched to the customer's gender, and each customer keeps
  their own pitch and rate even with a single Korean voice.
- The wave shows only while the customer speaks; replay, a reply and a late
  "interrupted" from the cancelled line never overlap or switch it off.
- A server speech failure falls straight back to the device voice, and a
  "do not retry" answer stops asking the server for this visit.
"""
import io
import json
import os
import sys
import wave

from playwright.sync_api import sync_playwright

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000

FAKE_ENGINE = """
(() => {
  const log = (window.__speech = { spoken: [], cancels: 0 });
  const voices = [];
  class Synth extends EventTarget {
    constructor() { super(); this.speaking = false; this.pending = false; this.current = null; }
    getVoices() { return voices.slice(); }
    speak(u) {
      log.spoken.push({ text: u.text, voice: u.voice && u.voice.name, pitch: u.pitch, rate: u.rate });
      this.current = u; this.speaking = true;
      setTimeout(() => {
        if (this.current !== u) return;
        u.onstart && u.onstart({});
        u._end = setTimeout(() => {
          if (this.current !== u) return;
          this.current = null; this.speaking = false;
          u.onend && u.onend({});
        }, window.__lineMs || 1500);
      }, 30);
    }
    cancel() {
      log.cancels++;
      const u = this.current;
      this.current = null; this.speaking = false;
      // Real engines report the cut line late, after the next one started.
      if (u) { clearTimeout(u._end); setTimeout(() => u.onerror && u.onerror({ error: "interrupted" }), 150); }
    }
  }
  const synth = new Synth();
  Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true });
  window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  window.__addVoices = (list) => {
    voices.push(...list.map((name) => ({ name, lang: "ko-KR", voiceURI: name, localService: false, default: false })));
    synth.dispatchEvent(new Event("voiceschanged"));
  };
})();
"""


def silent_wav(seconds=0.6):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * int(8000 * seconds))
    return buffer.getvalue()


with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.environ.get("BROWSER_BIN"),
        args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"],
    )
    page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page.set_default_timeout(8000)
    errors, speech_calls = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda d: d.accept())
    page.on("request", lambda r: r.url.endswith("/speech") and speech_calls.append(r.url))
    page.add_init_script(FAKE_ENGINE)
    page.goto(f"http://127.0.0.1:{port}/")
    vm = "document.querySelector('#app')._vnode.component.proxy"

    def idle():  # nothing playing, loading or about to start
        page.wait_for_function(
            f"!{vm}.speaking && !{vm}.speechPending && !speechSynthesis.speaking", timeout=5000
        )

    # 1. Voices arrive after the customer sits down: wait, then speak.
    page.locator(".quickbar button").nth(1).click()  # 발표 시연
    page.locator(".call-sheet>.solid").click()
    page.wait_for_selector("textarea:enabled")
    page.wait_for_timeout(400)
    assert page.evaluate("window.__speech.spoken.length") == 0
    page.evaluate("window.__addVoices(['Google 한국의'])")
    page.wait_for_function("window.__speech.spoken.length === 1", timeout=3000)
    first = page.evaluate("window.__speech.spoken[0]")
    assert first["voice"] == "Google 한국의", first
    notice = page.locator(".voice-status")
    assert not notice.count() or "자막" not in notice.text_content(), notice.text_content()

    # 2. The wave is on only while the line is spoken.
    page.wait_for_selector(".stage.playing .eq")
    page.wait_for_selector(".stage .eq", state="detached", timeout=4000)
    assert page.evaluate(f"{vm}.speaking") is False

    # 3. Replay twice: the first press plays, a press while speaking stops,
    #    and the late "interrupted" of a cut line never stops the next one.
    replay = page.locator(".stage .between button").nth(1)
    replay.click()
    page.wait_for_selector(".stage .eq")
    replay.click()  # 정지
    page.wait_for_selector(".stage .eq", state="detached")
    replay.click()
    page.wait_for_selector(".stage .eq")
    # A setting change cuts the line and starts it again at once.
    page.evaluate(f"{vm}.stop(); {vm}.playLast(true)")
    page.wait_for_selector(".stage .eq")
    page.wait_for_timeout(500)  # past the late onerror of the cut line
    assert page.locator(".stage .eq").count() == 1, "wave switched off by an old line"

    # 4. Sending a reply cuts the current line before the customer answers.
    cancels = page.evaluate("window.__speech.cancels")
    count = page.evaluate("window.__speech.spoken.length")
    page.fill("textarea", "어떤 연락을 받으셨는지 여쭤봐도 될까요?")
    page.locator(".compose .solid").click()
    page.wait_for_function(f"window.__speech.cancels > {cancels}")
    page.wait_for_function(f"window.__speech.spoken.length > {count}", timeout=6000)
    spoken = page.evaluate("window.__speech.spoken")
    assert spoken[-1]["text"] != spoken[0]["text"], "customer answer not spoken"

    # 5. One unknown-gender voice: this male customer leans low; the pitch and
    #    rate stay inside the per-customer ranges.
    tone = page.evaluate(f"{vm}.client.voice")
    assert tone["gender"] == "male" and set(tone) == {"gender", "rate", "pitch", "server"}, tone
    last = spoken[-1]
    assert 0.88 <= last["pitch"] < tone["pitch"], (last, tone)
    assert abs(last["rate"] - tone["rate"] * page.evaluate(f"{vm}.pace")) < 1e-9, (last, tone)

    # 6. Gender matching by voice name, and never "no voice" while a Korean
    #    voice exists.
    picks = page.evaluate(
        f"""(() => {{
          const vm = {vm};
          const v = (name) => ({{ name, lang: "ko-KR", voiceURI: name }});
          const sunhi = v("Microsoft SunHi Online (Natural) - Korean (Korea)");
          const injoon = v("Microsoft InJoon Online (Natural) - Korean (Korea)");
          const hyunsu = v("Microsoft Hyunsu Online (Natural) - Korean (Korea)");
          const google = v("Google 한국의");
          const pick = (list, face, gender) => {{ vm.voices = list; return vm.voiceFor(face, gender)?.name || null; }};
          const out = {{
            man: pick([sunhi, google, injoon], 1, "male"),
            woman: pick([injoon, sunhi, google], 0, "female"),
            secondMan: pick([sunhi, injoon, hyunsu], 3, "male"),
            onlyFemale: pick([sunhi], 5, "male"),
            none: pick([], 2, "female"),
          }};
          vm.loadVoices();
          return out;
        }})()"""
    )
    assert "InJoon" in picks["man"], picks
    assert "SunHi" in picks["woman"], picks
    assert "Hyunsu" in picks["secondMan"], picks  # another man, another voice
    assert "SunHi" in picks["onlyFemale"], picks
    assert picks["none"] is None, picks

    # 6b. Real device lists: only the best tier is used, never mixed.
    real = page.evaluate(
        f"""(() => {{
          const vm = {vm};
          const v = (name, localService) => ({{ name, lang: "ko-KR", voiceURI: name, localService }});
          const heami = v("Microsoft Heami - Korean (Korean)", true);
          const lists = {{
            edge: [v("Microsoft InJoon Online (Natural) - Korean (Korea)", false),
                   v("Microsoft SunHi Online (Natural) - Korean (Korea)", false), heami],
            chrome: [heami, v("Google 한국의", false)],
            windows: [heami],
          }};
          const out = {{}};
          for (const [key, list] of Object.entries(lists)) {{
            vm.voices = list;
            out[key] = [0, 1, 2, 3, 4, 5, 6, 7].map((face) => vm.voiceFor(face).name);
          }}
          vm.loadVoices();
          return out;
        }})()"""
    )
    women, men = real["edge"][0::2], real["edge"][1::2]
    assert all("SunHi" in n for n in women) and all("InJoon" in n for n in men), real
    assert all(n == "Google 한국의" for n in real["chrome"]), real
    assert all("Heami" in n for n in real["windows"]), real

    # 7. Server voice: audio plays with the wave on; a failure falls back at
    #    once; "retry": false keeps this visit on the device voice.
    page.evaluate("window.__lineMs = 300")
    idle()
    page.route("**/speech", lambda r: r.fulfill(status=200, content_type="audio/wav", body=silent_wav()))
    page.evaluate(f"{vm}.cloudSpeech = true")
    before = len(speech_calls)
    spoken_before = page.evaluate("window.__speech.spoken.length")
    page.evaluate(f"{vm}.playLast(true)")
    page.wait_for_selector(".stage .eq")
    page.wait_for_selector(".stage .eq", state="detached", timeout=4000)
    assert len(speech_calls) == before + 1
    assert page.evaluate("window.__speech.spoken.length") == spoken_before, "server audio not played"

    page.unroute("**/speech")
    failure = dict(error="서버 음성이 늦어 기기 음성으로 읽어 드려요.", fallback="device", retry=True)
    page.route("**/speech", lambda r: r.fulfill(status=504, content_type="application/json", body=json.dumps(failure)))
    idle()
    page.evaluate(f"{vm}.playLast(true)")
    page.wait_for_function(f"window.__speech.spoken.length === {spoken_before + 1}")
    assert "기기 음성" in page.locator(".voice-status").text_content()
    assert page.evaluate(f"{vm}.cloudPaused") is False

    page.unroute("**/speech")
    failure = dict(error="서버 음성이 설정되지 않아 기기 음성으로 읽어 드려요.", fallback="device", retry=False)
    page.route("**/speech", lambda r: r.fulfill(status=503, content_type="application/json", body=json.dumps(failure)))
    idle()
    page.evaluate(f"{vm}.playLast(true)")
    page.wait_for_function(f"window.__speech.spoken.length === {spoken_before + 2}")
    assert page.evaluate(f"{vm}.cloudPaused") is True
    calls = len(speech_calls)
    idle()
    page.evaluate(f"{vm}.playLast(true)")
    page.wait_for_function(f"window.__speech.spoken.length === {spoken_before + 3}")
    assert len(speech_calls) == calls, "asked the server again after retry: false"

    # 8. Leaving the desk stops the voice.
    page.evaluate("window.__lineMs = 3000")
    idle()
    page.evaluate(f"{vm}.playLast(true)")
    page.wait_for_selector(".stage .eq")
    cancels = page.evaluate("window.__speech.cancels")
    page.evaluate(f"{vm}.go('home')")
    assert page.evaluate("window.__speech.cancels") > cancels
    assert page.evaluate(f"{vm}.speaking") is False

    assert not errors, errors
    browser.close()
print("Late voices, gender match, per-customer tone, no overlap, server fallback PASS")
