# -*- coding: utf-8 -*-
"""
iCloud Photo Cleaner - step 1: analyze

Scans your local iCloud Photos folder with AI models running on your own GPU:
duplicates, blur/darkness, screenshots, topic (CLIP) and your face (FaceNet).

- Read-only: never modifies or deletes anything in the iCloud folder.
- Resumable: if interrupted, run it again and it continues where it stopped.

Usage:
    python analyze.py                  -> analyze every photo
    python analyze.py --test 200       -> quick trial with the first 200 photos
    python analyze.py --source "D:\\Path"  -> point to the photo folder manually
    python analyze.py --copy           -> also copy photos into topic folders
"""
import os
import sys
import csv
import json
import time
import shutil
import base64
import argparse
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

# Ignore a stale / expired Hugging Face login left on the machine (the models are public)
for _k in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HUGGINGFACE_HUB_TOKEN"):
    os.environ.pop(_k, None)
os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"

NO_AI = os.environ.get("PC_NO_AI") == "1"  # for testing without models

HOME = Path(os.path.expanduser("~"))
DEFAULT_OUTPUT = HOME / "Pictures" / "PhotoCleaner"
SOURCE_CANDIDATES = [
    HOME / "Pictures" / "iCloud Photos" / "Photos",
    HOME / "Pictures" / "iCloud Photos",
    HOME / "iCloudPhotos" / "Photos",
    HOME / "iCloudPhotos",
    HOME / "iCloud Photos",
]

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".tif", ".tiff", ".bmp", ".gif"}
VIDEO_EXT = {".mov", ".mp4", ".m4v", ".avi", ".3gp"}

# ---- Topics: folder name -> CLIP descriptions. Add your own! ----
CATEGORIES = {
    "Nature_and_Landscapes": [
        "a landscape photo",
        "a photo of a lake or river view",
        "a photo of a sunset or sunrise",
        "a photo of mountains",
        "a photo of a forest",
        "a photo of the sea or a beach",
        "a photo of the sky and clouds",
    ],
    "People": [
        "a photo of people",
        "a selfie of a person",
        "a group photo of friends",
        "a portrait photo of a person",
    ],
    "Travel_and_City": [
        "a photo of a city street",
        "a photo of a famous landmark",
        "a photo of buildings and architecture",
        "a photo taken while traveling",
    ],
    "Pets_and_Animals": [
        "a photo of a cat",
        "a photo of a dog",
        "a photo of a bird",
        "a photo of an animal",
    ],
    "Food_and_Drinks": [
        "a photo of food",
        "a photo of a meal on a table",
        "a photo of a drink or coffee",
    ],
    "Vehicles": [
        "a photo of a car",
        "a photo of a motorcycle",
        "a photo of a vehicle on the road",
    ],
    "Tech_and_Gaming": [
        "a photo of a gaming PC setup",
        "a photo of a computer monitor on a desk",
        "a photo of computer hardware parts",
    ],
    "Sports_and_Outdoors": [
        "a photo of people playing sports",
        "a photo of hiking or camping",
        "a photo of a person holding a fish",
    ],
    "Documents_and_Receipts": [
        "a photo of a printed document",
        "a photo of a receipt or invoice",
        "a photo of a paper with handwritten notes",
        "a photo of a form or a card with text",
    ],
    "Screenshots": [
        "a screenshot of a phone screen",
        "a screenshot of a mobile app",
        "a screenshot of a chat conversation",
        "a screenshot of a website",
    ],
}
OTHER = "Other"
CONFIDENCE_MIN = 0.30       # best topic below this -> Other
ME_THRESHOLD = 0.62         # face similarity above this -> Me
ME_MAYBE_THRESHOLD = 0.52   # between the two -> Me_Maybe (check)
BLUR_THRESHOLD = 35.0       # Laplacian variance below this -> blurry
DARK_THRESHOLD = 22.0       # mean brightness below this -> too dark
DUP_HAMMING = 6             # dHash distance
DUP_CLIP = 0.93             # content similarity

LOG_PATH = None


# ------------------------------------------------------------------ helpers
def log(msg=""):
    print(msg, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}\n")
    except Exception:
        pass


def find_source(given):
    if given:
        p = Path(given)
        return p if p.is_dir() else None
    for p in SOURCE_CANDIDATES:
        if p.is_dir():
            return p
    return None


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


