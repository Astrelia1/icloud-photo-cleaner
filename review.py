# -*- coding: utf-8 -*-
"""
iCloud Photo Cleaner - step 2: review

Builds a single review page from the analysis (no re-scan) and opens it in your
browser. You mark photos and videos to delete and save the list. Deletes nothing.
"""
import sys
import json
import shutil
import hashlib
import argparse
import webbrowser
from pathlib import Path

import numpy as np

import common as c
import i18n
from i18n import t

MAX_PEOPLE = 30          # face groups offered in the "Me" picker
MIN_PHOTOS_PER_PERSON = 3
FACES_PER_PERSON = 4


def tid(key, extra=""):
    return hashlib.sha1((key + extra).encode("utf-8")).hexdigest()[:20]


def find_work(out):
    cands = [out / "_work", out.with_name(out.name + "_TEST") / "_work"]
    found = [w for w in cands if (w / "analysis.jsonl").exists()]
    return max(found, key=lambda w: (w / "analysis.jsonl").stat().st_size) if found else None


def load(path):
    recs = {}
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if "error" not in r:
                    recs[r["path"]] = r
    return [r for r in recs.values() if Path(r["path"]).exists()]  # deleted ones disappear


def crop_face(rec, box, size=160):
    img = c.open_image(rec["path"])
    W, H = img.size
    x1, y1, x2, y2 = box[0] * W, box[1] * H, box[2] * W, box[3] * H
    m = 0.3 * max(x2 - x1, y2 - y1)
    cx, cy, half = (x1 + x2) / 2, (y1 + y2) / 2, max(x2 - x1, y2 - y1) / 2 + m
    face = img.crop((int(max(0, cx - half)), int(max(0, cy - half)), int(min(W, cx + half)), int(min(H, cy + half))))
    face.thumbnail((size, size))
    return face


