#!/usr/bin/env python3
"""Reprocess hike data: create interleaved content_blocks from original HTML."""
import json, re, sys
from html import unescape
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"

def clean(t):
    t = unescape(t).replace("\xa0"," ").strip()
    return re.sub(r'\s+',' ',t)

def parse_blocks(html, images):
    """Parse HTML into ordered content blocks preserving text/image interleaving."""
    # Build URL->local_file lookup
    img_lookup = {}
    for img in images:
        url = img["original_url"]
        # Match on filename part
        fname = url.split("/")[-1]
        img_lookup[fname] = img["local_file"]
        # Also try the full URL and partial matches
        img_lookup[url] = img["local_file"]

    def find_local(src):
        fname = src.split("/")[-1]
        if fname in img_lookup: return img_lookup[fname]
        for k,v in img_lookup.items():
            if fname in k or k in fname: return v
        return None

    blocks = []
    # Split HTML on image anchors (div.separator with imageanchor)
    # Pattern: everything between images
    parts = re.split(r'(<div[^>]*class="separator"[^>]*>.*?</div>\s*(?:</div>)?|<a[^>]*imageanchor[^>]*>.*?</a>)', html, flags=re.DOTALL)

    skip_fields = {"topphøyde","høydemeter","lengde tur/retur","tidsbruk tur/retur",
                   "sti og merking","sko","vanskelighetsgrad","parkering"}
    in_metadata = False
    skip_until_heading = False

    for part in parts:
        # Is this an image block?
        img_match = re.search(r'src="([^"]+)"', part)
        if ('imageanchor' in part or 'separator' in part) and img_match:
            src = img_match.group(1)
            local = find_local(src)
            if local:
                # Check if previous block is a short text (caption)
                caption = None
                if blocks and blocks[-1]["type"] == "text" and len(blocks[-1]["text"]) < 80:
                    caption = blocks.pop()["text"]
                blocks.append({"type":"image","file":local,"caption":caption})
            continue

        # Text block - process
        text = re.sub(r'<br\s*/?>', '\n', part)
        text = re.sub(r'<[^>]+>', ' ', text)
        text = unescape(text).replace("\xa0"," ")
        
        for line in text.split('\n'):
            line = line.strip()
            if not line: continue
            low = line.lower()
            
            # Skip metadata fields
            if any(low.startswith(f) for f in skip_fields): 
                in_metadata = True
                continue
            if in_metadata:
                in_metadata = False
                continue
            
            # Skip "Se også" section
            if low.startswith("se også"): skip_until_heading = True; continue
            if low.startswith("turbildene er tatt"): continue
            if low.startswith("alle turer"): continue
            if low.startswith("turbeskrivelse for") and "outtt" in low: continue
            
            # Headings
            if low in ("turen","komme deg dit","vanskelighetsgrad"):
                skip_until_heading = False
                blocks.append({"type":"heading","text":line})
                continue
            
            if skip_until_heading: continue
            if len(line) > 5:
                blocks.append({"type":"text","text":clean(line)})

    return blocks

# Load
print("Loading data...")
with open(DATA/"fjellglede.json") as f:
    data = json.load(f)

print(f"Processing {len(data['hikes'])} hikes...")
for h in data["hikes"]:
    h["content_blocks"] = parse_blocks(h["content_html"], h["images"])
    
    # Find map image
    h["map_image"] = None
    for img in h["images"]:
        if "kart" in img["local_file"].lower():
            h["map_image"] = img["local_file"]
            break

    # Save individual hike (without content_html)
    out = {k:v for k,v in h.items() if k != "content_html"}
    with open(DATA/f"hikes/{h['slug']}.json","w",encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    
    nb = len(h["content_blocks"])
    ni = sum(1 for b in h["content_blocks"] if b["type"]=="image")
    nt = sum(1 for b in h["content_blocks"] if b["type"]=="text")
    print(f"  {h['title']}: {nb} blocks ({nt} text, {ni} images, map={'yes' if h['map_image'] else 'no'})")

# Update listing with map_image
listing = []
for h in data["hikes"]:
    listing.append({
        "title":h["title"],"slug":h["slug"],"published":h["published"],
        "categories":h["categories"],"thumbnail":h["thumbnail"],
        "description":h["description"][:200],
        "summit_height":h["summit_height"],"elevation_gain":h["elevation_gain"],
        "distance":h["distance"],"time":h["time"],
        "difficulty_text":h["difficulty_text"],"difficulty_color":h["difficulty_color"],
        "image_count":len(h["images"]),
        "cover_image":h["images"][0]["local_file"] if h["images"] else None,
        "map_image":h.get("map_image"),
    })
with open(DATA/"listing.json","w",encoding="utf-8") as f:
    json.dump(listing, f, ensure_ascii=False, indent=2)

print("Done!")
