import pytest

from installer.keys import env_name, key_from_host, normalize_url


@pytest.mark.parametrize("host,key", [
    ("sbarenda.ru", "sbarenda"),
    ("www.sbarenda.ru", "sbarenda"),
    ("dev.sbarenda.ru", "sbarenda-dev"),
    ("test2.shop.example.com", "example-test2-shop"),
    ("SBARENDA.RU", "sbarenda"),
    ("sb_test.example.ru", "example-sb-test"),
])
def test_key_from_host(host, key):
    assert key_from_host(host) == key


def test_env_name():
    assert env_name("sbarenda-dev") == "SB_RA_TOKEN_SBARENDA_DEV"


@pytest.mark.parametrize("raw,url", [
    ("sbarenda.ru", "https://sbarenda.ru/mcp/"),
    ("https://sbarenda.ru/mcp", "https://sbarenda.ru/mcp/"),
    ("https://sbarenda.ru/", "https://sbarenda.ru/mcp/"),
    ("  https://sbarenda.ru/mcp/  ", "https://sbarenda.ru/mcp/"),
    ("https://Sbarenda.RU", "https://sbarenda.ru/mcp/"),
])
def test_normalize_url(raw, url):
    assert normalize_url(raw) == url


@pytest.mark.parametrize("raw", ["http://sbarenda.ru", "", "https://", "ftp://x.ru"])
def test_normalize_url_rejects(raw):
    with pytest.raises(ValueError):
        normalize_url(raw)


@pytest.mark.parametrize("title,host,key", [
    ("sbarenda dev", "sbarenda-test.sb-oir.ru", "sbarenda-dev"),
    ("sbarenda.ru", "sbarenda.ru", "sbarenda"),
    ("www.example.ru", "x.ru", "example"),
    ("Сайт СофтБаланс", "sb-vnedr.ru", "sb-vnedr"),
    ("", "dev.sbarenda.ru", "sbarenda-dev"),
    ("My Shop: Dev!", "a.ru", "my-shop-dev"),
])
def test_key_suggestion(title, host, key):
    from installer.keys import key_suggestion
    assert key_suggestion(title, host) == key