def main():
    if c.CFG is None:
        return
    argparse.ArgumentParser().parse_args()
    lang = i18n.LANG
    work = find_work(c.output_dir())
    if work is None:
        print(t("no_analysis"))
        return
    if work.parent.name.endswith("_TEST"):
        print(t("only_test"))
    photos = load(work / "analysis.jsonl")
    videos = load(work / "videos.jsonl")
    print(t("loaded", len(photos), len(videos)))

    docs, shots_cat = c.role_category("documents"), c.role_category("screenshots")
    sections = {k: [] for k in ("dups", "blurry", "shots", "docs", "vdups", "vshort")}
    topics = [k for k in c.CATEGORIES if k not in (docs, shots_cat)] + [c.OTHER]
    for k in topics:
        sections["t_" + k] = []

    # ---- photos
    items = {}  # id -> item for the page

    def add(sec, rec, kind="photo", sel=False, grp=None, best=False):
        i = tid(rec["key"])
        items.setdefault(i, {"rec": rec, "kind": kind})
        sections[sec].append((i, sel, grp, best))

    in_group = set()
    for gi, (members, best) in enumerate(c.duplicate_groups(photos)):
        for k in sorted(members, key=lambda k: k != best):
            in_group.add(k)
            add("dups", photos[k], sel=k != best, grp=gi, best=k == best)
    for i, r in enumerate(photos):
        if i in in_group:
            continue
        cat, _ = c.top_category(r)
        if c.is_screenshot(r) or (shots_cat and cat == shots_cat):
            add("shots", r)
        elif docs and cat == docs:
            add("docs", r)
        elif r["sharpness"] < c.TH["blur"] or r["brightness"] < c.TH["dark"]:
            add("blurry", r, sel=True)
        else:
            add("t_" + cat, r)

    # ---- videos
    in_vgroup = set()
    for gi, (members, best) in enumerate(c.video_groups(videos)):
        for k in sorted(members, key=lambda k: k != best):
            in_vgroup.add(k)
            add("vdups", videos[k], kind="video", sel=k != best, grp=1000 + gi, best=k == best)
    for i, v in enumerate(videos):
        if i not in in_vgroup and v["duration"] < c.TH["short_video_seconds"]:
            add("vshort", v, kind="video")

    for k, v in sections.items():
        if k.startswith("t_"):
            v.sort(key=lambda s: items[s[0]]["rec"].get("date") or "", reverse=True)

    # ---- faces -> people (only photos that are on the page)
    face_refs, embs = [], []
    for i, it in items.items():
        for fi, f in enumerate(it["rec"].get("faces") or []):
            face_refs.append((i, fi))
            embs.append(c.decode_vec(f["e"]))
    labels = c.cluster_faces(embs) if embs else []
    person_photos = {}
    for (i, fi), lab in zip(face_refs, labels):
        person_photos.setdefault(lab, [])
        if not person_photos[lab] or person_photos[lab][-1][0] != i:
            person_photos[lab].append((i, fi))
    people = sorted([(lab, refs) for lab, refs in person_photos.items() if len(refs) >= MIN_PHOTOS_PER_PERSON],
                    key=lambda x: -len(x[1]))[:MAX_PEOPLE]
    if embs:
        print(t("faces_grouped", len(embs), len(set(labels))))

    # ---- thumbnails (cache key = path + size + mtime, so never mixed up)
    folder = work.parent / "_review"
    thumbs = folder / "thumbs"
    for old in (folder / "t",):
        if old.is_dir():
            shutil.rmtree(old, ignore_errors=True)
    thumbs.mkdir(parents=True, exist_ok=True)
    used = {i for v in sections.values() for (i, *_) in v}
    print(t("thumbs", len(used)))
    ok = set()
    for n, i in enumerate(sorted(used), 1):
        it = items[i]
        dest = thumbs / f"{i}.jpg"
        if not dest.exists():
            try:
                if it["kind"] == "video":
                    src = work / "video_thumbs" / f"{i}.jpg"
                    if not src.exists():
                        continue
                    shutil.copy2(src, dest)
                else:
                    img = c.open_image(it["rec"]["path"])
                    img.thumbnail((640, 640))
                    img.save(dest, "JPEG", quality=80)
            except Exception as e:
                print(t("cannot_open", Path(it["rec"]["path"]).name, e))
                continue
        ok.add(i)
        if n % 250 == 0:
            print(f"  {n}/{len(used)}")

    people_out = []
    for lab, refs in people:
        faces = []
        for (i, fi) in refs[:FACES_PER_PERSON]:
            dest = thumbs / f"face_{tid(items[i]['rec']['key'], str(fi))}.jpg"
            if not dest.exists():
                try:
                    crop_face(items[i]["rec"], items[i]["rec"]["faces"][fi]["b"]).save(dest, "JPEG", quality=85)
                except Exception:
                    continue
            faces.append("thumbs/" + dest.name)
        if faces:
            # stable id: the same person keeps the same id between runs (unless that photo is deleted)
            pid = min(tid(items[i]["rec"]["key"], str(fi)) for (i, fi) in refs)
            people_out.append({"id": pid, "count": len(refs), "faces": faces})
            for (i, fi) in refs:
                items[i].setdefault("pids", set()).add(pid)

    # ---- page data
    def pack(i, sel, grp, best):
        r = items[i]["rec"]
        d = {"id": i, "path": r["path"], "name": Path(r["path"]).name, "size": Path(r["path"]).stat().st_size,
             "date": (r.get("date") or "")[:10], "t": f"thumbs/{i}.jpg", "sel": sel, "grp": grp, "best": best}
        if items[i]["kind"] == "video":
            d["dur"] = r["duration"]
        if items[i].get("pids"):
            d["pp"] = sorted(items[i]["pids"])
        return d

    data = {k: [pack(*s) for s in v if s[0] in ok] for k, v in sections.items()}
    P = i18n.page_strings()
    meta = {}
    for k in ("dups", "blurry", "shots", "docs", "vdups", "vshort"):
        meta[k] = {"name": P[k], "group": "cleanup",
                   "help": P["help_" + k].replace("{s}", f"{c.TH['short_video_seconds']:g}")}
    meta["me"] = {"name": P["me"], "group": "rest", "help": P["help_me"]}
    for k in topics:
        meta["t_" + k] = {"name": c.category_label(k, lang), "group": "rest", "help": P["help_topic"]}
    data["me"] = []  # built in the browser from the people you pick

    embed = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
    html = (PAGE.replace("/*DATA*/", embed(data)).replace("/*META*/", embed(meta))
            .replace("/*PEOPLE*/", embed(people_out)).replace("/*T*/", embed(P))
            .replace("__LANG__", lang).replace("__TITLE__", P["title"]))
    page = folder / "REVIEW.html"
    page.write_text(html, encoding="utf-8")
    print("")
    for k, v in data.items():
        if v:
            print(f"  {meta[k]['name']:<28} {len(v):>6}")
    print("\n" + t("page", page))
    webbrowser.open(page.resolve().as_uri())


