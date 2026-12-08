from pathlib import Path

from installer import skill

ROOT = Path(__file__).resolve().parent.parent


def test_install(tmp_path, monkeypatch):
    monkeypatch.delenv("CODEX_HOME", raising=False)
    target = skill.install(tmp_path, ROOT)
    assert target == tmp_path / ".codex" / "skills" / "bx-site-publish-article"
    assert (target / "SKILL.md").read_text(encoding="utf-8").startswith("---\nname: bx-site-publish-article")
    (target / "old.txt").write_text("x")
    skill.install(tmp_path, ROOT)
    assert not (target / "old.txt").exists()


def test_install_codex_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "ch"))
    assert skill.install(tmp_path, ROOT) == tmp_path / "ch" / "skills" / "bx-site-publish-article"


def test_skill_text_has_commands():
    text = (ROOT / "skills" / "publish-article" / "SKILL.md").read_text(encoding="utf-8")
    assert '$env:USERPROFILE\\.bx-site-mcp' in text
    assert "~/.bx-site-mcp/scripts/prepare_article.py" in text
    assert "pip install" not in text
