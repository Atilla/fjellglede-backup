# Fjellglede — Sunnmøres små og store fjellturer

Archive of [fjellglede.blogspot.com](https://fjellglede.blogspot.com), a Norwegian hiking blog covering 94 hikes in the Sunnmøre region.

## What's here

- **`data/`** — Scraped hike data as JSON (listing + individual hike files with interleaved content blocks)
- **`images/`** — 2765 photos (stored via Git LFS)
- **`scraper/`** — Python scripts used to scrape the blog
- **`site/`** — Modern web app (Vite + vanilla JS)

## Running the site

```bash
cd site
npm install

# Symlink data and images into public/
ln -sf ../../data public/data
ln -sf ../../images public/images

npm run dev
```

Open http://localhost:3000

## Features

- Searchable/filterable hike grid with difficulty ratings
- Interleaved text + photo trail guides (preserving original blog layout)
- Photo lightbox with keyboard navigation
- Google Maps overview of all hike locations
- Dark mountain theme, fully responsive

## Scraped: June 2026
