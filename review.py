# -*- coding: utf-8 -*-
"""
iCloud Photo Cleaner - step 2: review

Builds a single review page from the analysis (no re-scan) and opens it in your
browser. You mark photos to delete and save the list. Deletes nothing itself.
"""
import sys
import json
import shutil
import hashlib
import argparse
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze as az

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

CLEANUP = {
    "dups":    {"name": "Duplicates", "group": "cleanup",
                "help": "Several shots of the same moment. The best one in each group is marked green KEEP; the others are pre-selected for deletion. Click a photo to change it."},
    "blurry":  {"name": "Blurry / Dark", "group": "cleanup",
                "help": "Very low sharpness or very dark. All pre-selected; click the ones you want to keep."},
    "shots":   {"name": "Screenshots", "group": "cleanup",
                "help": "Phone screenshots. Nothing pre-selected: use 'Select all' and then unselect the ones you still need."},
    "docs":    {"name": "Documents / Receipts", "group": "cleanup",
                "help": "Photos of documents, receipts and notes. Nothing pre-selected."},
    "me":      {"name": "Me", "group": "rest",
                "help": "Photos where your face was recognized. Nothing pre-selected."},
}


def find_analysis(out):
    cands = [out / "_work" / "analysis.jsonl",
             out.with_name(out.name + "_TEST") / "_work" / "analysis.jsonl"]
    found = [c for c in cands if c.exists()]
    return max(found, key=lambda c: c.stat().st_size) if found else None


