# -*- coding: utf-8 -*-
"""Shared settings (config.json) and helpers for analyze / review / delete."""
import os
import sys
import json
import base64
from pathlib import Path
from datetime import datetime

import numpy as np
from PIL import Image, ImageOps

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:
    pillow_heif = None

APP_DIR = Path(__file__).resolve().parent
HOME = Path(os.path.expanduser("~"))

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".tif", ".tiff", ".bmp", ".gif"}
VIDEO_EXT = {".mov", ".mp4", ".m4v", ".avi", ".3gp"}
OTHER = "Other"

DEFAULT_THRESHOLDS = {
    "topic_confidence_min": 0.30,
    "blur": 35.0,
    "dark": 22.0,
    "duplicate_hash_distance": 6,
    "duplicate_similarity": 0.93,
    "face_same_person": 0.60,
    "short_video_seconds": 3.0,
}


class ConfigError(Exception):
    pass


def load_config(path=None):
    path = Path(path or os.environ.get("PC_CONFIG") or APP_DIR / "config.json")
    if not path.exists():
        raise ConfigError(f"config.json not found next to the program ({path}). Download it again from GitHub.")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"config.json has a mistake on line {e.lineno}, column {e.colno}: {e.msg}. "
                          "Check the quotes and commas around that spot.")
    th = dict(DEFAULT_THRESHOLDS)
    th.update({k: v for k, v in (cfg.get("thresholds") or {}).items() if not k.startswith("_")})
    cats = {k: v for k, v in (cfg.get("categories") or {}).items() if not k.startswith("_")}
    if not cats:
        raise ConfigError("config.json has no categories.")
    for k, v in cats.items():
        if not isinstance(v, dict) or not v.get("prompts"):
            raise ConfigError(f"Category '{k}' in config.json needs a non-empty \"prompts\" list.")
    return {
        "language": str(cfg.get("language") or "auto").lower(),
        "source_folder": cfg.get("source_folder") or "",
        "output_folder": cfg.get("output_folder") or "",
        "analyze_videos": bool(cfg.get("analyze_videos", True)),
        "thresholds": th,
        "categories": cats,
    }


try:
    CFG = load_config()
except ConfigError as _e:
    print("\n" + str(_e) + "\n")
    CFG = None

TH = CFG["thresholds"] if CFG else dict(DEFAULT_THRESHOLDS)
CATEGORIES = CFG["categories"] if CFG else {}


def role_category(role):
    """Name of the category that has this role (documents / screenshots), if any."""
    for k, v in CATEGORIES.items():
        if v.get("role") == role:
            return k
    return None


def output_dir():
    if CFG and CFG["output_folder"]:
        return Path(os.path.expandvars(os.path.expanduser(CFG["output_folder"])))
    return HOME / "Pictures" / "PhotoCleaner"


SOURCE_CANDIDATES = [
    HOME / "Pictures" / "iCloud Photos" / "Photos",
    HOME / "Pictures" / "iCloud Photos",
    HOME / "iCloudPhotos" / "Photos",
    HOME / "iCloudPhotos",
    HOME / "iCloud Photos",
]


def find_source(given=None):
    given = given or (CFG["source_folder"] if CFG else "")
    if given:
        p = Path(os.path.expandvars(os.path.expanduser(given)))
        return p if p.is_dir() else None
    for p in SOURCE_CANDIDATES:
        if p.is_dir():
            return p
    return None


# ------------------------------------------------------------------ image helpers
def open_image(path):
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    if img.mode != "RGB":
        img = img.convert("RGB")
    return img


