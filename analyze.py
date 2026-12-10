# -*- coding: utf-8 -*-
"""
iCloud Photo Cleaner - step 1: analyze

Scans your local iCloud Photos folder with AI models running on your own GPU:
duplicates, blur/darkness, screenshots, topic (CLIP), faces (FaceNet) and videos.

- Read-only: never modifies or deletes anything in the iCloud folder.
- Resumable: if interrupted, run it again and it continues where it stopped.
- Settings live in config.json.

Usage:
    python analyze.py              -> asks: trial (200 photos) or everything
    python analyze.py --all        -> analyze everything
    python analyze.py --test 200   -> trial with the first 200 photos
    python analyze.py --copy       -> also copy photos into topic folders
"""
import os
import sys
import csv
import json
import time
import shutil
import hashlib
import argparse
import subprocess
from pathlib import Path
from datetime import datetime

import numpy as np
from PIL import Image

import common as c
from i18n import t

# Ignore a stale / expired Hugging Face login left on the machine (the models are public)
for _k in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HUGGINGFACE_HUB_TOKEN"):
    os.environ.pop(_k, None)
os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"

NO_AI = os.environ.get("PC_NO_AI") == "1"  # for testing without models
LOG_PATH = None


def log(msg=""):
    print(msg, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}\n")
    except Exception:
        pass


def file_key(p):
    st = p.stat()
    return f"{p}|{st.st_size}|{int(st.st_mtime)}"


def item_id(key):
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:20]


def read_jsonl(path):
    done = {}
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    done[r["key"]] = r
                except Exception:
                    pass
    return done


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
        log(t("gpu", torch.cuda.get_device_name(0)) if self.device == "cuda" else t("no_gpu"))
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        log(t("loading_clip"))
        name = "openai/clip-vit-large-patch14"
        self.clip = CLIPModel.from_pretrained(name, torch_dtype=dtype, token=False).to(self.device).eval()
        self.proc = CLIPProcessor.from_pretrained(name, token=False)
        self.dtype = dtype

        self.cat_names = list(c.CATEGORIES.keys())
        vecs = []
        with torch.no_grad():
            for k in self.cat_names:
                tok = self.proc(text=c.CATEGORIES[k]["prompts"], return_tensors="pt", padding=True).to(self.device)
                e = self._tensor(self.clip.get_text_features(**tok)).float()
                e = e / e.norm(dim=-1, keepdim=True)
                m = e.mean(0)
                vecs.append(m / m.norm())
        self.cat_vecs = torch.stack(vecs)

        log(t("loading_faces"))
        from facenet_pytorch import MTCNN, InceptionResnetV1
        self.mtcnn = MTCNN(keep_all=True, device=self.device, min_face_size=40, post_process=True)
        self.facenet = InceptionResnetV1(pretrained="vggface2").eval().to(self.device)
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
        """[{'b': [x1,y1,x2,y2] as fractions of the image, 'e': embedding}] for each clear face"""
        torch = self.torch
        small = img.copy()
        small.thumbnail((1600, 1600))
        try:
            boxes, probs = self.mtcnn.detect(small)
        except Exception:
            return []
        if boxes is None:
            return []
        keep = [i for i, p in enumerate(probs) if p is not None and p >= 0.95
                and min(boxes[i][2] - boxes[i][0], boxes[i][3] - boxes[i][1]) >= 40]
        if not keep:
            return []
        boxes = boxes[keep]
        try:
            crops = self.mtcnn.extract(small, boxes, None)
        except Exception:
            return []
        if crops is None:
            return []
        if crops.dim() == 3:
            crops = crops.unsqueeze(0)
        with torch.no_grad():
            e = self.facenet(crops.to(self.device))
            e = e / e.norm(dim=-1, keepdim=True)
        W, H = small.size
        out = []
        for b, v in zip(boxes, e.cpu().numpy()):
            frac = [round(float(b[0]) / W, 4), round(float(b[1]) / H, 4),
                    round(float(b[2]) / W, 4), round(float(b[3]) / H, 4)]
            out.append({"b": frac, "e": c.encode_vec(v)})
        return out


