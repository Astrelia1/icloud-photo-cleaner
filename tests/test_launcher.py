"""Tests for the one-click launcher (launcher.py / iCloudPhotoCleaner.exe), no downloads."""
import io
import sys
import json
import zipfile
import importlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def L(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    monkeypatch.setenv("PC_HOME_DIR", str(tmp_path / "LocalAppData" / "iCloudPhotoCleaner"))
    monkeypatch.setenv("PC_LANG", "en")
    for m in ("launcher", "i18n", "version"):
        sys.modules.pop(m, None)
    return importlib.import_module("launcher")


def test_selftest(L):
    assert L.selftest() == 0


def test_install_copies_files_and_keeps_user_config(L):
    app = L.install_app()
    for name in L.APP_FILES:
        assert (app / name).read_bytes() == (ROOT / name).read_bytes()
    cfg = L.config_path()
    data = json.loads(cfg.read_text(encoding="utf-8"))
    data["language"] = "tr"
    cfg.write_text(json.dumps(data), encoding="utf-8")
    (app / "analyze.py").write_text("old version")
    L.install_app()                                   # e.g. a newer .exe started
    assert json.loads(cfg.read_text(encoding="utf-8"))["language"] == "tr"
    assert (app / "analyze.py").read_bytes() == (ROOT / "analyze.py").read_bytes()


def test_runtime_setup_with_fake_downloads(L, monkeypatch, tmp_path):
    """Simulates the first start: python zip + get-pip + packages (no network)."""
    fake_zip = io.BytesIO()
    with zipfile.ZipFile(fake_zip, "w") as z:
        z.writestr("python.exe", "fake")
        z.writestr("python312._pth", "python312.zip\n.\n# import site\n")
    payload = fake_zip.getvalue()
    calls = []

    def fake_download(url, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload if url.endswith(".zip") else b"print('get-pip')")
        calls.append(("download", url))

    monkeypatch.setattr(L, "download", fake_download)
    monkeypatch.setattr(L.subprocess, "run", lambda cmd, check=False: calls.append(("run", cmd[1:])))
    monkeypatch.delenv("PC_RUNTIME_PYTHON", raising=False)
    monkeypatch.setattr(L, "PY_EMBED_SHA256", __import__("hashlib").sha256(payload).hexdigest())

    L.install_app()
    L.ensure_runtime()
    pth = (L.runtime_dir() / "python312._pth").read_text()
    assert pth.splitlines() == ["python312.zip", ".", "Lib\\site-packages", "..\\app", "import site"]
    flat = " ".join(" ".join(map(str, c[1])) for c in calls if c[0] == "run")
    assert "torch torchvision --index-url https://download.pytorch.org/whl/cu128" in flat
    assert "facenet-pytorch --no-deps" in flat
    assert (L.runtime_dir() / "installed.txt").exists()

    calls.clear()
    L.ensure_runtime()                                # already installed: nothing to do
    assert calls == []


def test_runtime_rejects_wrong_checksum(L, monkeypatch):
    monkeypatch.delenv("PC_RUNTIME_PYTHON", raising=False)
    monkeypatch.setattr(L, "download", lambda url, dest: (dest.parent.mkdir(parents=True, exist_ok=True),
                                                           dest.write_bytes(b"tampered")))
    monkeypatch.setattr(L, "PY_EMBED_SHA256", "0" * 64)
    L.install_app()
    with pytest.raises(RuntimeError):
        L.ensure_runtime()
    assert not L.runtime_python().exists()


def test_run_step_uses_app_files_and_config(L, monkeypatch, tmp_path):
    """--run analyze --all with an existing Python stands in for the downloaded runtime."""
    home = tmp_path / "home"
    photos = home / "Pictures" / "iCloud Photos" / "Photos"
    photos.mkdir(parents=True)
    rng = np.random.default_rng(0)
    for i in range(3):
        Image.fromarray((rng.random((120, 160, 3)) * 255).astype("uint8")).save(photos / f"IMG_{i}.JPG")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PC_NO_AI", "1")
    monkeypatch.setenv("PC_RUNTIME_PYTHON", sys.executable)
    assert L.main(["--run", "analyze", "--all"]) == 0
    recs = (home / "Pictures" / "PhotoCleaner" / "_work" / "analysis.jsonl").read_text().splitlines()
    assert len(recs) == 3


def test_setup_after_cmd_starter_unpacked_python(L, monkeypatch):
    """The .cmd starter has already downloaded and unpacked Python: the launcher must
    only fix the ._pth, install pip and the packages (no second Python download)."""
    L.install_app()
    rt = L.runtime_dir()
    rt.mkdir(parents=True)
    (rt / "python.exe").write_text("fake")
    (rt / "python312._pth").write_text("python312.zip\r\n.\r\nLib\\site-packages\r\n..\\app\r\nimport site\r\n")
    calls = []

    def fake_download(url, dest):
        assert not url.endswith(".zip"), "python must not be downloaded again"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"print('get-pip')")
        calls.append(url)

    monkeypatch.setattr(L, "download", fake_download)
    monkeypatch.setattr(L.subprocess, "run", lambda cmd, check=False: calls.append(" ".join(map(str, cmd[1:]))))
    monkeypatch.delenv("PC_RUNTIME_PYTHON", raising=False)
    L.ensure_runtime()
    assert (rt / "python312._pth").read_text().splitlines() == ["python312.zip", ".", "Lib\\site-packages", "..\\app", "import site"]
    assert any("get-pip" in c for c in calls) and any("torch" in c for c in calls)


def test_install_from_the_app_folder_itself(L):
    """launcher.py started from %LOCALAPPDATA%\\...\\app (by the .cmd) must not try to copy onto itself."""
    app = L.install_app()
    import shutil
    shutil.copy2(ROOT / "config.json", app / "config.json")
    L.bundle_dir = lambda: app
    L.install_app()
    assert L.config_path().exists()


def test_cmd_starter_pins_only_the_hash_line():
    """The release workflow replaces the placeholder only on the 'set PYSHA=' line;
    the comparison line must keep the placeholder so the check stays active."""
    cmd = (ROOT / "starter" / "iCloudPhotoCleaner.cmd").read_text()
    assert cmd.count("__PY_EMBED_SHA256__") == 2
    assert 'set "PYSHA=__PY_EMBED_SHA256__"' in cmd
    assert "\r\n" in (ROOT / "starter" / "iCloudPhotoCleaner.cmd").read_bytes().decode()
