import json
from urllib.error import URLError

import pytest

from installer.probe import ProbeError, SiteInfo, probe

URL = "https://example.ru/mcp/"


def rpc(result):
    return (200, "application/json", json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}, ensure_ascii=False))


INIT = rpc({"serverInfo": {"name": "softbalance.remote.ai: sbarenda dev", "version": "1.6.0"}, "instructions": "Сайт sbarenda dev (https://example.ru), тестовый."})
CALL = rpc({"content": [
    {"type": "text", "text": "Сайт: sbarenda dev (тестовый)"},
    {"type": "text", "text": json.dumps([{"id": 44, "name": "Блог"}], ensure_ascii=False)},
]})


class Fake:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, url, headers, body):
        self.calls.append((url, headers, json.loads(body)))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_probe_ok():
    post = Fake(INIT, CALL)
    info = probe(URL, "tok", post=post, sleep=lambda s: None)
    assert info == SiteInfo("sbarenda dev", False, "1.6.0", ["Блог"])
    for url, headers, body in post.calls:
        assert url == URL
        assert headers["X-Remote-Ai-Token"] == "tok"
        assert "Authorization" not in headers
    assert post.calls[0][2]["method"] == "initialize"
    call = post.calls[1][2]
    assert call["method"] == "tools/call"
    assert call["params"]["name"] == "bitrix_list_iblocks"
    assert call["params"]["arguments"]["userRequest"] == "Проверка подключения установщиком bx.site.mcp"


def test_probe_prod():
    call = rpc({"content": [{"type": "text", "text": "Сайт: sbarenda.ru (боевой)"}, {"type": "text", "text": "[]"}]})
    info = probe(URL, "tok", post=Fake(INIT, call), sleep=lambda s: None)
    assert info.prod is True
    assert info.iblocks == []


def test_probe_old_module():
    old = rpc({"serverInfo": {"name": "softbalance.remote.ai", "version": "1.5.1"}})
    with pytest.raises(ProbeError, match="1.6.0"):
        probe(URL, "tok", post=Fake(old), sleep=lambda s: None)


def test_probe_rpc_error_message():
    denied = (403, "application/json", json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32001, "message": "Неверный токен"}}, ensure_ascii=False))
    with pytest.raises(ProbeError, match="Неверный токен"):
        probe(URL, "tok", post=Fake(denied), sleep=lambda s: None)


def test_probe_html_answer():
    html = (403, "text/html; charset=UTF-8", "<html><body>Forbidden</body></html>")
    with pytest.raises(ProbeError) as error:
        probe(URL, "tok", post=Fake(html), sleep=lambda s: None)
    assert "HTTP 403" in str(error.value)
    assert "<html" not in str(error.value)


def test_probe_network_error():
    with pytest.raises(ProbeError, match="не отвечает"):
        probe(URL, "tok", post=Fake(URLError("timeout")), sleep=lambda s: None)


def test_probe_event_stream():
    stream = (200, "text/event-stream", "event: message\ndata: " + INIT[2] + "\n\n")
    info = probe(URL, "tok", post=Fake(stream, CALL), sleep=lambda s: None)
    assert info.title == "sbarenda dev"


def test_token_inner_space_rejected_without_echo():
    post = Fake()
    with pytest.raises(ProbeError) as error:
        probe(URL, "ab c", post=post, sleep=lambda s: None)
    assert "ab c" not in str(error.value)
    assert post.calls == []


def test_token_edges_trimmed():
    post = Fake(INIT, CALL)
    probe(URL, " abc\n", post=post, sleep=lambda s: None)
    assert post.calls[0][1]["X-Remote-Ai-Token"] == "abc"


def test_redirect_not_followed_and_reported():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from installer.probe import _http_post

    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(self.headers.get("X-Remote-Ai-Token"))
            self.send_response(301)
            self.send_header("Location", "https://www.example.ru/mcp/")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(ProbeError) as error:
            _http_post("http://127.0.0.1:%d/mcp/" % server.server_port, {"X-Remote-Ai-Token": "tok"}, "{}")
    finally:
        server.shutdown()
    assert "https://www.example.ru/mcp/" in str(error.value)
    assert seen == ["tok"]


def test_http_exception_is_probe_error():
    from http.client import IncompleteRead
    with pytest.raises(ProbeError):
        probe(URL, "tok", post=Fake(IncompleteRead(b"")), sleep=lambda s: None)


def test_scalar_iblocks_payload():
    call = rpc({"content": [{"type": "text", "text": "Сайт: x (тестовый)"}, {"type": "text", "text": "5"}]})
    assert probe(URL, "tok", post=Fake(INIT, call), sleep=lambda s: None).iblocks == []


def test_token_problem_names_ctrl_v_and_empty():
    for value, part in (("", "не введён"), ("\x16", "Ctrl+V"), ("ab\x16", "Ctrl+V")):
        with pytest.raises(ProbeError) as error:
            probe(URL, value, post=Fake(), sleep=lambda s: None)
        assert part in str(error.value)


def test_token_problem_lists_kinds_without_echo():
    with pytest.raises(ProbeError) as error:
        probe(URL, "abcж d\x07", post=Fake(), sleep=lambda s: None)
    text = str(error.value)
    assert "7 симв." in text and "кириллица" in text and "пробел" in text and "U+0007" in text
    assert "abc" not in text


def test_token_invisible_chars_dropped():
    post = Fake(INIT, CALL)
    probe(URL, "\ufeffab\u200bc", post=post, sleep=lambda s: None)
    assert post.calls[0][1]["X-Remote-Ai-Token"] == "abc"
