import subprocess

from installer import deps


class Run:
    def __init__(self, code=0):
        self.calls = []
        self.code = code

    def __call__(self, args, **kwargs):
        self.calls.append(args)
        return subprocess.CompletedProcess(args, self.code, "", "uv error" if self.code else "")


def test_already_installed(tmp_path):
    run = Run()
    lines = []
    assert deps.ensure_markitdown(tmp_path, out=lines.append, run=run, which=lambda name: "/x/" + name)
    assert run.calls == []


def test_installs_with_uv(tmp_path):
    run = Run()
    found = {"markitdown": None}
    def which(name):
        return "/x/uv" if name == "uv" else found["markitdown"]
    def fake_run(args, **kwargs):
        found["markitdown"] = "/x/markitdown"
        return run(args, **kwargs)
    lines = []
    assert deps.ensure_markitdown(tmp_path, out=lines.append, run=fake_run, which=which)
    assert run.calls == [["/x/uv", "tool", "install", "markitdown[docx,pdf,pptx,xlsx]"]]
    assert any("markitdown" in line for line in lines)


def test_found_in_uv_bin_dir(tmp_path):
    exe = tmp_path / ".local" / "bin" / deps.EXE
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    assert deps.markitdown_path(tmp_path, which=lambda name: None) == str(exe)


def test_install_failure_warns(tmp_path):
    lines = []
    ok = deps.ensure_markitdown(tmp_path, out=lines.append, run=Run(code=1), which=lambda name: "/x/uv" if name == "uv" else None)
    assert not ok
    assert any("uv error" in line for line in lines)
