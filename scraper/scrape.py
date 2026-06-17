#!/usr/bin/env python3
"""
Scrape all posts from fjellglede.blogspot.com via the Blogger JSON API.
Downloads images and extracts structured hike metadata.
"""

import json
import os
import re
import sys
import time
import hashlib
import urllib.request
import urllib.error
from html import unescape
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_URL = "https://fjellglede.blogspot.com"
FEED_URL = f"{BASE_URL}/feeds/posts/default?alt=json&max-results=25"
PAGES_FEED_URL = f"{BASE_URL}/feeds/pages/default?alt=json"
DATA_DIR = Path(__file__).parent.parent / "data"
IMAGES_DIR = Path(__file__).parent.parent / "images"

IMAGES_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)


def fetch_json(url, retries=3):
    """Fetch JSON from URL with retries."""
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
            else:
                print(f"  ERROR fetching {url}: {e}", file=sys.stderr)
                raise


def fetch_all_posts():
    """Fetch all posts via paginated Blogger API."""
    all_entries = []
    url = FEED_URL

    while url:
        print(f"  Fetching batch (have {len(all_entries)} posts so far)...")
        data = fetch_json(url)
        entries = data["feed"].get("entry", [])
        all_entries.extend(entries)

        # Find next page link
        url = None
        for link in data["feed"].get("link", []):
            if link.get("rel") == "next":
                url = link["href"]
                break

    print(f"  Total posts fetched: {len(all_entries)}")
    return all_entries


def strip_html(html_str):
    """Remove HTML tags and decode entities."""
    text = re.sub(r"<br\s*/?>", "\n", html_str)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    text = text.replace("\xa0", " ")
    return text.strip()


def extract_field(text_lines, field_name):
    """Extract the value after a field label in the text lines."""
    for i, line in enumerate(text_lines):
        if field_name.lower() in line.lower().strip():
            # Value is typically on the next non-empty line
            for j in range(i + 1, min(i + 4, len(text_lines))):
                val = text_lines[j].strip()
                if val and field_name.lower() not in val.lower():
                    return val
    return None


def extract_difficulty_color(content_html):
    """Extract difficulty color from HTML content."""
    # Look for color indicators near 'vanskelighetsgrad' or standalone
    color_map = {
        "grønn": "green",
        "gul": "yellow",
        "oransje": "orange",
        "rød": "red",
        "svart": "black",
    }

    # First try to find it in text near vanskelighetsgrad
    text = strip_html(content_html)
    lines = [l.strip() for l in text.split("\n") if l.strip()]

    for i, line in enumerate(lines):
        if "vanskelighetsgrad" in line.lower():
            # Check this line and the next few for color
            for j in range(i, min(i + 3, len(lines))):
                for nor, eng in color_map.items():
                    if nor.upper() in lines[j].upper():
                        return eng

    # Also check CSS color hints in HTML
    css_color_map = {
        "lime": "green",
        "green": "green",
        "yellow": "yellow",
        "#ff9900": "orange",
        "orange": "orange",
        "#ff0000": "red",
        "red": "red",
        "black": "black",
    }

    # Find color near vanskelighetsgrad in HTML
    vg_match = re.search(
        r"[Vv]anskelighetsgrad.*?(?:color:\s*([a-z#0-9]+))",
        content_html[:5000],
        re.DOTALL,
    )
    if vg_match:
        color_val = vg_match.group(1).lower()
        if color_val in css_color_map:
            return css_color_map[color_val]

    return None


def extract_images(content_html):
    """Extract all image URLs from post content."""
    # Get all blogger image URLs
    imgs = re.findall(
        r"(https://blogger\.googleusercontent\.com/img/[^\s\"'<>]+)", content_html
    )

    # Deduplicate while preserving order, prefer larger versions
    seen_bases = {}
    for url in imgs:
        # Normalize: extract base path (before size suffix like /s640/ or /w640-h480/)
        base = re.sub(r"/[sw]\d+(-h\d+)?(-[a-z]-[a-z]-no(-nu)?)?/", "/BASE/", url)
        if base not in seen_bases:
            seen_bases[base] = url
        else:
            # Prefer the larger version (s1600 > s640)
            existing = seen_bases[base]
            if "/s1600/" in url or "/s0/" in url:
                seen_bases[base] = url

    return list(seen_bases.values())


def image_filename(url, post_slug, idx):
    """Generate a local filename for an image."""
    # Try to extract original filename
    fname_match = re.search(r"/([^/]+\.\w{3,4})$", url)
    if fname_match:
        orig_name = fname_match.group(1)
    else:
        ext = "jpg"
        orig_name = f"img_{idx:02d}.{ext}"

    return f"{post_slug}_{idx:02d}_{orig_name}"


