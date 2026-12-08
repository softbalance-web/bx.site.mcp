"""Тесты prepare_article.py против локальной заглушки /mcp/upload/ (сайты не трогает).

Запуск: uv run pytest (из корня репозитория) или python -I tests/check_prepare_article.py из scripts/
Печатает ok/not ok и «# fail N», код выхода 1 при ошибках.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path

from PIL import Image

SCRIPT = Path(__file__).resolve().parent.parent / "prepare_article.py"
fails = 0


class Stub:
    """Заглушка /mcp/upload/: запоминает запросы, отвечает по очереди статусов (по умолчанию 200)."""

    def __init__(self, site="Заглушка", prod=True):
        self.seen, self.queue = [], []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                stub.seen.append({"name": self.headers.get("X-File-Name"), "token": self.headers.get("X-Remote-Ai-Token"), "body": body})
                status = stub.queue.pop(0) if stub.queue else 200
                self.send_response(status)
                if status == 429:
                    self.send_header("Retry-After", "1")
                self.end_headers()
                answer = {"url": "https://example.test/u/%d.jpg" % len(stub.seen), "site": site, "prod": prod} if status == 200 else {"error": "RATE_LIMITED"}
                self.wfile.write(json.dumps(answer).encode())

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d/mcp/upload/" % self.server.server_port


def check(name, ok, info=""):
    global fails
    print(("ok - " if ok else "not ok - ") + name + ("" if ok else "  [%s]" % info))
    fails += 0 if ok else 1


work = Path(tempfile.mkdtemp(prefix="prepare-article-"))
cfg = work / "cfg.json"


def run(md, config, site="a", env=None):
    article = work / "a.md"
    article.write_text(md, encoding="utf-8")
    cfg.write_text(json.dumps(config), encoding="utf-8")
    full_env = {k: v for k, v in os.environ.items() if not k.startswith("SB_RA_TOKEN_")}
    full_env.update(env or {})
    full_env["SB_REMOTE_AI_CONFIG"] = str(cfg)
    return subprocess.run([sys.executable, str(SCRIPT), "--site", site, str(article)], env=full_env, capture_output=True, text=True, timeout=120)


Image.new("RGB", (40, 30), (0, 0, 200)).save(work / "p.png")
Image.new("RGB", (40, 30), (0, 0, 200)).save(work / "Фото отчёта.jpg")
Image.new("RGB", (40, 30), (0, 0, 200)).save(work / "ёж.jpg")
rotated = Image.new("RGB", (400, 200), (0, 150, 0))
exif = rotated.getexif()
exif[0x0112] = 6
rotated.save(work / "rot.jpg", exif=exif)

one = Stub(site="sbarenda dev", prod=False)
two = Stub(site="Второй", prod=True)
legacy = {"uploadUrl": one.url, "sites": {"a": {"email": "e", "token": "t"}}}

# --- 2026-12-08: кириллица в имени, поворот EXIF, повтор при 429
r = run("![ф](<Фото отчёта.jpg>)\n![e](ёж.jpg)\n", legacy)
check("cyrillic name sent as ascii transliteration", r.returncode == 0 and [s["name"] for s in one.seen] == ["Foto-otcheta.jpg", "ezh.jpg"], r.stderr[-200:] or [s["name"] for s in one.seen])
one.seen.clear()
r = run("![r](rot.jpg)\n", legacy)
size = Image.open(BytesIO(one.seen[0]["body"])).size if one.seen else None
check("EXIF orientation applied (400x200, Orientation=6 -> 200x400)", r.returncode == 0 and size == (200, 400), size)
one.seen.clear()
one.queue[:] = [429, 429]
r = run("![p](p.png)\n", legacy)
check("429 is retried after Retry-After", r.returncode == 0 and len(one.seen) == 3, "rc=%s n=%s" % (r.returncode, len(one.seen)))
one.seen.clear()
one.queue[:] = [429] * 10
r = run("![p](p.png)\n", legacy)
check("429 gives up after limited attempts with clear error", r.returncode == 1 and "Traceback" not in r.stderr and 2 <= len(one.seen) <= 6, "rc=%s n=%s" % (r.returncode, len(one.seen)))
one.queue.clear()

# --- несколько сайтов: свой uploadUrl и tokenEnv
sites = {"sites": {
    "a": {"title": "A", "uploadUrl": one.url, "tokenEnv": "SB_RA_TOKEN_A"},
    "b": {"title": "B", "uploadUrl": two.url, "tokenEnv": "SB_RA_TOKEN_B"},
}}
one.seen.clear()
two.seen.clear()
r = run("![p](p.png)\n", sites, site="b", env={"SB_RA_TOKEN_A": "tokA", "SB_RA_TOKEN_B": "tokB"})
check("per-site upload url", r.returncode == 0 and len(two.seen) == 1 and len(one.seen) == 0, "rc=%s one=%s two=%s %s" % (r.returncode, len(one.seen), len(two.seen), r.stderr[-200:]))
check("token from env", [s["token"] for s in two.seen] == ["tokB"], [s["token"] for s in two.seen])

two.seen.clear()
r = run("![p](p.png)\n", sites, site="b", env={})
check("missing token env", r.returncode == 1 and "SB_RA_TOKEN_B" in r.stderr and "Traceback" not in r.stderr and len(two.seen) == 0, "rc=%s n=%s %s" % (r.returncode, len(two.seen), r.stderr[-200:]))
r = run("![p](p.png)\n", sites, site="b", env={"SB_RA_TOKEN_B": "secret-value"})
check("token value never printed", "secret-value" not in r.stdout + r.stderr)

r = run("![p](p.png)\n", sites, site="b", env={"SB_RA_TOKEN_B": "sec\nret-value"})
check("token with inner newline: clear error, token not printed", r.returncode == 1 and "SB_RA_TOKEN_B" in r.stderr and "Traceback" not in r.stderr and "ret-value" not in r.stdout + r.stderr, r.stderr[-300:])

one.seen.clear()
r = run("![p](p.png)\n", legacy)
check("legacy config", r.returncode == 0 and len(one.seen) == 1 and one.seen[0]["token"] == "t", r.stderr[-200:])

r = run("![p](p.png)\n", sites, site="a", env={"SB_RA_TOKEN_A": "tokA"})
out = json.loads(r.stdout or "{}")
check("site in output", out.get("site") == "sbarenda dev" and out.get("prod") is False, r.stdout[-200:])
r = run("Без картинок.\n", sites, site="a", env={"SB_RA_TOKEN_A": "tokA"})
out = json.loads(r.stdout or "{}")
check("site in output without uploads: title from config", r.returncode == 0 and out.get("site") == "A" and out.get("prod") is None, r.stdout[-200:] + r.stderr[-200:])

print("# fail %d" % fails)
sys.exit(1 if fails else 0)
