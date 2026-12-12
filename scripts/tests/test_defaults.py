"""prepare_article.py: настройки по умолчанию (~/.bx-site-mcp) — без сети."""
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "prepare_article.py"


def run(home: Path, article: Path, env_extra: dict | None = None, site: str = "s"):
    env = {k: v for k, v in os.environ.items() if not k.startswith("SB_RA_TOKEN_") and k != "SB_REMOTE_AI_CONFIG"}
    env["HOME"] = str(home)
    env["USERPROFILE"] = str(home)
    env.update(env_extra or {})
    return subprocess.run([sys.executable, str(SCRIPT), "--site", site, str(article)], env=env, capture_output=True, text=True, timeout=60)


def make(tmp_path: Path, env_line: str | None = None) -> tuple[Path, Path]:
    home = tmp_path / "home"
    root = home / ".bx-site-mcp"
    root.mkdir(parents=True)
    (root / "sites.json").write_text(json.dumps({"sites": {"s": {"title": "Сайт", "uploadUrl": "https://example.ru/mcp/upload/", "tokenEnv": "SB_RA_TOKEN_S"}}}), encoding="utf-8")
    if env_line is not None:
        (root / "env").write_text(env_line + "\n", encoding="utf-8")
    article = tmp_path / "a.md"
    article.write_text("Текст без картинок\n", encoding="utf-8")
    return home, article


def test_default_config_path(tmp_path):
    home, article = make(tmp_path)
    result = run(home, article, {"SB_RA_TOKEN_S": "abc"})
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["site"] == "Сайт"


def test_default_config_missing(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    article = tmp_path / "a.md"
    article.write_text("x\n", encoding="utf-8")
    result = run(home, article)
    assert result.returncode != 0
    assert "sites.json" in (result.stderr + result.stdout)


def test_token_from_env_file(tmp_path):
    home, article = make(tmp_path, "SB_RA_TOKEN_S=fromfile")
    result = run(home, article)
    assert result.returncode == 0, result.stderr


def test_env_var_wins_over_file(tmp_path):
    home, article = make(tmp_path, "SB_RA_TOKEN_S=bad token")
    result = run(home, article, {"SB_RA_TOKEN_S": "good"})
    assert result.returncode == 0, result.stderr


def test_no_token_anywhere(tmp_path):
    home, article = make(tmp_path)
    result = run(home, article)
    assert result.returncode != 0
    assert "SB_RA_TOKEN_S" in (result.stderr + result.stdout)


def test_legacy_suite():
    """Прежние проверки скрипта (заглушка /mcp/upload/), формат ok / not ok."""
    result = subprocess.run([sys.executable, "-I", "tests/check_prepare_article.py"], cwd=SCRIPT.parent, capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]


def test_output_has_faq_seo_name(tmp_path):
    home, article = make(tmp_path, "SB_RA_TOKEN_S=t")
    article.write_text("# Заголовок\n\nТекст.\n\n## FAQ\n\n### Вопрос?\n\nДа, можно.\n\n## SEO\n\nTitle: Т\n", encoding="utf-8")
    out = json.loads(run(home, article).stdout)
    assert out["name"] == "Заголовок" and out["seo"] == {"title": "Т"}
    assert out["faq"] == [{"question": "Вопрос?", "answer": "Да, можно."}]
    assert "Вопрос?" not in Path(out["markdown"]).read_text(encoding="utf-8")
    assert "Вопрос?" in Path(out["fullMarkdown"]).read_text(encoding="utf-8")
    assert "faq" in out["next"] and "seo" in out["next"]


def test_next_mentions_fallback_when_faq(tmp_path):
    home, article = make(tmp_path, "SB_RA_TOKEN_S=t")
    article.write_text("# З\n\nТекст.\n\n## FAQ\n\n### Вопрос?\n\nДа, можно.\n", encoding="utf-8")
    out = json.loads(run(home, article).stdout)
    assert "FAQ: записано" in out["next"] and ".cloud.full.md" in out["next"]


def test_no_faq_seo(tmp_path):
    home, article = make(tmp_path, "SB_RA_TOKEN_S=t")
    out = json.loads(run(home, article).stdout)
    assert out["faq"] == [] and out["seo"] == {}
    assert "FAQ: записано" not in out["next"]


def test_next_no_empty_name_without_h1(tmp_path):
    home, article = make(tmp_path, "SB_RA_TOKEN_S=t")
    out = json.loads(run(home, article).stdout)
    assert out["name"] == ""
    assert "`name` — в `NAME`" not in out["next"] and "name` пуст" in out["next"]


def test_next_sends_name_with_h1(tmp_path):
    home, article = make(tmp_path, "SB_RA_TOKEN_S=t")
    article.write_text("# Заг\n\nТекст.\n", encoding="utf-8")
    out = json.loads(run(home, article).stdout)
    assert "`name` — в `NAME`" in out["next"]