def load(path):
    recs = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if "error" not in r:
                recs[r["path"]] = r
    return [r for r in recs.values() if Path(r["path"]).exists()]  # deleted ones disappear


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(az.DEFAULT_OUTPUT))
    args = ap.parse_args()
    out = Path(args.output)

    analysis = find_analysis(out)
    if analysis is None:
        print("No analysis found. Run 1_ANALYZE.bat first.")
        return
    if "_TEST" in str(analysis):
        print("NOTE: only the TEST analysis was found. Run 1_ANALYZE.bat with option 2 to analyze everything.")
    records = load(analysis)
    print(f"Loaded the analysis of {len(records)} photos.")

    sections = {k: [] for k in CLEANUP}
    for k in az.CATEGORIES:
        if k not in ("Screenshots", "Documents_and_Receipts"):
            sections["t_" + k] = []
    sections["t_" + az.OTHER] = []

    in_group = set()
    for gi, (members, best) in enumerate(az.duplicate_groups(records)):
        for k in sorted(members, key=lambda k: k != best):
            in_group.add(k)
            sections["dups"].append((k, k != best, gi, k == best))
    for i, r in enumerate(records):
        if i in in_group:
            continue
        cat, _ = az.top_category(r)
        if az.is_screenshot(r) or cat == "Screenshots":
            sections["shots"].append((i, False, None, False))
        elif cat == "Documents_and_Receipts":
            sections["docs"].append((i, False, None, False))
        elif r["sharpness"] < az.BLUR_THRESHOLD or r["brightness"] < az.DARK_THRESHOLD:
            sections["blurry"].append((i, True, None, False))
        else:
            me = (r.get("me") or 0) >= az.ME_THRESHOLD
            if me:
                sections["me"].append((i, False, None, False))
            if not (me and cat == "People"):
                sections.setdefault("t_" + cat, []).append((i, False, None, False))
    for k, v in sections.items():
        if k.startswith("t_") or k == "me":
            v.sort(key=lambda t: records[t[0]].get("date") or "", reverse=True)

    folder = out / "_review"
    thumbs = folder / "thumbs"
    old = folder / "t"   # index-named cache from early versions: unsafe, remove
    if old.is_dir():
        shutil.rmtree(old, ignore_errors=True)
    thumbs.mkdir(parents=True, exist_ok=True)
    needed = sorted({i for v in sections.values() for (i, *_) in v})
    print(f"Preparing thumbnails for {len(needed)} photos (cached after the first run)...")
    data = {}
    for n, i in enumerate(needed, 1):
        r = records[i]
        p = Path(r["path"])
        # cache key = path + size + mtime, so a thumbnail can never belong to another photo
        tid = hashlib.sha1(r["key"].encode("utf-8")).hexdigest()[:20]
        t = thumbs / f"{tid}.jpg"
        if not t.exists():
            try:
                img = az.open_image(p)
                img.thumbnail((640, 640))
                img.save(t, "JPEG", quality=80)
            except Exception as e:
                print(f"  cannot open: {p.name} ({e})")
                continue
        data[i] = {"path": str(p), "name": p.name, "size": p.stat().st_size,
                   "date": (r.get("date") or "")[:10], "t": f"thumbs/{tid}.jpg"}
        if n % 250 == 0:
            print(f"  {n}/{len(needed)}")

    def pack(lst):
        return [{**data[i], "sel": sel, "grp": g, "best": best}
                for (i, sel, g, best) in lst if i in data]

    payload = {k: pack(v) for k, v in sections.items()}
    meta = dict(CLEANUP)
    for k in sections:
        if k.startswith("t_"):
            meta[k] = {"name": k[2:].replace("_and_", " & ").replace("_", " "), "group": "rest",
                       "help": "Photos the tool put under this topic. Nothing pre-selected; click any you don't need."}
    embed = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
    html = PAGE.replace("/*DATA*/", embed(payload)).replace("/*META*/", embed(meta))
    page = folder / "REVIEW.html"
    page.write_text(html, encoding="utf-8")
    print("")
    for k, v in payload.items():
        if v:
            print(f"  {meta[k]['name']:<25} {len(v):>6}")
    print(f"\nPage: {page}")
    webbrowser.open(page.resolve().as_uri())


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Photo Review</title>
<style>
:root{--bg:#111;--card:#1c1c1e;--text:#f2f2f7;--dim:#8e8e93;--red:#ff453a;--green:#30d158;--blue:#0a84ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px -apple-system,Segoe UI,sans-serif}
header{position:sticky;top:0;z-index:5;background:rgba(17,17,17,.92);backdrop-filter:blur(12px);border-bottom:1px solid #2c2c2e;padding:12px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
h1{font-size:18px;margin:0 12px 0 0}
.tabs{display:flex;gap:6px;flex-wrap:wrap}
.tab{background:var(--card);border:0;color:var(--text);padding:8px 14px;border-radius:18px;cursor:pointer;font-size:14px}
.tab.on{background:var(--blue)}
.label{color:var(--dim);font-size:12px;align-self:center;margin:0 4px 0 10px;text-transform:uppercase;letter-spacing:.5px}
.tab b{opacity:.7;font-weight:500;margin-left:4px}
.right{margin-left:auto;display:flex;gap:12px;align-items:center}
#sum{color:var(--dim)}#sum b{color:var(--red)}
.btn{background:var(--red);color:#fff;border:0;padding:9px 16px;border-radius:10px;cursor:pointer;font-weight:600}
.btn.alt{background:var(--card)}
main{padding:16px 20px 80px}
.help{color:var(--dim);margin:4px 0 14px;max-width:900px;line-height:1.45}
.tools{display:flex;gap:8px;margin-bottom:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:6px}
.grp{background:#18181a;border-radius:12px;padding:8px;margin-bottom:10px}
.grp .grid{grid-template-columns:repeat(auto-fill,minmax(200px,1fr))}
.ph{position:relative;aspect-ratio:1;border-radius:8px;overflow:hidden;cursor:pointer;background:#000;outline:3px solid transparent;outline-offset:-3px}
.ph img{width:100%;height:100%;object-fit:cover;display:block;transition:opacity .15s}
.ph.sel{outline-color:var(--red)}.ph.sel img{opacity:.45}
.ph .badge{position:absolute;top:6px;left:6px;font-size:11px;font-weight:700;padding:3px 7px;border-radius:6px;background:var(--green);color:#000}
.ph.sel .badge{background:var(--red);color:#fff}
.ph .x{position:absolute;inset:0;display:none;align-items:center;justify-content:center;font-size:44px;color:var(--red);font-weight:800;pointer-events:none}
.ph.sel .x{display:flex}
.ph .info{position:absolute;bottom:0;left:0;right:0;padding:4px 6px;font-size:11px;background:linear-gradient(transparent,rgba(0,0,0,.8));color:#ddd}
.ph .zoom{position:absolute;top:6px;right:6px;background:rgba(0,0,0,.6);border:0;color:#fff;border-radius:6px;padding:2px 7px;cursor:zoom-in;font-size:13px}
#lb{position:fixed;inset:0;background:rgba(0,0,0,.92);display:none;align-items:center;justify-content:center;z-index:9;cursor:zoom-out}
#lb img{max-width:92vw;max-height:88vh;border-radius:8px}
#lb div{position:absolute;bottom:20px;color:#ccc}
.empty{color:var(--dim);padding:40px;text-align:center}
</style></head><body>
<header>
  <h1>Photo Review</h1>
  <div class="tabs" id="tabs"></div>
  <div class="right"><span id="sum"></span>
    <button class="btn" onclick="save()">Save delete list</button></div>
</header>
<main id="main"></main>
<div id="lb" onclick="this.style.display='none'"><img><div></div></div>
<script>
const DATA = /*DATA*/;
const META = /*META*/;
const load = k => { try { return new Set(JSON.parse(localStorage.getItem(k) || "[]")); } catch(e) { return new Set(); } };
let selected = load("pc_selected"), seen = load("pc_seen");
for (const k in DATA) for (const f of DATA[k]) if (!seen.has(f.path)) { if (f.sel) selected.add(f.path); seen.add(f.path); }
const store = () => { try { localStorage.setItem("pc_selected", JSON.stringify([...selected])); localStorage.setItem("pc_seen", JSON.stringify([...seen])); } catch(e) {} };
store();
let active = Object.keys(META).find(k => DATA[k] && DATA[k].length) || "dups";
const all = {}; for (const k in DATA) for (const f of DATA[k]) all[f.path] = f;
const mb = b => (b/1048576).toFixed(b > 1e9 ? 0 : 1);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

function tabs(){
  const btn = k => { const s = DATA[k].filter(f => selected.has(f.path)).length;
    return `<button class="tab ${k===active?'on':''}" onclick="active='${k}';draw()">${esc(META[k].name)}<b>${s}/${DATA[k].length}</b></button>`; };
  const ks = Object.keys(META).filter(k => DATA[k] && DATA[k].length);
  document.getElementById("tabs").innerHTML =
    `<span class="label">Clean up</span>` + ks.filter(k => META[k].group==="cleanup").map(btn).join("") +
    `<span class="label">Everything else</span>` + ks.filter(k => META[k].group==="rest").map(btn).join("");
  let n=0, b=0; for (const p of selected) if (all[p]) { n++; b += all[p].size; }
  document.getElementById("sum").innerHTML = `To delete: <b>${n}</b> photos · ${mb(b)} MB`;
}
function card(f){
  const s = selected.has(f.path);
  const badge = f.best ? `<span class="badge">${s ? 'DELETE' : 'KEEP'}</span>` : '';
  return `<div class="ph ${s?'sel':''}" data-p="${encodeURIComponent(f.path)}" onclick="toggle(this)">
    <img loading="lazy" src="${f.t}">${badge}<span class="x">✕</span>
    <button class="zoom" onclick="event.stopPropagation();zoom(this.parentNode)">⤢</button>
    <div class="info">${esc(f.date)} · ${mb(f.size)} MB</div></div>`;
}
function draw(){
  tabs();
  const L = DATA[active], m = META[active];
  let h = `<p class="help">${esc(m.help)}</p>
    <div class="tools"><button class="btn alt" onclick="bulk(true)">Select all</button>
    <button class="btn alt" onclick="bulk(false)">Select none</button></div>`;
  if (!L.length) h += `<div class="empty">No photos here.</div>`;
  else if (active === "dups") {
    const g = {}; for (const f of L) (g[f.grp] = g[f.grp] || []).push(f);
    h += Object.values(g).map(u => `<div class="grp"><div class="grid">${u.map(card).join("")}</div></div>`).join("");
  } else h += `<div class="grid">${L.map(card).join("")}</div>`;
  document.getElementById("main").innerHTML = h;
}
function toggle(el){
  const p = decodeURIComponent(el.dataset.p);
  selected.has(p) ? selected.delete(p) : selected.add(p);
  store(); el.outerHTML = card(all[p]); tabs();
}
function bulk(on){
  for (const f of DATA[active]) {
    if (on && f.best) continue;   // never bulk-select the best shot of a duplicate group
    on ? selected.add(f.path) : selected.delete(f.path);
  }
  store(); draw();
}
function zoom(el){ const f = all[decodeURIComponent(el.dataset.p)]; const lb = document.getElementById("lb");
  lb.querySelector("img").src = f.t; lb.querySelector("div").textContent = f.name + " · " + f.date; lb.style.display = "flex"; }
function save(){
  const list = [...selected].filter(p => all[p]);
  if (!list.length) { alert("No photos selected."); return; }
  const blob = new Blob([list.join("\r\n")], {type:"text/plain;charset=utf-8"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "delete_list.txt"; a.click();
  document.getElementById("sum").innerHTML += " · <span style='color:#30d158'>saved to your Downloads folder</span>";
}
document.addEventListener("keydown", e => { if (e.key === "Escape") document.getElementById("lb").style.display = "none"; });
draw();
</script></body></html>
"""

if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print("\nSomething went wrong. Please open an issue on GitHub with the message above.")