def unique_target(folder, name):
    target = folder / name
    if not target.exists():
        return target
    stem, ext = os.path.splitext(name)
    i = 2
    while True:
        t = folder / f"{stem}_{i}{ext}"
        if not t.exists():
            return t
        i += 1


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
        for j in np.nonzero(dist <= DUP_HAMMING)[0] + i + 1:
            if clips is not None and float(clips[i] @ clips[j]) < DUP_CLIP:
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
    probs = r.get("probs") or {}
    if not probs:
        return OTHER, 0.0
    cat, conf = max(probs.items(), key=lambda kv: kv[1])
    return (cat if conf >= CONFIDENCE_MIN else OTHER), conf


# ------------------------------------------------------------------ AI models
class Models:
    def __init__(self):
        self.ready = False
        if NO_AI:
            return
        import torch
        from transformers import CLIPModel, CLIPProcessor
        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        if self.device == "cpu":
            log("WARNING: no CUDA GPU found, running on CPU - this will be much slower.")
        else:
            log(f"GPU: {torch.cuda.get_device_name(0)}")
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        log("Loading CLIP model (downloads ~1.7 GB the first time)...")
        name = "openai/clip-vit-large-patch14"
        self.clip = CLIPModel.from_pretrained(name, torch_dtype=dtype, token=False).to(self.device).eval()
        self.proc = CLIPProcessor.from_pretrained(name, token=False)
        self.dtype = dtype

        self.cat_names = list(CATEGORIES.keys())
        vecs = []
        with torch.no_grad():
            for k in self.cat_names:
                t = self.proc(text=CATEGORIES[k], return_tensors="pt", padding=True).to(self.device)
                e = self._tensor(self.clip.get_text_features(**t)).float()
                e = e / e.norm(dim=-1, keepdim=True)
                m = e.mean(0)
                vecs.append(m / m.norm())
        self.cat_vecs = torch.stack(vecs)

        log("Loading face recognition model...")
        from facenet_pytorch import MTCNN, InceptionResnetV1
        self.mtcnn = MTCNN(keep_all=True, device=self.device, min_face_size=40, post_process=True)
        self.facenet = InceptionResnetV1(pretrained="vggface2").eval().to(self.device)
        self.me_vecs = None
        self.ready = True

    def _tensor(self, x):
        if isinstance(x, self.torch.Tensor):
            return x
        for field in ("image_embeds", "text_embeds", "pooler_output"):
            v = getattr(x, field, None)
            if v is not None:
                return v
        return x[0]

    def clip_batch(self, images):
        """-> (normalized embeddings [N,D], topic probabilities [N,K]) as numpy"""
        torch = self.torch
        with torch.no_grad():
            px = self.proc(images=images, return_tensors="pt")["pixel_values"].to(self.device, self.dtype)
            e = self._tensor(self.clip.get_image_features(pixel_values=px)).float()
            e = e / e.norm(dim=-1, keepdim=True)
            probs = (100.0 * e @ self.cat_vecs.T).softmax(dim=-1)
        return e.cpu().numpy(), probs.cpu().numpy()

    def faces(self, img):
        """Normalized embeddings of the faces in the image"""
        torch = self.torch
        small = img.copy()
        small.thumbnail((1600, 1600))
        try:
            faces, probs = self.mtcnn(small, return_prob=True)
        except Exception:
            return []
        if faces is None:
            return []
        keep = [i for i, p in enumerate(probs) if p is not None and p >= 0.95]
        if not keep:
            return []
        with torch.no_grad():
            e = self.facenet(faces[keep].to(self.device))
            e = e / e.norm(dim=-1, keepdim=True)
        return [v for v in e.cpu().numpy()]

    def load_reference(self, folder):
        vecs = []
        for p in sorted(folder.iterdir()):
            if p.suffix.lower() not in IMAGE_EXT:
                continue
            try:
                img = open_image(p)
            except Exception:
                continue
            f = self.faces(img)
            if len(f) == 0:
                log(f"  reference: no face found -> {p.name}")
                continue
            if len(f) > 1:
                log(f"  reference: more than one face, using the first -> {p.name} (solo photos work best)")
            vecs.append(f[0])
        if vecs:
            self.me_vecs = np.stack(vecs)
        return len(vecs)


