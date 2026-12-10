# 📸 iCloud Photo Cleaner

[![tests](https://github.com/Astrelia1/icloud-photo-cleaner/actions/workflows/tests.yml/badge.svg)](https://github.com/Astrelia1/icloud-photo-cleaner/actions/workflows/tests.yml)

**Clean up thousands of iCloud photos in an evening, using AI that runs on your own PC.**

iCloud Photo Cleaner scans the iCloud Photos folder on your Windows PC and opens **one review page** where you can quickly get rid of what you don't need:

- 🔁 **Duplicates and burst shots.** Similar photos are grouped, and the best one in each group is kept.
- 🌫️ **Blurry and dark photos**
- 📱 **Screenshots** and 🧾 **photos of documents and receipts**
- 🎬 **Duplicate videos** and **short accidental clips** (Live Photos are never touched)
- 🗂️ **Everything else, sorted by topic:** Nature, People, Travel, Pets, Food, Vehicles, Tech, Sports & Outdoors… plus **Me**: the tool groups faces into people and you just click *"this is me"*

Click the photos to mark them, save the list, then delete them. iCloud syncs the deletion to your iPhone.

> 🔒 **Your photos never leave your computer.** Every step runs locally on your GPU. Nothing is uploaded.
>
> 🌍 English and Turkish interface (follows your Windows language). Settings in a simple `config.json`.

---

## How it works

```
iCloud Photos folder on your PC
        │  1 Analyze   AI analysis (read-only)
        ▼
analysis.jsonl   duplicate fingerprint, sharpness, topic and faces for every photo (+ videos.jsonl)
        │  2 Review    review page opens in your browser
        ▼
delete_list.txt  the photos you marked
        │  3 Delete    deletes them from the iCloud folder
        ▼
iPhone › Albums › Recently Deleted   (recoverable for 30 days)
```

| What | How |
|---|---|
| Topic of each photo | [CLIP](https://github.com/openai/CLIP) `openai/clip-vit-large-patch14`, zero-shot |
| Finding you | [FaceNet](https://github.com/timesler/facenet-pytorch) (MTCNN + InceptionResnetV1) face embeddings, grouped into people; you pick which group is you |
| Duplicates | dHash fingerprint combined with CLIP similarity |
| Blurry / dark photos | Laplacian variance and mean brightness |
| Videos | ffmpeg (bundled via `imageio-ffmpeg`): length + fingerprints of 3 frames |

## Quick start (no Python needed)

1. **Download `iCloudPhotoCleaner.zip`** from the [latest release](https://github.com/Astrelia1/icloud-photo-cleaner/releases) and extract it.
2. **Make your photos available offline.** In File Explorer, right-click *iCloud Photos* → **Always keep on this device**, then wait for the download to finish.
3. **Double-click `iCloudPhotoCleaner.cmd`.**
   - If Windows asks whether to run it, click **More info → Run anyway** (or **Run**).
   - The first start downloads what the program needs: the official Python runtime from python.org (its SHA-256 checksum is verified), PyTorch with GPU support and the AI models. That's about 4 GB, only once, into `%LOCALAPPDATA%\iCloudPhotoCleaner`. Delete that folder to remove everything.
   - Why a `.cmd` and not an `.exe`? Python programs packed into an .exe are often [wrongly flagged as malware](https://github.com/hankhank10/false-positive-malware-reporting) by antivirus software. The zip contains only readable text files, so there is nothing to misjudge, and you can open `iCloudPhotoCleaner.cmd` in Notepad to see exactly what it does.
4. **Use the menu:**
   - `1` **Analyze**: choose a 200-photo trial or your whole library. It needs nothing from you after that, so you can leave it running overnight. An RTX 5080 handles about 6,000 photos in roughly 25 minutes.
   - `2` **Review**: a page opens in your browser.
     - **Clean up** tabs: Duplicates, Blurry / Dark, Screenshots, Documents / Receipts, Duplicate videos, Short clips
     - **Everything else** tabs: Me, Nature & Landscapes, People, …
     - In **Me**, click the face groups that are you (the same person can show up in a few groups). Your photos appear below, and the page remembers your choice.
     - Click a photo to select it and ⤢ to enlarge it. When you're done, press **Save delete list**.
   - `3` **Delete**: type `DELETE` to confirm (`SIL` in Turkish). ⚠️ **The first run deletes only 5 items.** Check that they show up on your iPhone under *Albums → Recently Deleted*, then run it again to delete the rest.
   - `4` **Settings**: opens `config.json` in Notepad (see [Customize](#customize)).

### Requirements

- Windows 10 or 11 (64-bit)
- [iCloud for Windows](https://apps.microsoft.com/detail/9pktq5699m62) with **Photos** turned on
- An NVIDIA GPU is recommended (CUDA 12.8 build, RTX 20 to RTX 50 cards). It also runs on the CPU, just much slower.
- About 5 GB of free disk space

### Run from source (developers)

Install Python 3.10–3.13 from [python.org](https://www.python.org/downloads/) (tick *"Add python.exe to PATH"*), download this repo and double-click `1_ANALYZE.bat`, then `2_REVIEW.bat` and `3_DELETE.bat`. The first run installs everything into a local `.venv` folder.

## Safety

- The analysis is **read-only**. It never changes anything in your iCloud folder.
- Only files that the analysis knows about can be deleted. Any other path written into the list is ignored.
- Deleted photos go to the Windows Recycle Bin when possible, and they stay in iPhone's **Recently Deleted** for 30 days.
- Whether a deletion on your PC syncs to iCloud depends on your iCloud for Windows version (Apple documents it for 14.2 and later). That is why the first run is a 5-photo test.
- Live Photos: the video half of a Live Photo is never listed, so it can't be deleted by accident.
- Every step can be resumed. If the analysis is interrupted, run it again and it continues where it stopped.

## Customize

Everything is in **`config.json`** (open it with Notepad). No code needed.

| Setting | Default | What it does |
|---|---|---|
| `language` | `auto` | `auto` follows Windows, or set `en` / `tr` |
| `source_folder` | *(auto)* | Your iCloud Photos folder, if it isn't found automatically. Use forward slashes: `D:/iCloud Photos/Photos` |
| `output_folder` | `Pictures/PhotoCleaner` | Where the analysis and review page are kept |
| `analyze_videos` | `true` | Set to `false` to skip videos |
| `thresholds.blur` | `35` | Sharpness below this counts as blurry (lower = stricter) |
| `thresholds.duplicate_*` | `6` / `0.93` | How alike two photos must be to count as duplicates |
| `thresholds.face_same_person` | `0.60` | Higher = stricter grouping of faces |
| `thresholds.short_video_seconds` | `3` | Videos shorter than this are listed as *Short clips* |
| `categories` | Nature, People, … | Topic groups, their names in each language and plain-English descriptions |

**Add your own topic:** copy a block in `categories` and change it. CLIP understands plain English:

```json
"Fishing": {
  "label": {"en": "Fishing", "tr": "Balık"},
  "prompts": ["a photo of a person holding a large carp", "a photo of fishing rods by a lake"]
}
```

New topics apply to photos analysed from then on. To re-sort your whole library, delete `PhotoCleaner\_work\analysis.jsonl` and run the analysis again. Thresholds apply immediately the next time you open the review page.

If `config.json` has a typo, the tool tells you the line and column instead of starting.

**Prefer folders?** Running `.venv\Scripts\python.exe analyze.py --all --copy` also copies every photo into topic and year folders, without touching the originals.

## Troubleshooting

| Problem | Fix |
|---|---|
| `401 Unauthorized … huggingface.co` | An expired Hugging Face login is left on your PC. The tool already ignores it; if the error persists, run `hf auth logout`. |
| Setup failed or was interrupted | Start `iCloudPhotoCleaner.cmd` again; it continues where it stopped. To start over, delete `%LOCALAPPDATA%\iCloudPhotoCleaner\runtime`. (Source version: delete `.venv` and run `1_ANALYZE.bat`.) |
| "Could not find your iCloud Photos folder" | Paste the folder path from File Explorer's address bar when the tool asks, or set `source_folder` in Settings. |
| Very slow (~1 photo/s) | The tool is running on your CPU. Check that you have an NVIDIA GPU and an up-to-date driver. |
| Deleted photos don't disappear on iPhone | Your iCloud for Windows version doesn't sync deletions. Delete them on your iPhone or at iCloud.com instead. |

## Development

The tests run the whole pipeline (analyze → review → delete → review again) on generated photos and videos, without downloading the AI models. They also cover `config.json`, the Turkish interface, face grouping, duplicate videos and Live Photo protection.

```
pip install pillow pillow-heif numpy imageio-ffmpeg pytest
python -m pytest tests -q
```

Code layout: `common.py` (settings and shared logic) · `i18n.py` (all text, add a language here) · `analyze.py` · `review.py` · `delete.py` · `launcher.py` (menu and first-start setup) · `starter/iCloudPhotoCleaner.cmd`.

**Releases:** publishing a GitHub release makes GitHub Actions pack the zip (pinning the Python checksum), install it from scratch on Windows, analyse test photos with the real AI models and, only if all of that passes, attach `iCloudPhotoCleaner.zip` to the release.

They run automatically on Windows and Linux for every push.

## Roadmap ideas

- [x] Settings file (`config.json`)
- [x] Turkish interface
- [x] Find *Me* without reference photos (face grouping)
- [x] Videos: duplicates and short clips
- [x] One-click start, no Python needed
- [ ] Code-signed .exe (e.g. via the free [SignPath Foundation](https://signpath.org/) program for open-source projects)
- [ ] Export topic groups as albums (iPhone Shortcuts / macOS)
- [ ] macOS support
- [ ] More UI languages

Contributions and issues are welcome!

## Disclaimer

This project is not affiliated with or endorsed by Apple Inc. *iCloud* and *iPhone* are trademarks of Apple Inc. Use at your own risk, and always check your selection before deleting.

## License

[MIT](LICENSE)
