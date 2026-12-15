"""Use only against a disposable local instance. Creates and removes guest shifts."""

from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from urllib.request import build_opener, HTTPCookieProcessor, Request
from urllib.error import HTTPError
from threading import Barrier
import json, sys

base = "http://127.0.0.1:" + str(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
peers = 8
gate = Barrier(peers, timeout=20)
ids = [None] * peers


def run(i):
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    opener.open(base + "/", timeout=20).read()
    csrf = next(c.value for c in jar if c.name == "csrftoken")

    def call(route, data=None):
        req = Request(
            base + "/api/" + route,
            data=None if data is None else json.dumps(data).encode(),
            headers={"X-CSRFToken": csrf, "Content-Type": "application/json"},
        )
        with opener.open(req, timeout=30) as f:
            return json.load(f)

    gate.wait()
    s = call("shifts", dict(mode="demo"))
    ids[i] = s["id"]
    path = "shifts/" + s["id"] + "/"
    gate.wait()
    s = call(
        path + "message",
        dict(revision=0, text=f"테스트 {i}번. 어떤 연락을 받으셨어요?"),
    )
    assert call("state")["active"]["case"]["events"][1]["text"].startswith(
        f"테스트 {i}번."
    )
    try:
        call("read/" + ids[(i + 1) % peers] + "/materials")
        raise AssertionError("Other guest data was returned")
    except HTTPError as e:
        assert e.code == 404
    gate.wait()
    s = call(path + "finish", dict(revision=s["revision"]))
    call(path + "discard", dict(op="stop", revision=s["revision"]))
    assert len(call("state")["history"]) == 1
    call(path + "discard", dict(op="delete"))
    assert not call("state")["history"]
    return i


if __name__ == "__main__":
    with ThreadPoolExecutor(peers) as pool:
        assert len(list(pool.map(run, range(peers)))) == len(set(ids)) == peers
    print("8/8 independent guests completed. Cross-session access denied.")
