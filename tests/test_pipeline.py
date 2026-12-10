"""
End-to-end tests without the AI models (PC_NO_AI=1):
analyze -> review -> delete -> review again, plus config, languages, faces and videos.

Run:  python -m pytest tests -q
"""
import re
import sys
import json
import shutil
import importlib
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MODULES = ("common", "i18n", "analyze", "review", "delete")


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def make_video(path, seconds, pattern="testsrc"):
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"{pattern}=size=320x240:rate=15", "-t", str(seconds), "-pix_fmt", "yuv420p", str(path)],
                   check=True)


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
    monkeypatch.setenv("PC_LANG", "en")
    monkeypatch.setenv("PC_CONFIG", str(ROOT / "config.json"))
    monkeypatch.setattr("builtins.input", lambda *a, **k: "")
    monkeypatch.syspath_prepend(str(ROOT))
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda *a, **k: None)

    def reload():
        for m in MODULES:
            sys.modules.pop(m, None)
        return tuple(importlib.import_module(m) for m in ("analyze", "review", "delete", "common"))

    az, rv, dl, cm = reload()
    return home, photos, az, rv, dl, cm, reload


def run(mod, argv, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["x"] + argv)
    mod.main()


def work(home):
    return home / "Pictures" / "PhotoCleaner" / "_work"


def page(home):
    return (home / "Pictures" / "PhotoCleaner" / "_review" / "REVIEW.html").read_text(encoding="utf-8")


def page_data(home, name="DATA"):
    return json.loads(re.search(rf"const {name} = (.*?);\n", page(home), re.S).group(1))


def page_items(home):
    return [f for k, v in page_data(home).items() for f in v]


def thumb_matches(home, item, cm):
    """The thumbnail shown for a photo must be a downscaled version of that photo."""
    thumb = Image.open(home / "Pictures" / "PhotoCleaner" / "_review" / item["t"]).convert("RGB")
    return cm.hamming(cm.dhash(thumb), cm.dhash(cm.open_image(item["path"]))) <= 4


def confirm_delete(home, monkeypatch, paths, skip_sync_test=True):
    (home / "Downloads" / "delete_list.txt").write_text("\r\n".join(paths), encoding="utf-8")
    if skip_sync_test:
        work(home).mkdir(parents=True, exist_ok=True)
        (work(home) / "sync_test_done.txt").write_text("done")
    monkeypatch.setattr("builtins.input", lambda *a, **k: "DELETE")


# ------------------------------------------------------------------ photos
def test_analyze_finds_duplicates_and_blur(env, monkeypatch):
    home, photos, az, rv, dl, cm, _ = env
    run(az, ["--all"], monkeypatch)
    recs = [json.loads(l) for l in open(work(home) / "analysis.jsonl")]
    assert len(recs) == 15
    assert sorted(len(m) for m, _ in cm.duplicate_groups(recs)) == [2, 2]
    blur = [r for r in recs if r["path"].endswith("IMG_blur.JPG")][0]
    assert blur["sharpness"] < cm.TH["blur"]


def test_menu_choice_1_runs_a_trial(env, monkeypatch):
    home, photos, az, rv, dl, cm, _ = env
    monkeypatch.setattr("builtins.input", lambda *a, **k: "1")
    run(az, [], monkeypatch)
    assert (home / "Pictures" / "PhotoCleaner_TEST" / "_work" / "analysis.jsonl").exists()


def test_resume_does_not_reanalyze(env, monkeypatch, capsys):
    home, photos, az, rv, dl, cm, _ = env
    run(az, ["--all"], monkeypatch)
    run(az, ["--all"], monkeypatch)
    assert "15 already done, 0 to go" in capsys.readouterr().out


def test_thumbnails_stay_correct_after_deleting(env, monkeypatch):
    """Regression: thumbnails used to be cached by list position, so after deleting
    photos the review page showed other photos' thumbnails."""
    home, photos, az, rv, dl, cm, _ = env
    run(az, ["--all"], monkeypatch)
    run(rv, [], monkeypatch)
    items = page_items(home)
    assert items and all(thumb_matches(home, f, cm) for f in items)

    selected = [f["path"] for f in items if f["sel"]]
    assert selected
    confirm_delete(home, monkeypatch, selected)
    run(dl, [], monkeypatch)
    assert not any(Path(p).exists() for p in selected)

    run(rv, [], monkeypatch)
    items2 = page_items(home)
    assert items2
    assert not any(f["path"] in selected for f in items2)
    assert all(thumb_matches(home, f, cm) for f in items2)


