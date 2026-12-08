import json

from installer import registry


def test_roundtrip(tmp_path):
    assert registry.load(tmp_path) == {}
    registry.put(tmp_path, "sbarenda", "sbarenda.ru", "https://sbarenda.ru/mcp/", "SB_RA_TOKEN_SBARENDA")
    assert registry.load(tmp_path) == {"sbarenda": {"title": "sbarenda.ru", "uploadUrl": "https://sbarenda.ru/mcp/upload/", "tokenEnv": "SB_RA_TOKEN_SBARENDA", "mcpUrl": "https://sbarenda.ru/mcp/"}}


def test_keeps_foreign_keys(tmp_path):
    path = tmp_path / ".bx-site-mcp" / "sites.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"note": "x", "sites": {"old": {"title": "o"}}}), encoding="utf-8")
    registry.put(tmp_path, "s", "S", "https://s.ru/mcp/", "E")
    registry.drop(tmp_path, "old")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["note"] == "x"
    assert list(data["sites"]) == ["s"]
