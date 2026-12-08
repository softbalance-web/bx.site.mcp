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