def test_delete_first_run_is_limited_to_five(env, monkeypatch):
    home, photos, az, rv, dl, cm, _ = env
    run(az, ["--all"], monkeypatch)
    paths = sorted(str(p) for p in photos.iterdir())[:8]
    confirm_delete(home, monkeypatch, paths, skip_sync_test=False)
    run(dl, [], monkeypatch)
    assert sum(not Path(p).exists() for p in paths) == 5


def test_delete_requires_confirmation(env, monkeypatch):
    home, photos, az, rv, dl, cm, _ = env
    run(az, ["--all"], monkeypatch)
    p = str(next(photos.iterdir()))
    confirm_delete(home, monkeypatch, [p])
    monkeypatch.setattr("builtins.input", lambda *a, **k: "delete")  # wrong case
    run(dl, [], monkeypatch)
    assert Path(p).exists()


def test_delete_ignores_unknown_paths(env, monkeypatch, tmp_path):
    home, photos, az, rv, dl, cm, _ = env
    run(az, ["--all"], monkeypatch)
    outsider = tmp_path / "not_a_photo_of_yours.txt"
    outsider.write_text("keep me")
    confirm_delete(home, monkeypatch, [str(outsider)])
    run(dl, [], monkeypatch)
    assert outsider.exists()


# ------------------------------------------------------------------ config.json
def test_shipped_config_is_valid(env):
    *_, cm, _ = env
    cfg = cm.load_config(ROOT / "config.json")
    assert cm.role_category("documents") and cm.role_category("screenshots")
    assert all(v["prompts"] for v in cfg["categories"].values())


def test_broken_config_gives_a_clear_message(env, tmp_path):
    *_, cm, _ = env
    bad = tmp_path / "config.json"
    bad.write_text('{\n  "language": "en",\n  "thresholds": {"blur": 35,}\n}', encoding="utf-8")
    with pytest.raises(cm.ConfigError, match="line 3"):
        cm.load_config(bad)


def test_config_changes_thresholds_and_output(env, monkeypatch, tmp_path):
    home, photos, az, rv, dl, cm, reload = env
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    cfg["thresholds"]["blur"] = 0          # nothing counts as blurry
    cfg["output_folder"] = str(tmp_path / "elsewhere")
    custom = tmp_path / "custom.json"
    custom.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setenv("PC_CONFIG", str(custom))
    az, rv, dl, cm = reload()
    assert cm.TH["blur"] == 0 and cm.TH["dark"] == 22.0   # missing keys keep defaults
    run(az, ["--all"], monkeypatch)
    run(rv, [], monkeypatch)
    data = json.loads(re.search(r"const DATA = (.*?);\n",
                                (tmp_path / "elsewhere" / "_review" / "REVIEW.html").read_text(encoding="utf-8"),
                                re.S).group(1))
    assert data["blurry"] == []


# ------------------------------------------------------------------ languages
def test_turkish_page_and_messages(env, monkeypatch, capsys):
    home, photos, az, rv, dl, cm, reload = env
    monkeypatch.setenv("PC_LANG", "tr")
    az, rv, dl, cm = reload()
    run(az, ["--all"], monkeypatch)
    assert "ANALİZ BİTTİ" in capsys.readouterr().out
    run(rv, [], monkeypatch)
    html = page(home)
    assert '<html lang="tr">' in html and "Fotoğraf Ayıklama" in html
    assert "Doğa & Manzara" in html
    # Turkish confirmation word works
    p = str(next(photos.iterdir()))
    confirm_delete(home, monkeypatch, [p])
    monkeypatch.setattr("builtins.input", lambda *a, **k: "SIL")
    run(dl, [], monkeypatch)
    assert not Path(p).exists()