# ------------------------------------------------------------------ videos
def video_info(ffmpeg, path):
    """(duration_seconds, width, height, creation_date)"""
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        err = r.stderr
    except Exception:
        return None
    import re
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if not m:
        return None
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    w = h = 0
    m2 = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    if m2:
        w, h = int(m2.group(1)), int(m2.group(2))
    date = None
    m3 = re.search(r"creation_time\s*:\s*(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", err)
    if m3:
        try:
            date = datetime.fromisoformat(m3.group(1))
        except Exception:
            pass
    return dur, w, h, date


def video_frame(ffmpeg, path, at):
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(path),
                            "-frames:v", "1", "-vf", "scale=480:-2", "-f", "image2pipe", "-vcodec", "bmp", "-"],
                           capture_output=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if not r.stdout:
            return None
        import io
        return Image.open(io.BytesIO(r.stdout)).convert("RGB")
    except Exception:
        return None


def analyze_videos(videos, images, work):
    if not c.CFG["analyze_videos"]:
        log(t("videos_off"))
        return
    ffmpeg = c.find_ffmpeg()
    if not ffmpeg:
        log(t("no_ffmpeg"))
        return
    live = c.live_photo_parts(videos, images)
    candidates = [v for v in videos if v not in live]
    path = work / "videos.jsonl"
    done = read_jsonl(path)
    todo = [v for v in candidates if file_key(v) not in done]
    log(t("videos_start", len(candidates) - len(todo), len(todo), len(live)))
    vthumbs = work / "video_thumbs"
    vthumbs.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fout:
        for n, v in enumerate(todo, 1):
            key = file_key(v)
            info = video_info(ffmpeg, v)
            if info is None:
                rec = {"key": key, "path": str(v), "error": "unreadable"}
            else:
                dur, w, h, date = info
                hashes, mid = [], None
                for frac in (0.25, 0.5, 0.75):
                    fr = video_frame(ffmpeg, v, max(0.0, dur * frac - 0.05))
                    if fr is not None:
                        hashes.append(str(c.dhash(fr)))
                        if frac == 0.5:
                            mid = fr
                if mid is not None:
                    mid.thumbnail((640, 640))
                    mid.save(vthumbs / f"{item_id(key)}.jpg", "JPEG", quality=80)
                if date is None:
                    date = datetime.fromtimestamp(v.stat().st_mtime)
                rec = {"key": key, "path": str(v), "kind": "video", "duration": round(dur, 2),
                       "w": w, "h": h, "size": v.stat().st_size, "date": date.isoformat(), "hashes": hashes}
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
            if n % 25 == 0 or n == len(todo):
                log(t("videos_progress", n, len(todo)))


