# -*- coding: utf-8 -*-
"""
iCloud Photo Cleaner - launcher (started by iCloudPhotoCleaner.cmd, or built into an .exe)

No Python needed on the user's PC. On first start:
  1. downloads the official embeddable Python from python.org (checksum-pinned at build time),
  2. installs pip, PyTorch (CUDA 12.8) and the other packages into its own folder,
  3. copies the program files next to it.
Everything lives in %LOCALAPPDATA%\\iCloudPhotoCleaner and can be removed by deleting that folder.

Then it shows a menu: Analyze / Review / Delete / Settings.

Automation (used by CI):
  iCloudPhotoCleaner.exe --selftest          check the bundled files, no downloads
  iCloudPhotoCleaner.exe --install-only      set everything up and exit
  iCloudPhotoCleaner.exe --run analyze --all run one step with arguments and exit
"""
import os
import sys
import json
import shutil
import hashlib
import zipfile
import subprocess
import urllib.request
from pathlib import Path

import i18n
from i18n import t
from version import __version__

try:
    from _build_info import PY_EMBED_SHA256  # written by the release workflow
except Exception:
    PY_EMBED_SHA256 = None

APP_NAME = "iCloudPhotoCleaner"
PY_VERSION = "3.12.10"   # last 3.12 release with Windows binaries
PY_EMBED_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"
GET_PIP_URL = "https://bootstrap.pypa.io/get-pip.py"
TORCH_INDEX = "https://download.pytorch.org/whl/cu128"
APP_FILES = ["common.py", "i18n.py", "analyze.py", "review.py", "delete.py", "version.py", "requirements.txt"]
STEPS = {"analyze": "analyze.py", "review": "review.py", "delete": "delete.py"}


def bundle_dir():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def base_dir():
    if os.environ.get("PC_HOME_DIR"):
        return Path(os.environ["PC_HOME_DIR"])
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / APP_NAME


def runtime_dir():
    return base_dir() / "runtime"


def app_dir():
    return base_dir() / "app"


def config_path():
    return base_dir() / "config.json"


def runtime_python():
    if os.environ.get("PC_RUNTIME_PYTHON"):        # tests / developers: use an existing Python
        return Path(os.environ["PC_RUNTIME_PYTHON"])
    return runtime_dir() / "python.exe"


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ program files
def install_app():
    """Copy the program files (always, so a new .exe updates them) and keep the user's config."""
    src = bundle_dir()
    app = app_dir()
    app.mkdir(parents=True, exist_ok=True)
    if src.resolve() != app.resolve():
        for name in APP_FILES + ["launcher.py"]:
            if (src / name).exists():
                shutil.copy2(src / name, app / name)
    if not config_path().exists():
        shutil.copy2(src / "config.json", config_path())
    return app


def set_language():
    try:
        lang = json.loads(config_path().read_text(encoding="utf-8-sig")).get("language", "auto")
    except Exception:
        lang = "auto"
    i18n.set_language(lang)