def exif_info(path):
    """(date, has_camera_info)"""
    date, camera = None, False
    try:
        with Image.open(path) as im:
            ex = im.getexif()
            if ex:
                camera = bool(ex.get(271) or ex.get(272))  # Make / Model
                t = None
                try:
                    t = ex.get_ifd(0x8769).get(36867)  # DateTimeOriginal
                except Exception:
                    pass
                t = t or ex.get(306)
                if t:
                    date = datetime.strptime(str(t)[:19], "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass
    if date is None:
        try:
            date = datetime.fromtimestamp(os.path.getmtime(path))
        except Exception:
            date = None
    return date, camera


def dhash(img):
    g = img.convert("L").resize((9, 8), Image.BILINEAR)
    a = np.asarray(g, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return v


def hamming(a, b):
    return bin(int(a) ^ int(b)).count("1")


def sharpness_brightness(img):
    g = img.convert("L")
    g.thumbnail((800, 800))
    a = np.asarray(g, dtype=np.float32)
    if a.shape[0] < 3 or a.shape[1] < 3:
        return 0.0, float(a.mean())
    lap = (-4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:])
    return float(lap.var()), float(a.mean())


def encode_vec(v):
    return base64.b64encode(np.asarray(v, dtype=np.float16).tobytes()).decode("ascii")


def decode_vec(s):
    return np.frombuffer(base64.b64decode(s), dtype=np.float16).astype(np.float32)


def popcount64(x):
    x = x - ((x >> np.uint64(1)) & np.uint64(0x5555555555555555))
    x = (x & np.uint64(0x3333333333333333)) + ((x >> np.uint64(2)) & np.uint64(0x3333333333333333))
    x = (x + (x >> np.uint64(4))) & np.uint64(0x0F0F0F0F0F0F0F0F)
    return (x * np.uint64(0x0101010101010101)) >> np.uint64(56)


def duplicate_groups(records):
    """Groups of similar photos: [(member_indices, best_index), ...]"""
    n = len(records)
    if n == 0:
        return []
    hashes = np.array([int(r["dhash"]) for r in records], dtype=np.uint64)
    clips = None
    if all("clip" in r for r in records):
        clips = np.stack([decode_vec(r["clip"]) for r in records])
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        dist = popcount64(hashes[i + 1:] ^ hashes[i])
        for j in np.nonzero(dist <= TH["duplicate_hash_distance"])[0] + i + 1:
            if clips is not None and float(clips[i] @ clips[j]) < TH["duplicate_similarity"]:
                continue
            parent[find(int(j))] = find(i)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    result = []
    for members in groups.values():
        if len(members) > 1:
            best = max(members, key=lambda k: (records[k]["w"] * records[k]["h"], records[k]["sharpness"]))
            result.append((members, best))
    return result


def is_screenshot(r):
    p = Path(r["path"])
    name = p.name.lower()
    return "screenshot" in name or (p.suffix.lower() == ".png" and not r.get("camera"))


def top_category(r):
    probs = {k: v for k, v in (r.get("probs") or {}).items() if k in CATEGORIES}
    if not probs:
        return OTHER, 0.0
    cat, conf = max(probs.items(), key=lambda kv: kv[1])
    return (cat if conf >= TH["topic_confidence_min"] else OTHER), conf


def category_label(cat, lang="en"):
    if cat == OTHER:
        return {"en": "Other", "tr": "Diğer"}.get(lang, "Other")
    lab = (CATEGORIES.get(cat) or {}).get("label") or {}
    if isinstance(lab, str):
        return lab
    return lab.get(lang) or lab.get("en") or cat.replace("_and_", " & ").replace("_", " ")


# ------------------------------------------------------------------ language
import i18n  # noqa: E402
i18n.set_language(CFG["language"] if CFG else "auto")


# ------------------------------------------------------------------ faces
def cluster_faces(embs, threshold=None):
    """Greedy centroid clustering of normalized face embeddings -> list of labels."""
    th = TH["face_same_person"] if threshold is None else threshold
    n = len(embs)
    if n == 0:
        return []
    E = np.asarray(embs, dtype=np.float32)
    E = E / np.linalg.norm(E, axis=1, keepdims=True).clip(1e-6)
    sums = np.zeros_like(E)       # running sums, one row per cluster
    cents = np.zeros_like(E)      # normalized centroids
    k = 0
    labels = np.empty(n, dtype=np.int64)
    for i, e in enumerate(E):
        if k:
            sims = cents[:k] @ e
            j = int(sims.argmax())
            if sims[j] >= th:
                sums[j] += e
                cents[j] = sums[j] / max(np.linalg.norm(sums[j]), 1e-6)
                labels[i] = j
                continue
        sums[k] = e
        cents[k] = e
        labels[i] = k
        k += 1
    # second pass: move every face to its nearest final centroid
    sims = E @ cents[:k].T
    best = sims.argmax(1)
    keep = sims[np.arange(n), best] >= th
    return [int(b) if ok else int(l) for b, ok, l in zip(best, keep, labels)]


# ------------------------------------------------------------------ videos
def find_ffmpeg():
    import shutil
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def video_groups(records):
    """Duplicate videos: same length and the same frames. [(members, best), ...]"""
    n = len(records)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        a = records[i]
        for j in range(i + 1, n):
            b = records[j]
            if abs(a["duration"] - b["duration"]) > max(0.5, 0.03 * max(a["duration"], b["duration"])):
                continue
            if len(a["hashes"]) != len(b["hashes"]) or not a["hashes"]:
                continue
            if all(hamming(x, y) <= 10 for x, y in zip(a["hashes"], b["hashes"])):
                parent[find(j)] = find(i)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return [(m, max(m, key=lambda k: (records[k]["w"] * records[k]["h"], records[k]["size"])))
            for m in groups.values() if len(m) > 1]


def live_photo_parts(videos, images):
    """Videos that are the motion half of a Live Photo (same name as a photo next to it)."""
    stems = {(str(p.parent).lower(), p.stem.lower()) for p in images}
    return {v for v in videos if (str(v.parent).lower(), v.stem.lower()) in stems}