# ------------------------------------------------------------------ main
def main():
    global LOG_PATH
    if c.CFG is None:
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", help="iCloud Photos folder (default: config.json / auto-detect)")
    ap.add_argument("--test", type=int, default=0, help="only analyze the first N photos")
    ap.add_argument("--all", action="store_true", help="analyze everything without asking")
    ap.add_argument("--copy", action="store_true", help="also copy photos into topic folders")
    args = ap.parse_args()

    if not args.test and not args.all:
        print(t("menu"))
        if input(t("menu_ask")).strip() == "1":
            args.test = 200

    base = c.output_dir()
    out = base.with_name(base.name + "_TEST") if args.test else base
    work = out / "_work"
    work.mkdir(parents=True, exist_ok=True)
    LOG_PATH = work / "log.txt"

    log("=" * 60)
    log(" " + t("title_analyze"))
    log("=" * 60)

    source = c.find_source(args.source)
    if source is None:
        log(t("no_source"))
        log(t("paste_source"))
        source = Path(input("> ").strip().strip('"'))
        if not source.is_dir():
            log(t("folder_not_found"))
            return
    log(t("source", source))
    log(t("output", out))
    try:
        if out.resolve().is_relative_to(source.resolve()):
            log(t("output_inside"))
            return
    except Exception:
        pass

    log(t("scanning"))
    images, videos = [], []
    for root, _, files in os.walk(source):
        for f in files:
            p = Path(root) / f
            ext = p.suffix.lower()
            if ext in c.IMAGE_EXT:
                images.append(p)
            elif ext in c.VIDEO_EXT:
                videos.append(p)
    images.sort()
    videos.sort()
    all_images = list(images)
    if args.test:
        images = images[: args.test]
        videos = videos[: max(1, args.test // 10)]
    log(t("found", len(images), len(videos)))

    models = Models() if images else None

    # ---- photos (resumable)
    analysis_path = work / "analysis.jsonl"
    done = read_jsonl(analysis_path)
    todo = [p for p in images if file_key(p) not in done]
    log(t("progress_photos", len(images) - len(todo), len(todo)))
    t0 = time.time()
    BATCH = 32
    with open(analysis_path, "a", encoding="utf-8") as fout:
        for i in range(0, len(todo), BATCH):
            batch = todo[i: i + BATCH]
            recs, imgs = [], []
            for p in batch:
                try:
                    img = c.open_image(p)
                except Exception as e:
                    log(t("cannot_open", p.name, e))
                    rec = {"key": file_key(p), "path": str(p), "error": str(e)}
                    fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    done[rec["key"]] = rec
                    continue
                date, camera = c.exif_info(p)
                sharp, bright = c.sharpness_brightness(img)
                rec = {
                    "key": file_key(p), "path": str(p),
                    "date": date.isoformat() if date else None,
                    "camera": camera, "w": img.width, "h": img.height,
                    "sharpness": round(sharp, 2), "brightness": round(bright, 2),
                    "dhash": str(c.dhash(img)),
                }
                if models.ready:
                    rec["faces"] = models.faces(img)
                recs.append(rec)
                small = img.copy()
                small.thumbnail((448, 448))
                imgs.append(small)
            if recs and models.ready:
                vecs, probs = models.clip_batch(imgs)
                for rec, v, pr in zip(recs, vecs, probs):
                    rec["clip"] = c.encode_vec(v)
                    rec["probs"] = {models.cat_names[j]: round(float(pr[j]), 4) for j in range(len(pr))}
            for rec in recs:
                fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                done[rec["key"]] = rec
            fout.flush()
            n_done = min(i + BATCH, len(todo))
            elapsed = time.time() - t0
            speed = n_done / elapsed if elapsed > 0 else 0
            left = (len(todo) - n_done) / speed if speed > 0 else 0
            log(t("analyzed", n_done, len(todo), speed, left / 60))

    # ---- videos (resumable)
    if videos:
        analyze_videos(videos, all_images, work)

    records = [done[file_key(p)] for p in images if file_key(p) in done and "error" not in done[file_key(p)]]
    dup = set()
    for members, best in c.duplicate_groups(records):
        dup.update(k for k in members if k != best)
    log(t("dups_found", len(dup)))

    if args.copy:
        copy_to_folders(records, dup, out)
    log("")
    log(t("done_analyze"))


def copy_to_folders(records, dup, out):
    """Optional: copy photos into topic / year folders (originals untouched)."""
    docs, shots = c.role_category("documents"), c.role_category("screenshots")
    counts, report = {}, []
    for idx, r in enumerate(records):
        p = Path(r["path"])
        cat, conf = c.top_category(r)
        if c.is_screenshot(r) and shots:
            cat = shots
        year = (r.get("date") or "")[:4] or "Undated"
        if idx in dup:
            target = Path("Delete_Candidates") / "Duplicates"
        elif cat not in (shots, docs) and (r["sharpness"] < c.TH["blur"] or r["brightness"] < c.TH["dark"]):
            target = Path("Delete_Candidates") / "Blurry_or_Dark"
        else:
            target = Path(cat) / year
        folder = out / target
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / p.name
        if not (dest.exists() and dest.stat().st_size == p.stat().st_size):
            k = 2
            while dest.exists():
                dest = folder / f"{p.stem}_{k}{p.suffix}"
                k += 1
            try:
                shutil.copy2(p, dest)
            except Exception as e:
                log(t("cannot_open", p.name, e))
                continue
        counts[str(target.parts[0])] = counts.get(str(target.parts[0]), 0) + 1
        report.append([p.name, str(p), cat, f"{conf:.2f}", f"{r['sharpness']:.0f}", str(target)])
    with open(out / "report.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "original_path", "topic", "confidence", "sharpness", "copied_to"])
        w.writerows(report)
    for k in sorted(counts):
        log(f"  {k:<40} {counts[k]:>6}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n" + t("stopped"))
    except Exception:
        import traceback
        traceback.print_exc()
        print("\n" + t("crash"))