PAGE = r"""<!DOCTYPE html>
<html lang="__LANG__"><head><meta charset="utf-8">
<title>__TITLE__</title>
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
.ph .dur{position:absolute;bottom:22px;right:6px;font-size:11px;font-weight:700;padding:2px 6px;border-radius:6px;background:rgba(0,0,0,.7)}
.ph .x{position:absolute;inset:0;display:none;align-items:center;justify-content:center;font-size:44px;color:var(--red);font-weight:800;pointer-events:none}
.ph.sel .x{display:flex}
.ph .info{position:absolute;bottom:0;left:0;right:0;padding:4px 6px;font-size:11px;background:linear-gradient(transparent,rgba(0,0,0,.8));color:#ddd}
.ph .zoom{position:absolute;top:6px;right:6px;background:rgba(0,0,0,.6);border:0;color:#fff;border-radius:6px;padding:2px 7px;cursor:zoom-in;font-size:13px}
.people{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin-bottom:22px}
.person{background:var(--card);border-radius:12px;padding:8px;cursor:pointer;outline:3px solid transparent;outline-offset:-3px}
.person.me{outline-color:var(--blue)}
.person .faces{display:grid;grid-template-columns:1fr 1fr;gap:3px}
.person img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:6px;display:block}
.person div.n{font-size:12px;color:var(--dim);margin-top:6px;display:flex;justify-content:space-between}
.person.me div.n span:last-child{color:var(--blue);font-weight:700}
#lb{position:fixed;inset:0;background:rgba(0,0,0,.92);display:none;align-items:center;justify-content:center;z-index:9;cursor:zoom-out}
#lb img{max-width:92vw;max-height:88vh;border-radius:8px}
#lb div{position:absolute;bottom:20px;color:#ccc}
.empty{color:var(--dim);padding:40px;text-align:center}
</style></head><body>
<header>
  <h1 id="h1"></h1>
  <div class="tabs" id="tabs"></div>
  <div class="right"><span id="sum"></span>
    <button class="btn" id="savebtn" onclick="save()"></button></div>
</header>
<main id="main"></main>
<div id="lb" onclick="this.style.display='none'"><img><div></div></div>
<script>
const DATA = /*DATA*/;
const META = /*META*/;
const PEOPLE = /*PEOPLE*/;
const T = /*T*/;
document.getElementById("h1").textContent = T.title;
document.getElementById("savebtn").textContent = T.save;
const load = k => { try { return new Set(JSON.parse(localStorage.getItem(k) || "[]")); } catch(e) { return new Set(); } };
let selected = load("pc_selected"), seen = load("pc_seen"), me = load("pc_me");
for (const k in DATA) for (const f of DATA[k]) if (!seen.has(f.path)) { if (f.sel) selected.add(f.path); seen.add(f.path); }
const store = () => { try {
  localStorage.setItem("pc_selected", JSON.stringify([...selected]));
  localStorage.setItem("pc_seen", JSON.stringify([...seen]));
  localStorage.setItem("pc_me", JSON.stringify([...me])); } catch(e) {} };
store();
const all = {}; for (const k in DATA) for (const f of DATA[k]) all[f.path] = f;
function buildMe(){
  const seenP = new Set(); DATA.me = [];
  for (const k in DATA) if (k !== "me") for (const f of DATA[k])
    if (f.pp && f.pp.some(p => me.has(p)) && !seenP.has(f.path)) { seenP.add(f.path); DATA.me.push(f); }
  DATA.me.sort((a, b) => (b.date || "").localeCompare(a.date || ""));
}
buildMe();
let active = Object.keys(META).find(k => DATA[k] && DATA[k].length) || "me";
const mb = b => (b/1048576).toFixed(b > 1e9 ? 0 : 1);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const fmtDur = s => { s = Math.round(s); return Math.floor(s/60) + ":" + String(s%60).padStart(2, "0"); };

function tabs(){
  const btn = k => { const s = DATA[k].filter(f => selected.has(f.path)).length;
    return `<button class="tab ${k===active?'on':''}" onclick="active='${k}';draw()">${esc(META[k].name)}<b>${s}/${DATA[k].length}</b></button>`; };
  const show = k => (DATA[k] && DATA[k].length) || (k === "me" && PEOPLE.length);
  const ks = Object.keys(META).filter(show);
  document.getElementById("tabs").innerHTML =
    `<span class="label">${esc(T.cleanup)}</span>` + ks.filter(k => META[k].group==="cleanup").map(btn).join("") +
    `<span class="label">${esc(T.rest)}</span>` + ks.filter(k => META[k].group==="rest").map(btn).join("");
  let n=0, b=0; for (const p of selected) if (all[p]) { n++; b += all[p].size; }
  document.getElementById("sum").innerHTML = T.to_delete.replace("{n}", n).replace("{mb}", mb(b));
}
function card(f){
  const s = selected.has(f.path);
  const badge = f.best ? `<span class="badge">${s ? esc(T.delete) : esc(T.keep)}</span>` : '';
  const dur = f.dur !== undefined ? `<span class="dur">▶ ${fmtDur(f.dur)}</span>` : '';
  return `<div class="ph ${s?'sel':''}" data-p="${encodeURIComponent(f.path)}" onclick="toggle(this)">
    <img loading="lazy" src="${f.t}">${badge}${dur}<span class="x">✕</span>
    <button class="zoom" onclick="event.stopPropagation();zoom(this.parentNode)">⤢</button>
    <div class="info">${esc(f.date)} · ${mb(f.size)} MB</div></div>`;
}
function peoplePicker(){
  if (!PEOPLE.length) return `<div class="empty">${esc(T.me_none)}</div>`;
  return `<div class="people">` + PEOPLE.map(p => `<div class="person ${me.has(p.id)?'me':''}" onclick="pick('${p.id}')">
    <div class="faces">${p.faces.map(s => `<img loading="lazy" src="${s}">`).join("")}</div>
    <div class="n"><span>${p.count} ${esc(T.photos)}</span><span>${me.has(p.id) ? esc(T.is_me) + " ✓" : ""}</span></div></div>`).join("") + `</div>`;
}
function draw(){
  tabs();
  const L = DATA[active], m = META[active];
  let h = `<p class="help">${esc(m.help)}</p>`;
  if (active === "me") { h += peoplePicker(); if (!me.size) { document.getElementById("main").innerHTML = h + `<div class="empty">${esc(T.me_pick_first)}</div>`; return; } }
  h += `<div class="tools"><button class="btn alt" onclick="bulk(true)">${esc(T.select_all)}</button>
    <button class="btn alt" onclick="bulk(false)">${esc(T.select_none)}</button></div>`;
  if (!L.length) h += `<div class="empty">${esc(T.empty)}</div>`;
  else if (active === "dups" || active === "vdups") {
    const g = {}; for (const f of L) (g[f.grp] = g[f.grp] || []).push(f);
    h += Object.values(g).map(u => `<div class="grp"><div class="grid">${u.map(card).join("")}</div></div>`).join("");
  } else h += `<div class="grid">${L.map(card).join("")}</div>`;
  document.getElementById("main").innerHTML = h;
}
function pick(id){ me.has(id) ? me.delete(id) : me.add(id); store(); buildMe(); draw(); }
function toggle(el){
  const p = decodeURIComponent(el.dataset.p);
  selected.has(p) ? selected.delete(p) : selected.add(p);
  store(); el.outerHTML = card(all[p]); tabs();
}
function bulk(on){
  for (const f of DATA[active]) {
    if (on && f.best) continue;   // never bulk-select the best copy of a duplicate group
    on ? selected.add(f.path) : selected.delete(f.path);
  }
  store(); draw();
}
function zoom(el){ const f = all[decodeURIComponent(el.dataset.p)]; const lb = document.getElementById("lb");
  lb.querySelector("img").src = f.t; lb.querySelector("div").textContent = f.name + " · " + f.date; lb.style.display = "flex"; }
function save(){
  const list = [...selected].filter(p => all[p]);
  if (!list.length) { alert(T.nothing); return; }
  const blob = new Blob([list.join("\r\n")], {type:"text/plain;charset=utf-8"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "delete_list.txt"; a.click();
  document.getElementById("sum").innerHTML += ` · <span style='color:#30d158'>${esc(T.saved)}</span>`;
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
        print("\n" + t("crash"))
