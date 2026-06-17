#!/usr/bin/env python3
"""Simple sequential scraper. Saves JSON first, then downloads missing images."""

import json, os, re, sys, time, hashlib, urllib.request
from html import unescape
from pathlib import Path

BASE = "https://fjellglede.blogspot.com"
DATA = Path(__file__).parent.parent / "data"
IMGS = Path(__file__).parent.parent / "images"
DATA.mkdir(parents=True, exist_ok=True)
IMGS.mkdir(parents=True, exist_ok=True)

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for i in range(3):
        try:
            return urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
        except:
            if i == 2: raise
            time.sleep(1)

def fetch_json(url):
    return json.loads(fetch(url))

def strip_html(h):
    t = re.sub(r"<br\s*/?>", "\n", h)
    t = re.sub(r"<[^>]+>", "", t)
    t = unescape(t).replace("\xa0", " ")
    return t.strip()

def field(lines, name):
    for i, l in enumerate(lines):
        if name.lower() in l.lower().strip():
            for j in range(i+1, min(i+4, len(lines))):
                v = lines[j].strip()
                if v and name.lower() not in v.lower(): return v
    return None

def difficulty_color(html):
    cmap = {"grønn":"green","gul":"yellow","oransje":"orange","rød":"red","svart":"black"}
    text = strip_html(html)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for i, l in enumerate(lines):
        if "vanskelighetsgrad" in l.lower():
            for j in range(i, min(i+3, len(lines))):
                for no, en in cmap.items():
                    if no.upper() in lines[j].upper(): return en
    return None

def get_images(html):
    imgs = re.findall(r"(https://blogger\.googleusercontent\.com/img/[^\s\"'<>]+)", html)
    seen = {}
    for u in imgs:
        base = re.sub(r"/[sw]\d+(-h\d+)?(-[a-z]-[a-z]-no(-nu)?)?/", "/X/", u)
        if base not in seen or "/s1600/" in u: seen[base] = u
    return list(seen.values())

def slug(url):
    m = re.search(r"/(\d{4})/(\d{2})/(.+)\.html", url)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else hashlib.md5(url.encode()).hexdigest()[:12]

def img_fname(url, post_slug, idx):
    m = re.search(r"/([^/]+\.\w{3,4})$", url)
    orig = m.group(1) if m else f"img_{idx:02d}.jpg"
    return f"{post_slug}_{idx:02d}_{orig}"

# ---- MAIN ----
print("Fetching posts...")
entries = []
url = f"{BASE}/feeds/posts/default?alt=json&max-results=25"
while url:
    d = fetch_json(url)
    entries.extend(d["feed"].get("entry", []))
    url = None
    for lnk in d["feed"].get("link", []):
        if lnk.get("rel") == "next": url = lnk["href"]; break
    print(f"  {len(entries)} posts...")

print(f"\nParsing {len(entries)} posts...")
hikes = []
downloads = []  # (url, filepath)
for e in entries:
    html = e["content"]["$t"]
    title = e["title"]["$t"]
    pub = e["published"]["$t"]
    purl = ""
    for lnk in e.get("link", []):
        if lnk.get("rel") == "alternate" and lnk.get("type") == "text/html":
            purl = lnk["href"]; break
    s = slug(purl)
    lines = strip_html(html).split("\n")
    cats = [c["term"] for c in e.get("category", [])]
    thumb = e.get("media$thumbnail", {}).get("url", "")

    # Description = text before first structured field
    desc_lines = []
    for l in lines:
        ls = l.strip()
        if not ls: continue
        if any(ls.lower().startswith(f) for f in ["topphøyde","høydemeter","lengde tur","tidsbruk","sti og merking","sko","vanskelighetsgrad","parkering","komme deg dit"]): break
        desc_lines.append(ls)
    desc = " ".join(desc_lines)

    # Report = text after "Turen" heading
    report_lines = []
    in_report = False
    for l in lines:
        ls = l.strip()
        if ls.lower() == "turen": in_report = True; continue
        if in_report and ls:
            if ls.startswith("Turbildene er tatt"): break
            report_lines.append(ls)

    imgs = get_images(html)
    img_list = []
    for idx, iu in enumerate(imgs):
        fn = img_fname(iu, s, idx)
        fp = IMGS / fn
        img_list.append({"original_url": iu, "local_file": fn, "index": idx})
        if not fp.exists() or fp.stat().st_size == 0:
            downloads.append((iu, fp))

    hikes.append({
        "title": title, "slug": s, "url": purl, "published": pub,
        "categories": cats, "thumbnail": thumb,
        "description": desc,
        "summit_height": field(lines, "Topphøyde"),
        "elevation_gain": field(lines, "Høydemeter tur"),
        "distance": field(lines, "Lengde tur/retur"),
        "time": field(lines, "Tidsbruk tur/retur"),
        "trail_info": field(lines, "Sti og merking"),
        "footwear": field(lines, "Sko"),
        "difficulty_text": field(lines, "Vanskelighetsgrad"),
        "difficulty_color": difficulty_color(html),
        "parking": field(lines, "Parkering"),
        "getting_there": field(lines, "Komme deg dit"),
        "report": "\n".join(report_lines) if report_lines else None,
        "content_html": html,
        "images": img_list,
    })
    print(f"  {title} ({len(imgs)} imgs)")

# Fetch static pages
print("\nFetching static pages...")
pd = fetch_json(f"{BASE}/feeds/pages/default?alt=json")
pages = []
for e in pd["feed"].get("entry", []):
    purl = ""
    for lnk in e.get("link", []):
        if lnk.get("rel") == "alternate": purl = lnk["href"]; break
    pages.append({"title": e["title"]["$t"], "url": purl,
                  "content_html": e["content"]["$t"],
                  "content_text": strip_html(e["content"]["$t"])})
    print(f"  {e['title']['$t']}")

# SAVE JSON IMMEDIATELY
out = {"scraped_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
       "total_hikes": len(hikes), "hikes": hikes, "pages": pages}
jf = DATA / "fjellglede.json"
with open(jf, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(f"\nJSON saved: {jf} ({jf.stat().st_size // 1024} KB)")

# Download missing images sequentially
if downloads:
    print(f"\nDownloading {len(downloads)} missing images...")
    ok = fail = 0
    for i, (url, fp) in enumerate(downloads):
        large = re.sub(r"/s\d+/", "/s1600/", url)
        large = re.sub(r"/w\d+-h\d+[^/]*/", "/s1600/", large)
        try:
            req = urllib.request.Request(large, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=30).read()
            fp.write_bytes(data)
            ok += 1
        except Exception as ex:
            print(f"  FAIL: {fp.name}: {ex}", file=sys.stderr)
            fail += 1
        if (i+1) % 25 == 0: print(f"  {i+1}/{len(downloads)}...")
    print(f"  Done: {ok} ok, {fail} failed")
else:
    print("\nAll images already downloaded!")

print(f"\nComplete: {len(hikes)} hikes, {sum(len(h['images']) for h in hikes)} images")
