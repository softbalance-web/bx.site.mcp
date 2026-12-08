from pathlib import Path

from installer import skill

ROOT = Path(__file__).resolve().parent.parent


def test_install(tmp_path):
    target = skill.install(tmp_path / ".codex" / "skills", ROOT)
    assert target == tmp_path / ".codex" / "skills" / "bx-site-publish-article"
    assert (target / "SKILL.md").read_text(encoding="utf-8").startswith("---\nname: bx-site-publish-article")
    (target / "old.txt").write_text("x")
    skill.install(tmp_path / ".codex" / "skills", ROOT)
    assert not (target / "old.txt").exists()


def test_codex_and_cursor_share_codex_skills(tmp_path, monkeypatch):
    from installer.clients import codex, cursor
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "ch"))
    assert codex.skill_dir(tmp_path) == cursor.skill_dir(tmp_path) == tmp_path / "ch" / "skills"


def test_skill_text_has_commands():
    text = (ROOT / "skills" / "publish-article" / "SKILL.md").read_text(encoding="utf-8")
    assert '$env:USERPROFILE\\.bx-site-mcp' in text
    assert "~/.bx-site-mcp/scripts/prepare_article.py" in text
    assert "pip install" not in text
