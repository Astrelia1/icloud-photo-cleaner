# -*- coding: utf-8 -*-
"""
iCloud Photo Cleaner - step 3: delete

Deletes the photos and videos in delete_list.txt (saved from the review page)
from your iCloud Photos folder. Files go to the Windows Recycle Bin when possible;
iCloud syncs the deletion and keeps them in "Recently Deleted" on your iPhone for 30 days.

Safety:
- Only files known to the analysis can be deleted.
- The very first run deletes just 5 items so you can confirm that the deletion
  actually syncs to your iPhone before deleting the rest.
- You must type the confirmation word (DELETE) to go ahead.
"""
import os
import sys
import json
import ctypes
from pathlib import Path

import common as c
from i18n import t


def send_to_trash(path):
    """Recycle Bin first; if the iCloud folder refuses, delete directly."""
    try:
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                        ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                        ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                        ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
        op = SHFILEOPSTRUCTW()
        op.wFunc = 3  # FO_DELETE
        op.pFrom = str(path) + "\0"
        op.fFlags = 0x40 | 0x10 | 0x4 | 0x400  # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
        ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    except Exception:
        pass
    if Path(path).exists():
        try:
            os.remove(path)
        except Exception:
            pass
    return not Path(path).exists()


def find_list():
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_file():
        return Path(sys.argv[1])
    downloads = c.HOME / "Downloads"
    cands = sorted(downloads.glob("delete_list*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0] if cands else None


def known_paths():
    """Only files the analysis knows about may be deleted."""
    paths = set()
    base = c.output_dir()
    for out in (base, base.with_name(base.name + "_TEST")):
        for name in ("analysis.jsonl", "videos.jsonl"):
            a = out / "_work" / name
            if a.exists():
                with open(a, encoding="utf-8") as f:
                    for line in f:
                        try:
                            paths.add(os.path.normcase(json.loads(line)["path"]))
                        except Exception:
                            pass
    return paths


def main():
    if c.CFG is None:
        return
    lst = find_list()
    if lst is None:
        print(t("no_list"))
        return
    print(t("list", lst))
    paths = [s.strip() for s in lst.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    known = known_paths()
    valid = [p for p in paths if os.path.normcase(p) in known and Path(p).exists()]
    skipped = len(paths) - len(valid)
    print(t("list_count", len(paths), len(valid)) + (t("list_skipped", skipped) if skipped else ""))
    if not valid:
        return

    marker = c.output_dir() / "_work" / "sync_test_done.txt"
    tested = marker.exists()
    print("")
    if not tested:
        print(t("first_run"))
        chosen = valid[:5]
    else:
        chosen = valid
    for p in chosen[:5]:
        print("   ", Path(p).name)
    if len(chosen) > 5:
        print(t("and_more", len(chosen) - 5))
    print("")
    if input(t("confirm", len(chosen))).strip() not in (t("confirm_word"), "DELETE"):
        print(t("cancelled"))
        return

    ok, failed = [], []
    for n, p in enumerate(chosen, 1):
        (ok if send_to_trash(p) else failed).append(p)
        if n % 50 == 0:
            print(f"  {n}/{len(chosen)}")
    print("\n" + t("deleted", len(ok), len(failed)))
    for p in failed[:10]:
        print(t("failed", p))

    log = lst.with_name("deleted_log.txt")
    with open(log, "a", encoding="utf-8") as f:
        f.write("\n".join(ok) + "\n")
    print(t("log", log))

    if not tested and ok:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("\n".join(ok), encoding="utf-8")
        print("\n" + t("check_now"))
    elif ok:
        print(t("recoverable"))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print("\n" + t("crash"))
