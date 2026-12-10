"""
End-to-end tests without the AI models (PC_NO_AI=1):
analyze -> review -> delete -> review again.

Run:  python -m pytest tests -q
"""
import io
import os
import re
import sys
import json
import importlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    photos = home / "Pictures" / "iCloud Photos" / "Photos"
    photos.mkdir(parents=True)
    (home / "Downloads").mkdir()
    rng = np.random.default_rng(42)
    # 12 distinct random photos + 2 exact duplicates + 1 flat (blurry) image
    for i in range(12):
        Image.fromarray((rng.random((240, 320, 3)) * 255).astype("uint8")).save(photos / f"IMG_{i:02d}.JPG")
    for i in (3, 7):
        Image.open(photos / f"IMG_{i:02d}.JPG").save(photos / f"IMG_{i:02d}_copy.JPG", quality=85)
    Image.fromarray(np.full((240, 320, 3), 128, "uint8")).save(photos / "IMG_blur.JPG")

    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PC_NO_AI", "1")
    monkeypatch.setattr("builtins.input", lambda *a, **k: "")
    monkeypatch.syspath_prepend(str(ROOT))
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda *a, **k: None)
    for m in ("analyze", "review", "delete"):
        sys.modules.pop(m, None)
    az = importlib.import_module("analyze")
    rv = importlib.import_module("review")
    dl = importlib.import_module("delete")
    return home, photos, az, rv, dl


def run(mod, argv, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["x"] + argv)
    mod.main()


def page_items(home):
    html = (home / "Pictures" / "PhotoCleaner" / "_review" / "REVIEW.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r"const DATA = (\{.*?\});\n", html, re.S).group(1))
    return [f for v in data.values() for f in v]


def thumb_matches(home, item, az):
    """The thumbnail shown for a photo must be a downscaled version of that photo."""
    thumb = Image.open(home / "Pictures" / "PhotoCleaner" / "_review" / item["t"]).convert("RGB")
    orig = az.open_image(item["path"])
    return bin(az.dhash(thumb) ^ az.dhash(orig)).count("1") <= 4


def test_analyze_finds_duplicates_and_blur(env, monkeypatch):
    home, photos, az, rv, dl = env
    run(az, [], monkeypatch)
    recs = [json.loads(l) for l in open(home / "Pictures" / "PhotoCleaner" / "_work" / "analysis.jsonl")]
    assert len(recs) == 15
    groups = az.duplicate_groups(recs)
    assert sorted(len(m) for m, _ in groups) == [2, 2]
    assert any(r["sharpness"] < az.BLUR_THRESHOLD for r in recs if r["path"].endswith("IMG_blur.JPG"))


def test_resume_does_not_reanalyze(env, monkeypatch, capsys):
    home, photos, az, rv, dl = env
    run(az, [], monkeypatch)
    run(az, [], monkeypatch)
    assert "15 already done, 0 to go" in capsys.readouterr().out


def test_thumbnails_stay_correct_after_deleting(env, monkeypatch):
    """Regression: thumbnails used to be cached by list position, so after deleting
    photos the review page showed other photos' thumbnails."""
    home, photos, az, rv, dl = env
    run(az, [], monkeypatch)
    run(rv, [], monkeypatch)
    items = page_items(home)
    assert items and all(thumb_matches(home, f, az) for f in items)

    # delete the pre-selected photos (duplicates + blurry), as a user would
    selected = [f["path"] for f in items if f["sel"]]
    assert selected
    (home / "Downloads" / "delete_list.txt").write_text("\r\n".join(selected), encoding="utf-8")
    marker = home / "Pictures" / "PhotoCleaner" / "_work" / "sync_test_done.txt"
    marker.write_text("done")  # skip the 5-photo sync test
    monkeypatch.setattr("builtins.input", lambda *a, **k: "DELETE")
    run(dl, [], monkeypatch)
    assert not any(Path(p).exists() for p in selected)

    # rebuild the page: every thumbnail must still belong to its own photo
    run(rv, [], monkeypatch)
    items2 = page_items(home)
    assert items2
    assert not any(f["path"] in selected for f in items2)
    assert all(thumb_matches(home, f, az) for f in items2)


def test_delete_first_run_is_limited_to_five(env, monkeypatch):
    home, photos, az, rv, dl = env
    run(az, [], monkeypatch)
    paths = sorted(str(p) for p in photos.iterdir())[:8]
    (home / "Downloads" / "delete_list.txt").write_text("\n".join(paths), encoding="utf-8")
    monkeypatch.setattr("builtins.input", lambda *a, **k: "DELETE")
    run(dl, [], monkeypatch)
    assert sum(not Path(p).exists() for p in paths) == 5


def test_delete_requires_confirmation(env, monkeypatch):
    home, photos, az, rv, dl = env
    run(az, [], monkeypatch)
    p = str(next(photos.iterdir()))
    (home / "Downloads" / "delete_list.txt").write_text(p, encoding="utf-8")
    monkeypatch.setattr("builtins.input", lambda *a, **k: "delete")  # wrong case
    run(dl, [], monkeypatch)
    assert Path(p).exists()


def test_delete_ignores_unknown_paths(env, monkeypatch, tmp_path):
    home, photos, az, rv, dl = env
    run(az, [], monkeypatch)
    outsider = tmp_path / "not_a_photo_of_yours.txt"
    outsider.write_text("keep me")
    (home / "Downloads" / "delete_list.txt").write_text(str(outsider), encoding="utf-8")
    monkeypatch.setattr("builtins.input", lambda *a, **k: "DELETE")
    run(dl, [], monkeypatch)
    assert outsider.exists()