# ------------------------------------------------------------------ faces / "Me"
def test_cluster_faces_separates_people(env):
    *_, cm, _ = env
    rng = np.random.default_rng(1)
    centers = rng.normal(size=(5, 512))
    truth = np.repeat(np.arange(5), 20)
    embs = centers[truth] / np.linalg.norm(centers[truth], axis=1, keepdims=True) + rng.normal(scale=0.02, size=(100, 512))
    labels = np.array(cm.cluster_faces(embs))
    assert len(set(labels)) == 5
    for k in range(5):
        assert len(set(labels[truth == k])) == 1


def test_people_picker_on_review_page(env, monkeypatch):
    home, photos, az, rv, dl, cm, _ = env
    run(az, ["--all"], monkeypatch)
    # give 4 photos the same (fake) face and 3 others another face
    rng = np.random.default_rng(3)
    me, other = rng.normal(size=512), rng.normal(size=512)
    lines = [json.loads(l) for l in open(work(home) / "analysis.jsonl")]
    distinct = [r for r in lines if "copy" not in r["path"] and "blur" not in r["path"]]
    for r in distinct[:4]:
        r["faces"] = [{"b": [0.3, 0.3, 0.6, 0.7], "e": cm.encode_vec(me + rng.normal(scale=0.01, size=512))}]
    for r in distinct[4:7]:
        r["faces"] = [{"b": [0.1, 0.1, 0.4, 0.5], "e": cm.encode_vec(other + rng.normal(scale=0.01, size=512))}]
    (work(home) / "analysis.jsonl").write_text("\n".join(json.dumps(r) for r in lines) + "\n")
    run(rv, [], monkeypatch)
    people = page_data(home, "PEOPLE")
    assert sorted(p["count"] for p in people) == [3, 4]
    big = max(people, key=lambda p: p["count"])
    assert len(big["faces"]) == 4
    assert all((home / "Pictures" / "PhotoCleaner" / "_review" / f).exists() for f in big["faces"])
    tagged = [f for f in page_items(home) if big["id"] in f.get("pp", [])]
    assert sorted(f["path"] for f in tagged) == sorted(r["path"] for r in distinct[:4])
    # the page's "Me" tab must find every photo of the picked person (also in clean-up tabs)
    js = page(home)
    assert 'if (k !== "me") for (const f of DATA[k])' in js
    # ids are stable between runs
    run(rv, [], monkeypatch)
    assert big["id"] in {p["id"] for p in page_data(home, "PEOPLE")}


# ------------------------------------------------------------------ videos
@pytest.mark.skipif(not ffmpeg_exe(), reason="ffmpeg not available")
def test_videos_duplicates_short_clips_and_live_photos(env, monkeypatch):
    home, photos, az, rv, dl, cm, _ = env
    make_video(photos / "trip.mp4", 6)
    shutil.copy(photos / "trip.mp4", photos / "trip_copy.mp4")
    make_video(photos / "oops.mp4", 1, pattern="smptebars")
    make_video(photos / "IMG_00.MOV", 2, pattern="rgbtestsrc")   # Live Photo half of IMG_00.JPG
    run(az, ["--all"], monkeypatch)
    vids = [json.loads(l) for l in open(work(home) / "videos.jsonl")]
    names = {Path(v["path"]).name for v in vids}
    assert names == {"trip.mp4", "trip_copy.mp4", "oops.mp4"}       # Live Photo part skipped
    assert all(len(v["hashes"]) == 3 for v in vids)

    run(rv, [], monkeypatch)
    data = page_data(home)
    assert sorted(Path(f["path"]).name for f in data["vdups"]) == ["trip.mp4", "trip_copy.mp4"]
    assert sum(f["sel"] for f in data["vdups"]) == 1 and sum(f["best"] for f in data["vdups"]) == 1
    assert [Path(f["path"]).name for f in data["vshort"]] == ["oops.mp4"]
    assert all(f["dur"] > 0 for f in data["vdups"] + data["vshort"])

    # videos can be deleted like photos
    dup = [f["path"] for f in data["vdups"] if f["sel"]]
    confirm_delete(home, monkeypatch, dup)
    run(dl, [], monkeypatch)
    assert not Path(dup[0]).exists() and (photos / "IMG_00.MOV").exists()
