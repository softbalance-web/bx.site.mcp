"""prepare_article.py + markitdown: конвертация Word, PDF и прочего (markitdown подменён скриптом, сайт — заглушка)."""
import base64
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parent.parent / "prepare_article.py"


def png() -> str:
    buffer = BytesIO()
    Image.new("RGB", (40, 30), (0, 0, 200)).save(buffer, "PNG")
    return base64.b64encode(buffer.getvalue()).decode()


@pytest.fixture
def stub():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"url": "https://example.test/u/%d.png" % len(seen), "site": "S", "prod": False}).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/mcp/upload/" % server.server_port, seen
    server.shutdown()


def fake_markitdown(tmp_path: Path, output: str, code: int = 0) -> Path:
    log = tmp_path / "md-args.json"
    exe = tmp_path / "fake-markitdown.py"
    exe.write_text(
        "import json, sys\n"
        f"open({str(log)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
        f"sys.stdout.write({output!r})\n"
        f"sys.stderr.write('md failed' if {code} else '')\n"
        f"sys.exit({code})\n",
        encoding="utf-8",
    )
    return exe


def run(tmp_path, article: Path, upload: str, markitdown: Path | None):
    home = tmp_path / "home"
    (home / ".bx-site-mcp").mkdir(parents=True, exist_ok=True)
    (home / ".bx-site-mcp" / "sites.json").write_text(json.dumps({"sites": {"s": {"title": "S", "uploadUrl": upload, "tokenEnv": "SB_RA_TOKEN_S"}}}), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "SB_REMOTE_AI_CONFIG"}
    env.update(HOME=str(home), USERPROFILE=str(home), SB_RA_TOKEN_S="tok", PATH=os.path.dirname(sys.executable))
    if markitdown is not None:
        env["BX_MARKITDOWN"] = f"{sys.executable} {markitdown}"
    else:
        env["BX_MARKITDOWN"] = str(tmp_path / "no-such-markitdown")
    return subprocess.run([sys.executable, str(SCRIPT), "--site", "s", str(article)], env=env, capture_output=True, text=True, timeout=60)


def test_docx_images_from_data_uris(tmp_path, stub):
    upload, seen = stub
    article = tmp_path / "статья.docx"
    article.write_bytes(b"x")
    md = fake_markitdown(tmp_path, f"# Заголовок\n\nТекст.\n\n![схема](data:image/png;base64,{png()})\n")
    result = run(tmp_path, article, upload, md)
    assert result.returncode == 0, result.stderr
    assert json.loads((tmp_path / "md-args.json").read_text()) == ["--keep-data-uris", str(article)]
    text = (tmp_path / "статья.cloud.md").read_text(encoding="utf-8")
    assert "# Заголовок" not in text  # H1 уходит в name
    assert "![схема](https://example.test/u/1.png)" in text
    assert "data:image" not in text
    assert len(seen) == 1


def test_markitdown_missing(tmp_path, stub):
    article = tmp_path / "a.docx"
    article.write_bytes(b"x")
    result = run(tmp_path, article, stub[0], None)
    assert result.returncode != 0
    assert "markitdown" in result.stderr and "установщик" in result.stderr
    assert "Traceback" not in result.stderr


def test_markitdown_error(tmp_path, stub):
    article = tmp_path / "a.docx"
    article.write_bytes(b"x")
    result = run(tmp_path, article, stub[0], fake_markitdown(tmp_path, "", code=2))
    assert result.returncode != 0
    assert "md failed" in result.stderr
    assert "Traceback" not in result.stderr


def test_pdf_warns_images_not_transferred(tmp_path, stub):
    article = tmp_path / "a.pdf"
    article.write_bytes(b"x")
    result = run(tmp_path, article, stub[0], fake_markitdown(tmp_path, "Текст PDF\n"))
    assert result.returncode == 0, result.stderr
    warnings = json.loads(result.stdout)["warnings"]
    assert any("PDF" in w for w in warnings)


def test_pptx_accepted(tmp_path, stub):
    article = tmp_path / "a.pptx"
    article.write_bytes(b"x")
    result = run(tmp_path, article, stub[0], fake_markitdown(tmp_path, "## Слайд 1\n"))
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["warnings"] == []


def test_empty_conversion(tmp_path, stub):
    article = tmp_path / "a.docx"
    article.write_bytes(b"x")
    result = run(tmp_path, article, stub[0], fake_markitdown(tmp_path, "  \n"))
    assert result.returncode != 0
    assert "нет текста" in result.stderr


def test_image_count_and_next_step(tmp_path, stub):
    article = tmp_path / "a.docx"
    article.write_bytes(b"x")
    data = png()
    output = f"Текст\n\n![один](data:image/png;base64,{data})\n\n![два](data:image/png;base64,{data})\n"
    result = run(tmp_path, article, stub[0], fake_markitdown(tmp_path, output))
    assert result.returncode == 0, result.stderr
    answer = json.loads(result.stdout)
    assert answer["imageCount"] == 2
    assert "Картинок в тексте: 2" in answer["next"] and "a.cloud.md" in answer["next"]


def test_next_step_without_images(tmp_path, stub):
    article = tmp_path / "a.docx"
    article.write_bytes(b"x")
    result = run(tmp_path, article, stub[0], fake_markitdown(tmp_path, "Только текст\n"))
    assert result.returncode == 0, result.stderr
    answer = json.loads(result.stdout)
    assert answer["imageCount"] == 0
    assert "Картинок в статье нет" in answer["next"]
