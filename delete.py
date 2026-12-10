# -*- coding: utf-8 -*-
"""
iCloud Photo Cleaner - step 3: delete

Deletes the photos in delete_list.txt (saved from the review page) from your
iCloud Photos folder. Files go to the Windows Recycle Bin when possible; iCloud
syncs the deletion and keeps them in "Recently Deleted" on your iPhone for 30 days.

Safety:
- Only files known to the analysis can be deleted.
- The very first run deletes just 5 photos so you can confirm that the deletion
  actually syncs to your iPhone before deleting the rest.
- You must type DELETE to confirm.
"""
import os
import sys
import json
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze as az

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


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
    downloads = az.HOME / "Downloads"
    cands = sorted(downloads.glob("delete_list*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0] if cands else None


def known_paths():
    paths = set()
    for name in (az.DEFAULT_OUTPUT.name, az.DEFAULT_OUTPUT.name + "_TEST"):
        a = az.DEFAULT_OUTPUT.with_name(name) / "_work" / "analysis.jsonl"
        if a.exists():
            with open(a, encoding="utf-8") as f:
                for line in f:
                    try:
                        paths.add(os.path.normcase(json.loads(line)["path"]))
                    except Exception:
                        pass
    return paths


def main():
    lst = find_list()
    if lst is None:
        print("No delete_list.txt found in your Downloads folder.")
        print("Open the review page (2_REVIEW.bat) and click 'Save delete list' first.")
        return
    print(f"List: {lst}")
    paths = [s.strip() for s in lst.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    known = known_paths()
    valid = [p for p in paths if os.path.normcase(p) in known and Path(p).exists()]
    skipped = len(paths) - len(valid)
    print(f"{len(paths)} photos in the list, {len(valid)} can be deleted"
          + (f" ({skipped} already gone or unknown, skipped)" if skipped else ""))
    if not valid:
        return

    marker = az.DEFAULT_OUTPUT / "_work" / "sync_test_done.txt"
    tested = marker.exists()
    print("")
    if not tested:
        print("FIRST RUN: only 5 photos will be deleted as a sync test.")
        print("Afterwards, check on your iPhone that they appear in Photos > Albums > Recently Deleted.")
        chosen = valid[:5]
    else:
        chosen = valid
    for p in chosen[:5]:
        print("   ", Path(p).name)
    if len(chosen) > 5:
        print(f"    ... and {len(chosen) - 5} more")
    print("")
    if input(f"Type DELETE (in capitals) and press Enter to delete {len(chosen)} photos from iCloud: ").strip() != "DELETE":
        print("Cancelled. Nothing was deleted.")
        return

    ok, failed = [], []
    for n, p in enumerate(chosen, 1):
        (ok if send_to_trash(p) else failed).append(p)
        if n % 50 == 0:
            print(f"  {n}/{len(chosen)}")
    print(f"\nDeleted: {len(ok)}   Failed: {len(failed)}")
    for p in failed[:10]:
        print("  failed:", p)

    log = lst.with_name("deleted_log.txt")
    with open(log, "a", encoding="utf-8") as f:
        f.write("\n".join(ok) + "\n")
    print(f"Log of deleted files: {log}")

    if not tested and ok:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("\n".join(ok), encoding="utf-8")
        print("")
        print("NOW CHECK: wait 1-2 minutes, then on your iPhone open")
        print("   Photos > Albums > Recently Deleted")
        print("  - If they are there: run 3_DELETE.bat again to delete the rest.")
        print("  - If not: STOP. Your iCloud for Windows version may not sync deletions;")
        print("    delete the photos from your iPhone or iCloud.com instead.")
    elif ok:
        print("They stay in 'Recently Deleted' on your iPhone for 30 days if you change your mind.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print("\nSomething went wrong. Please open an issue on GitHub with the message above.")
