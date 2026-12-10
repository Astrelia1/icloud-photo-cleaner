# 📸 iCloud Photo Cleaner

[![tests](https://github.com/Astrelia1/icloud-photo-cleaner/actions/workflows/tests.yml/badge.svg)](https://github.com/Astrelia1/icloud-photo-cleaner/actions/workflows/tests.yml)

**Clean up thousands of iCloud photos in an evening, using AI that runs on your own PC.**

iCloud Photo Cleaner scans the iCloud Photos folder on your Windows PC and opens **one review page** where you can quickly get rid of what you don't need:

- 🔁 **Duplicates and burst shots.** Similar photos are grouped, and the best one in each group is kept.
- 🌫️ **Blurry and dark photos**
- 📱 **Screenshots** and 🧾 **photos of documents and receipts**
- 🗂️ **Everything else, sorted by topic:** *Me* (face recognition), Nature, People, Travel, Pets, Food, Vehicles, Tech, Sports & Outdoors…

Click the photos to mark them, save the list, then delete them. iCloud syncs the deletion to your iPhone.

> 🔒 **Your photos never leave your computer.** Every step runs locally on your GPU. Nothing is uploaded.

---

## How it works

```
iCloud Photos folder on your PC
        │  1_ANALYZE.bat   AI analysis (read-only)
        ▼
analysis.jsonl   duplicate fingerprint, sharpness, topic and face similarity for every photo
        │  2_REVIEW.bat    review page opens in your browser
        ▼
delete_list.txt  the photos you marked
        │  3_DELETE.bat    deletes them from the iCloud folder
        ▼
iPhone › Albums › Recently Deleted   (recoverable for 30 days)
```

| What | How |
|---|---|
| Topic of each photo | [CLIP](https://github.com/openai/CLIP) `openai/clip-vit-large-patch14`, zero-shot |
| Recognising you | [FaceNet](https://github.com/timesler/facenet-pytorch) (MTCNN + InceptionResnetV1), compared with 5–10 reference photos of you |
| Duplicates | dHash fingerprint combined with CLIP similarity |
| Blurry / dark photos | Laplacian variance and mean brightness |

## Requirements

- Windows 10 or 11
- [iCloud for Windows](https://apps.microsoft.com/detail/9pktq5699m62) with **Photos** turned on
- Python 3.10–3.13 from [python.org](https://www.python.org/downloads/). Tick *"Add python.exe to PATH"* when installing.
- An NVIDIA GPU is recommended. The installer uses CUDA 12.8, which works with RTX 20 to RTX 50 cards. The tool also runs on the CPU, just much slower.
- About 5 GB of disk space for the one-time setup

## Quick start

1. **Download** this repo (green *Code* button → *Download ZIP*) and extract it.
2. **Make your photos available offline.** In File Explorer, right-click *iCloud Photos* → **Always keep on this device**, then wait for the download to finish.
3. **Analyze:** double-click `1_ANALYZE.bat`.
   - The first run installs everything into a local `.venv` folder. This takes 10–15 minutes and only happens once.
   - A `_MY_REFERENCE_PHOTOS` folder opens. Drop in **5–10 clear photos of only you**. They are used to build the *Me* group.
   - Choose `1` for a 200-photo trial or `2` for your whole library. An RTX 5080 handles about 6,000 photos in roughly 25 minutes.
4. **Review:** double-click `2_REVIEW.bat`. A page opens in your browser:
   - **Clean up** tabs: Duplicates, Blurry / Dark, Screenshots, Documents / Receipts
   - **Everything else** tabs: Me, Nature & Landscapes, People, …
   - Click a photo to select it and ⤢ to enlarge it. When you're done, press **Save delete list**.
5. **Delete:** double-click `3_DELETE.bat` and type `DELETE` to confirm.
   - ⚠️ **The first run deletes only 5 photos.** Check that they show up on your iPhone under *Albums → Recently Deleted*, then run it again to delete the rest.

## Safety

- The analysis is **read-only**. It never changes anything in your iCloud folder.
- Only files that the analysis knows about can be deleted. Any other path written into the list is ignored.
- Deleted photos go to the Windows Recycle Bin when possible, and they stay in iPhone's **Recently Deleted** for 30 days.
- Whether a deletion on your PC syncs to iCloud depends on your iCloud for Windows version (Apple documents it for 14.2 and later). That is why the first run is a 5-photo test.
- Every step can be resumed. If the analysis is interrupted, run it again and it continues where it stopped.

## Customize

Edit the constants at the top of `analyze.py`:

| Setting | Default | What it does |
|---|---|---|
| `CATEGORIES` | Nature, People, … | Topic groups and their plain-English descriptions |
| `ME_THRESHOLD` | `0.62` | Face similarity needed to count a photo as *Me* |
| `BLUR_THRESHOLD` | `35` | Sharpness below this counts as blurry |
| `DUP_HAMMING` / `DUP_CLIP` | `6` / `0.93` | How strict duplicate detection is |

**Add your own topic:** add one line to `CATEGORIES`. CLIP understands plain English:

```python
"Fishing": ["a photo of a person holding a large carp", "a photo of fishing rods by a lake"],
"Work":    ["a photo of machine spare parts", "a photo of a tractor"],
```

Then run the analysis again. Already analysed photos are skipped, so to re-sort everything under the new topics, delete `PhotoCleaner\_work\analysis.jsonl` first.

**Prefer folders?** Running `.venv\Scripts\python.exe analyze.py --copy` also copies every photo into topic and year folders under `Pictures\PhotoCleaner`, without touching the originals.

## Troubleshooting

| Problem | Fix |
|---|---|
| `401 Unauthorized … huggingface.co` | An expired Hugging Face login is left on your PC. The tool already ignores it; if the error persists, run `hf auth logout`. |
| Setup failed | Delete the `.venv` folder and run `1_ANALYZE.bat` again. |
| "Could not find your iCloud Photos folder" | Paste the folder path from File Explorer's address bar when the tool asks for it. |
| Very slow (~1 photo/s) | The tool is running on your CPU. Check that you have an NVIDIA GPU and an up-to-date driver. |
| Deleted photos don't disappear on iPhone | Your iCloud for Windows version doesn't sync deletions. Delete them on your iPhone or at iCloud.com instead. |

## Development

The tests run the whole pipeline (analyze → review → delete → review again) on generated images, without downloading the AI models:

```
pip install pillow pillow-heif numpy pytest
python -m pytest tests -q
```

They run automatically on Windows and Linux for every push.

## Roadmap ideas

- [ ] Export topic groups as albums (iPhone Shortcuts / macOS)
- [ ] Videos: duplicate and short-clip detection
- [ ] macOS support
- [ ] More UI languages

Contributions and issues are welcome!

## Disclaimer

This project is not affiliated with or endorsed by Apple Inc. *iCloud* and *iPhone* are trademarks of Apple Inc. Use at your own risk, and always check your selection before deleting.

## License

[MIT](LICENSE)