def download_image(url, filepath):
    """Download a single image."""
    if filepath.exists() and filepath.stat().st_size > 0:
        return True  # Already downloaded

    # Request large version
    large_url = re.sub(r"/s\d+/", "/s1600/", url)
    large_url = re.sub(r"/w\d+-h\d+[^/]*/", "/s1600/", large_url)

    for attempt in range(3):
        try:
            req = urllib.request.Request(large_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
                filepath.write_bytes(data)
                return True
        except Exception as e:
            if attempt < 2:
                time.sleep(1)
            else:
                print(f"    FAILED to download {url}: {e}", file=sys.stderr)
                return False


def get_post_slug(url):
    """Extract slug from post URL."""
    match = re.search(r"/(\d{4})/(\d{2})/(.+)\.html", url)
    if match:
        return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"
    return hashlib.md5(url.encode()).hexdigest()[:12]


def extract_description(text_lines):
    """Extract the main description (text before the structured fields)."""
    desc_lines = []
    for line in text_lines:
        stripped = line.strip()
        if not stripped:
            continue
        # Stop at first structured field
        if any(
            stripped.lower().startswith(f)
            for f in [
                "topphøyde",
                "høydemeter",
                "lengde",
                "tidsbruk",
                "sti og merking",
                "sko",
                "vanskelighetsgrad",
                "parkering",
                "komme deg dit",
            ]
        ):
            break
        desc_lines.append(stripped)
    return " ".join(desc_lines)


def extract_hike_report(text_lines):
    """Extract the hike report/narrative section (text after 'Turen' heading)."""
    in_report = False
    report_lines = []
    for line in text_lines:
        stripped = line.strip()
        if stripped.lower() == "turen":
            in_report = True
            continue
        if in_report:
            if not stripped:
                continue
            # Stop at image captions or end markers
            if re.match(r"^Turbildene er tatt", stripped):
                break
            report_lines.append(stripped)
    return "\n".join(report_lines) if report_lines else None


def parse_post(entry):
    """Parse a Blogger API entry into structured hike data."""
    content_html = entry["content"]["$t"]
    title = entry["title"]["$t"]
    published = entry["published"]["$t"]

    # Get URL
    url = ""
    for link in entry.get("link", []):
        if link.get("rel") == "alternate" and link.get("type") == "text/html":
            url = link["href"]
            break

    slug = get_post_slug(url)

    # Get text lines for field extraction
    text = strip_html(content_html)
    lines = [l for l in text.split("\n")]

    # Categories/labels
    categories = [c["term"] for c in entry.get("category", [])]

    # Thumbnail
    thumbnail = entry.get("media$thumbnail", {}).get("url", "")

    # Extract structured fields
    hike = {
        "title": title,
        "slug": slug,
        "url": url,
        "published": published,
        "categories": categories,
        "thumbnail": thumbnail,
        "description": extract_description(lines),
        "summit_height": extract_field(lines, "Topphøyde"),
        "elevation_gain": extract_field(lines, "Høydemeter tur"),
        "distance": extract_field(lines, "Lengde tur/retur"),
        "time": extract_field(lines, "Tidsbruk tur/retur"),
        "trail_info": extract_field(lines, "Sti og merking"),
        "footwear": extract_field(lines, "Sko"),
        "difficulty_text": extract_field(lines, "Vanskelighetsgrad"),
        "difficulty_color": extract_difficulty_color(content_html),
        "parking": extract_field(lines, "Parkering"),
        "getting_there": extract_field(lines, "Komme deg dit"),
        "report": extract_hike_report(lines),
        "content_html": content_html,
        "images": [],
    }

    # Extract and download images
    image_urls = extract_images(content_html)
    print(f"  {title}: {len(image_urls)} images")

    return hike, image_urls


def fetch_pages():
    """Fetch static pages (About, Difficulty, etc.)."""
    print("Fetching static pages...")
    data = fetch_json(PAGES_FEED_URL)
    pages = []
    for entry in data["feed"].get("entry", []):
        title = entry["title"]["$t"]
        url = ""
        for link in entry.get("link", []):
            if link.get("rel") == "alternate":
                url = link["href"]
                break
        pages.append(
            {
                "title": title,
                "url": url,
                "content_html": entry["content"]["$t"],
                "content_text": strip_html(entry["content"]["$t"]),
            }
        )
        print(f"  Page: {title}")
    return pages


def main():
    print("=" * 60)
    print("Fjellglede.blogspot.com Scraper")
    print("=" * 60)

    # 1. Fetch all posts
    print("\n[1/4] Fetching all posts from Blogger API...")
    entries = fetch_all_posts()

    # 2. Parse posts
    print("\n[2/4] Parsing posts...")
    hikes = []
    all_downloads = []  # (url, filepath, hike_index, img_index)

    for entry in entries:
        hike, image_urls = parse_post(entry)

        for idx, img_url in enumerate(image_urls):
            fname = image_filename(img_url, hike["slug"], idx)
            filepath = IMAGES_DIR / fname
            all_downloads.append((img_url, filepath, len(hikes), idx))
            hike["images"].append(
                {
                    "original_url": img_url,
                    "local_file": fname,
                    "index": idx,
                }
            )

        hikes.append(hike)

    # 3. Download images in parallel
    total_imgs = len(all_downloads)
    print(f"\n[3/4] Downloading {total_imgs} images...")

    downloaded = 0
    failed = 0

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {}
        for url, filepath, hi, ii in all_downloads:
            f = executor.submit(download_image, url, filepath)
            futures[f] = (url, filepath)

        for future in as_completed(futures):
            url, filepath = futures[future]
            try:
                if future.result():
                    downloaded += 1
                else:
                    failed += 1
            except Exception:
                failed += 1

            total_done = downloaded + failed
            if total_done % 50 == 0 or total_done == total_imgs:
                print(f"    Progress: {total_done}/{total_imgs} ({failed} failed)")

    print(f"  Downloaded: {downloaded}, Failed: {failed}")

    # 4. Fetch static pages
    print("\n[4/4] Fetching static pages...")
    pages = fetch_pages()

    # Save everything
    output = {
        "scraped_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "total_hikes": len(hikes),
        "total_images": total_imgs,
        "hikes": hikes,
        "pages": pages,
    }

    output_file = DATA_DIR / "fjellglede.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n{'=' * 60}")
    print(f"Done! {len(hikes)} hikes, {total_imgs} images")
    print(f"Data saved to: {output_file}")
    print(f"Images saved to: {IMAGES_DIR}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