# ------------------------------------------------------------------ runtime
def download(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r    {done / 1e6:6.1f} / {total / 1e6:.1f} MB", end="", flush=True)
    print()
    tmp.replace(dest)


def pip(*args):
    cmd = [str(runtime_python()), "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check", *args]
    subprocess.run(cmd, check=True)


def requirements_marker():
    req = (app_dir() / "requirements.txt").read_bytes()
    return hashlib.sha256(req + PY_VERSION.encode()).hexdigest()[:16]


def write_pth(rt):
    """Embeddable Python: enable site-packages and let it find the program files."""
    tag = "".join(PY_VERSION.split(".")[:2])          # "312"
    want = "\n".join([f"python{tag}.zip", ".", "Lib\\site-packages", "..\\app", "import site", ""])
    for pth in rt.glob("python*._pth"):
        if pth.read_text(encoding="ascii", errors="ignore") != want:
            pth.write_text(want, encoding="ascii")


def ensure_runtime():
    """Download and set up Python + packages if needed. Every step is skipped when already
    done, so it is safe to re-run after an interruption."""
    if os.environ.get("PC_RUNTIME_PYTHON"):
        return
    rt = runtime_dir()
    marker = rt / "installed.txt"
    want = requirements_marker()
    if marker.exists() and marker.read_text().strip() == want and runtime_python().exists():
        return
    has_pip = (rt / "Lib" / "site-packages" / "pip").exists()
    print()
    print(t("l_update") if has_pip else t("l_first"))
    print()
    total = 4
    if not runtime_python().exists():
        print(t("l_step", 1, total, t("l_dl_python")))
        z = base_dir() / "downloads" / f"python-{PY_VERSION}-embed-amd64.zip"
        if not z.exists():
            download(PY_EMBED_URL, z)
        if PY_EMBED_SHA256 and file_hash(z) != PY_EMBED_SHA256:
            z.unlink(missing_ok=True)
            raise RuntimeError(t("l_hash"))
        if rt.exists():
            shutil.rmtree(rt, ignore_errors=True)
        rt.mkdir(parents=True)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(rt)
    write_pth(rt)
    if not has_pip:
        print(t("l_step", 2, total, t("l_dl_pip")))
        gp = base_dir() / "downloads" / "get-pip.py"
        download(GET_PIP_URL, gp)
        subprocess.run([str(runtime_python()), str(gp), "--no-warn-script-location"], check=True)
    print(t("l_step", 3, total, t("l_dl_torch")))
    pip("torch", "torchvision", "--index-url", TORCH_INDEX)
    print(t("l_step", 4, total, t("l_dl_rest")))
    pip("-r", str(app_dir() / "requirements.txt"))
    pip("facenet-pytorch", "--no-deps")
    marker.write_text(want)
    print(t("l_ready"))


# ------------------------------------------------------------------ steps
def run_step(step, args=()):
    env = dict(os.environ)
    env["PC_CONFIG"] = str(config_path())
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [str(runtime_python()), str(app_dir() / STEPS[step]), *args]
    try:
        return subprocess.call(cmd, cwd=str(app_dir()), env=env)
    except KeyboardInterrupt:
        return 130


def open_settings():
    print(t("l_config", config_path()))
    try:
        subprocess.call(["notepad.exe", str(config_path())])
    except Exception:
        try:
            os.startfile(str(config_path()))  # noqa
        except Exception:
            pass
    set_language()


def selftest():
    src = bundle_dir()
    missing = [n for n in APP_FILES + ["config.json"] if not (src / n).exists()]
    if missing:
        print("missing:", missing)
        return 1
    json.loads((src / "config.json").read_text(encoding="utf-8-sig"))
    assert set(i18n.STRINGS["en"]) == set(i18n.STRINGS["tr"])
    print(f"selftest ok - version {__version__}, python {PY_VERSION}, pinned hash: {bool(PY_EMBED_SHA256)}")
    return 0


def menu():
    while True:
        os.system("cls" if os.name == "nt" else "")
        print("=" * 60)
        print(" " + t("l_title", __version__))
        print("=" * 60)
        print(t("l_menu"))
        choice = input("\n" + t("l_ask")).strip()
        if choice == "5":
            return
        print()
        if choice == "1":
            run_step("analyze")
        elif choice == "2":
            run_step("review")
        elif choice == "3":
            run_step("delete")
        elif choice == "4":
            open_settings()
            continue
        else:
            continue
        print()
        input(t("l_back"))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        sys.stdout.reconfigure(line_buffering=True)   # keep our lines in order with pip's output
    except Exception:
        pass
    if "--selftest" in argv:
        return selftest()
    install_app()
    set_language()
    try:
        ensure_runtime()
    except Exception as e:
        print("\n" + t("l_fail", e))
        if not argv:
            input(t("l_exit"))
        return 1
    if "--install-only" in argv:
        return 0
    if "--run" in argv:
        i = argv.index("--run")
        return run_step(argv[i + 1], argv[i + 2:])
    menu()
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        import traceback
        traceback.print_exc()
        print("\n" + t("crash"))
        input("Press Enter / Enter'a bas...")
        code = 1
    sys.exit(code)