# ------------------------------------------------------------------ main
def main():
    global LOG_PATH
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", help="iCloud Photos folder (auto-detected)")
    ap.add_argument("--output", default=str(DEFAULT_OUTPUT))
    ap.add_argument("--test", type=int, default=0, help="only analyze the first N photos")
    ap.add_argument("--copy", action="store_true", help="also copy photos into topic folders")
    args = ap.parse_args()

    out = Path(args.output)
    if args.test:
        out = out.with_name(out.name + "_TEST")
    work = out / "_work"
    ref_folder = Path(args.output) / "_MY_REFERENCE_PHOTOS"
    work.mkdir(parents=True, exist_ok=True)
    ref_folder.mkdir(parents=True, exist_ok=True)
    LOG_PATH = work / "log.txt"

    log("=" * 60)
    log(" iCLOUD PHOTO CLEANER - ANALYZE  (read-only, deletes nothing)")
    log("=" * 60)

    source = find_source(args.source)
    if source is None:
        log("Could not find your iCloud Photos folder automatically.")
        log("Open it in File Explorer, copy the path from the address bar and paste it here:")
        given = input("> ").strip().strip('"')
        source = Path(given)
        if not source.is_dir():
            log("Folder not found. Exiting.")
            return
    log(f"Source : {source}")
    log(f"Output : {out}")
    try:
        if out.resolve().is_relative_to(source.resolve()):
            log("ERROR: the output folder cannot be inside the iCloud folder (it would be uploaded). Use --output.")
            return
    except Exception:
        pass

    if not any(p.suffix.lower() in IMAGE_EXT for p in ref_folder.iterdir()):
        log("")
        log(">>> To build the 'Me' group, the tool needs to learn your face.")
        log(">>> Put 5-10 clear photos of ONLY YOU (solo, face visible) into:")
        log(f"    {ref_folder}")
        try:
            os.startfile(str(ref_folder))
        except Exception:
            pass
        input(">>> Press Enter when done (or press Enter now to skip the 'Me' group): ")

    log("Scanning files...")
    images, videos = [], []
    for root, _, files in os.walk(source):
        for f in files:
            p = Path(root) / f
            ext = p.suffix.lower()
            if ext in IMAGE_EXT:
                images.append(p)
            elif ext in VIDEO_EXT:
                videos.append(p)
    images.sort()
    if args.test:
        images = images[: args.test]
    log(f"Found {len(images)} photos and {len(videos)} videos (videos are skipped).")
    if not images:
        return

    if args.copy:
        try:
            total = sum(p.stat().st_size for p in images)
            free = shutil.disk_usage(out).free
            log(f"Photos total ~{total/1e9:.1f} GB, free disk space {free/1e9:.1f} GB.")
            if free < total * 1.1:
                log("WARNING: there may not be enough space for the copies. Use --output to pick another drive.")
                if input("Continue anyway? (y/n): ").strip().lower() != "y":
                    return
        except Exception:
            pass

    models = Models()
    if models.ready:
        n = models.load_reference(ref_folder)
        log(f"Reference: your face was found in {n} photos." if n else "No reference face -> no 'Me' group.")

    # ---- stage 1: analysis (resumable)
    analysis_path = work / "analysis.jsonl"
    done = {}
    if analysis_path.exists():
        with open(analysis_path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    done[r["key"]] = r
                except Exception:
                    pass

    def key(p):
        st = p.stat()
        return f"{p}|{st.st_size}|{int(st.st_mtime)}"

    todo = [p for p in images if key(p) not in done]
    log(f"Analysis: {len(images) - len(todo)} already done, {len(todo)} to go.")
    t0 = time.time()
    BATCH = 32
    with open(analysis_path, "a", encoding="utf-8") as fout:
        for i in range(0, len(todo), BATCH):
            batch = todo[i: i + BATCH]
            recs, imgs = [], []
            for p in batch:
                try:
                    img = open_image(p)
                except Exception as e:
                    log(f"  cannot open: {p.name} ({e})")
                    rec = {"key": key(p), "path": str(p), "error": str(e)}
                    fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    done[rec["key"]] = rec
                    continue
                date, camera = exif_info(p)
                sharp, bright = sharpness_brightness(img)
                rec = {
                    "key": key(p), "path": str(p),
                    "date": date.isoformat() if date else None,
                    "camera": camera, "w": img.width, "h": img.height,
                    "sharpness": round(sharp, 2), "brightness": round(bright, 2),
                    "dhash": str(dhash(img)), "me": 0.0,
                }
                if models.ready and models.me_vecs is not None:
                    f = models.faces(img)
                    rec["faces"] = len(f)
                    if f:
                        rec["me"] = round(float((np.stack(f) @ models.me_vecs.T).max()), 4)
                recs.append(rec)
                small = img.copy()
                small.thumbnail((448, 448))
                imgs.append(small)
            if recs and models.ready:
                vecs, probs = models.clip_batch(imgs)
                for rec, v, pr in zip(recs, vecs, probs):
                    rec["clip"] = encode_vec(v)
                    rec["probs"] = {models.cat_names[j]: round(float(pr[j]), 4) for j in range(len(pr))}
            for rec in recs:
                fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                done[rec["key"]] = rec
            fout.flush()
            n_done = min(i + BATCH, len(todo))
            elapsed = time.time() - t0
            speed = n_done / elapsed if elapsed > 0 else 0
            left = (len(todo) - n_done) / speed if speed > 0 else 0
            log(f"  analyzed {n_done}/{len(todo)}  ({speed:.1f} photos/s, ~{left/60:.0f} min left)")

    records = [done[key(p)] for p in images if key(p) in done and "error" not in done[key(p)]]

    log("Looking for duplicates...")
    dup = set()
    for members, best in duplicate_groups(records):
        dup.update(k for k in members if k != best)
    log(f"{len(dup)} photos are near-duplicates of another photo.")

    if not args.copy:
        log("")
        log("ANALYSIS DONE. Now run 2_REVIEW.bat to open the review page.")
        return

    # ---- optional: copy into topic folders
    log("Copying into topic folders (originals stay untouched)...")
    counts, report = {}, []
    for idx, r in enumerate(records):
        p = Path(r["path"])
        cat, conf = top_category(r)
        shot = is_screenshot(r)
        if shot:
            cat = "Screenshots"
        targets, note = [], ""
        if idx in dup:
            targets.append(Path("Delete_Candidates") / "Duplicates")
            note = "has a better duplicate"
        elif not shot and cat != "Documents_and_Receipts" and (
                r["sharpness"] < BLUR_THRESHOLD or r["brightness"] < DARK_THRESHOLD):
            targets.append(Path("Delete_Candidates") / "Blurry_or_Dark")
            note = "blurry" if r["sharpness"] < BLUR_THRESHOLD else "too dark"
        else:
            me = r.get("me", 0.0) or 0.0
            year = (r.get("date") or "")[:4] or "Undated"
            if me >= ME_THRESHOLD:
                targets.append(Path("Me") / year)
            elif me >= ME_MAYBE_THRESHOLD:
                targets.append(Path("Me_Maybe"))
            if not (me >= ME_THRESHOLD and cat == "People"):
                targets.append(Path(cat) / year)
        for t in targets:
            folder = out / t
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / p.name
            if not (target.exists() and target.stat().st_size == p.stat().st_size):
                target = unique_target(folder, p.name)
                try:
                    shutil.copy2(p, target)
                except Exception as e:
                    log(f"  cannot copy: {p.name} ({e})")
                    continue
            top = t.parts[0] if t.parts[0] != "Delete_Candidates" else str(t)
            counts[top] = counts.get(top, 0) + 1
        report.append([p.name, str(p), cat, f"{conf:.2f}", f"{r.get('me', 0):.2f}",
                       f"{r['sharpness']:.0f}", " | ".join(str(t) for t in targets), note])
        if (idx + 1) % 250 == 0:
            log(f"  copied {idx + 1}/{len(records)}")

    with open(out / "report.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "original_path", "topic", "confidence", "me_similarity", "sharpness", "copied_to", "note"])
        w.writerows(report)
    log("")
    for k in sorted(counts):
        log(f"  {k:<45} {counts[k]:>6}")
    log(f"\nFolder: {out}\nNothing was deleted.")
    try:
        os.startfile(str(out))
    except Exception:
        pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Run it again to continue where it left off.")
    except Exception:
        import traceback
        traceback.print_exc()
        print("\nSomething went wrong. Please open an issue on GitHub with the message above.")
