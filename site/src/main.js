import './style.css';
// ============================================================
//  Fjellglede — Hiking Blog Archive
//  Vanilla JS SPA · Hash routing · No frameworks
// ============================================================

// ── State ────────────────────────────────────────────────────
const dataCache = {};     // url → parsed JSON
let listing = null;       // cached listing array
let activeDiffs = new Set();
let searchQuery = '';
let sortOrder = 'newest';
let lbImages = [];        // current lightbox image URLs
let lbIndex = 0;

// ── DOM refs ─────────────────────────────────────────────────
const app    = document.getElementById('app');
const header = document.getElementById('site-header');
const lb     = document.getElementById('lightbox');
const lbImg  = lb.querySelector('.lb-img');
const lbCtr  = lb.querySelector('.lb-counter');

// ── Scroll: header .scrolled class ───────────────────────────
window.addEventListener('scroll', () => {
  header.classList.toggle('scrolled', window.scrollY > 50);
}, { passive: true });

// ── Data fetching (cached) ────────────────────────────────────
async function fetchJSON(url) {
  if (dataCache[url]) return dataCache[url];
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status} — ${url}`);
  const data = await res.json();
  dataCache[url] = data;
  return data;
}

async function getListing() {
  if (!listing) listing = await fetchJSON('/data/listing.json');
  return listing;
}

// ── Router ───────────────────────────────────────────────────
async function navigate() {
  window.scrollTo({ top: 0, behavior: 'instant' });

  const path = (window.location.hash || '#/').slice(1); // strip leading #

  try {
    if (path === '/' || path === '') {
      await renderHome();
    } else if (path.startsWith('/tur/')) {
      await renderHike(path.slice(5));
    } else if (path === '/om') {
      await renderStatic('/data/om-bloggen_88.json');
    } else if (path === '/vanskelighetsgrad') {
      await renderStatic('/data/vanskelighetsgrad.json');
    } else if (path === '/kart') {
      renderKart();
    } else {
      render404();
    }
  } catch (err) {
    console.error(err);
    app.innerHTML = `<div class="loading">Noe gikk galt. <a href="#/">Tilbake til forsiden</a></div>`;
  }
}

window.addEventListener('hashchange', navigate);
navigate();

// ── Utilities ─────────────────────────────────────────────────
function formatDate(iso) {
  if (!iso) return '';
  return new Date(iso).toLocaleDateString('no-NO', {
    year: 'numeric', month: 'long', day: 'numeric',
  });
}

function diffBadge(text, color) {
  if (!text) return '';
  return `<span class="diff-badge ${color ?? ''}">${text}</span>`;
}

function imgPath(filename) {
  return filename ? `/images/${encodeURIComponent(filename)}` : '';
}

function showLoading() {
  app.innerHTML = '<div class="loading">Laster…</div>';
}

// ── Home: filtering & sorting ─────────────────────────────────
const DIFF_LABELS = {
  green:  'Grønn',
  yellow: 'Gul',
  orange: 'Oransje',
  red:    'Rød',
  black:  'Svart',
};

function applyFilters(hikes) {
  let r = hikes;

  if (searchQuery) {
    const q = searchQuery.toLowerCase();
    r = r.filter(h =>
      h.title?.toLowerCase().includes(q) ||
      h.description?.toLowerCase().includes(q) ||
      h.categories?.some(c => c.toLowerCase().includes(q))
    );
  }

  if (activeDiffs.size > 0) {
    r = r.filter(h => activeDiffs.has(h.difficulty_color));
  }

  const sorted = [...r];
  switch (sortOrder) {
    case 'oldest':
      sorted.sort((a, b) => new Date(a.published) - new Date(b.published));
      break;
    case 'highest':
      sorted.sort((a, b) => (parseInt(b.summit_height) || 0) - (parseInt(a.summit_height) || 0));
      break;
    case 'alpha':
      sorted.sort((a, b) => a.title.localeCompare(b.title, 'no'));
      break;
    default: // newest
      sorted.sort((a, b) => new Date(b.published) - new Date(a.published));
  }

  return sorted;
}

// ── Home: card HTML ───────────────────────────────────────────
function cardHTML(h) {
  const cover = h.cover_image
    ? `<div class="card-img"><img src="${imgPath(h.cover_image)}" alt="${h.title}" loading="lazy"></div>`
    : `<div class="card-img"></div>`;

  return `
    <a class="hike-card" href="#/tur/${h.slug}">
      ${cover}
      <div class="card-body">
        <h3>${h.title}</h3>
        ${diffBadge(h.difficulty_text, h.difficulty_color)}
        <div class="card-meta">
          ${h.summit_height ? `<span>⛰️ ${h.summit_height}</span>` : ''}
          ${h.distance      ? `<span>📏 ${h.distance}</span>`      : ''}
          ${h.time          ? `<span>⏱️ ${h.time}</span>`          : ''}
        </div>
      </div>
    </a>`;
}

// ── Home: grid update (in-place, keeps inputs alive) ──────────
function updateGrid(hikes) {
  const filtered = applyFilters(hikes);

  const wrap = document.getElementById('grid-wrap');
  if (wrap) {
    wrap.innerHTML = filtered.length
      ? `<div class="hike-grid">${filtered.map(cardHTML).join('')}</div>`
      : '<p class="no-results">Ingen turer matcher søket ditt. Prøv et annet søkeord eller fjern filter.</p>';
  }

  const countEl = app.querySelector('.result-count');
  if (countEl) countEl.textContent = `${filtered.length} turer`;

  // Sync diff button active states
  app.querySelectorAll('.diff-btn').forEach(b => {
    b.classList.toggle('active',
      b.dataset.diff === 'all' ? activeDiffs.size === 0 : activeDiffs.has(b.dataset.diff)
    );
  });
}

// ── Home page render ──────────────────────────────────────────
async function renderHome() {
  showLoading();
  const hikes = await getListing();

  const kommuner = new Set(
    hikes.flatMap(h => h.categories?.filter(c => c.includes('kommune')) ?? [])
  );

  const filtered = applyFilters(hikes);

  app.innerHTML = `
    <section class="hero">
      <h1>⛰️ Fjellglede</h1>
      <p>Sunnmøres små og store fjellturer</p>
      <div class="hero-stats">
        <span><strong>${hikes.length}</strong> turer</span>
        <span><strong>${kommuner.size}</strong> kommuner</span>
      </div>
    </section>

    <section class="filters">
      <input
        id="search-input"
        class="search-input"
        type="search"
        placeholder="Søk etter tur, sted eller kategori…"
        value="${searchQuery.replace(/"/g, '&quot;')}"
        autocomplete="off"
      >
      <div class="difficulty-filters">
        <button class="diff-btn ${activeDiffs.size === 0 ? 'active' : ''}" data-diff="all">Alle</button>
        ${Object.entries(DIFF_LABELS).map(([k, v]) =>
          `<button class="diff-btn ${activeDiffs.has(k) ? 'active' : ''}" data-diff="${k}">${v}</button>`
        ).join('')}
      </div>
      <div class="filters-bottom">
        <span class="result-count">${filtered.length} turer</span>
        <select id="sort-select" class="sort-select">
          <option value="newest"  ${sortOrder === 'newest'  ? 'selected' : ''}>Nyeste først</option>
          <option value="oldest"  ${sortOrder === 'oldest'  ? 'selected' : ''}>Eldste først</option>
          <option value="highest" ${sortOrder === 'highest' ? 'selected' : ''}>Høyeste først</option>
          <option value="alpha"   ${sortOrder === 'alpha'   ? 'selected' : ''}>A–Å</option>
        </select>
      </div>
    </section>

    <div id="grid-wrap">
      ${filtered.length
        ? `<div class="hike-grid">${filtered.map(cardHTML).join('')}</div>`
        : '<p class="no-results">Ingen turer matcher søket ditt.</p>'
      }
    </div>
  `;

  // ── Event wiring ──────────────────────────────────────────
  document.getElementById('search-input').addEventListener('input', e => {
    searchQuery = e.target.value;
    updateGrid(hikes);
  });

  document.getElementById('sort-select').addEventListener('change', e => {
    sortOrder = e.target.value;
    updateGrid(hikes);
  });

  app.querySelectorAll('.diff-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const d = btn.dataset.diff;
      if (d === 'all') {
        activeDiffs.clear();
      } else {
        activeDiffs.has(d) ? activeDiffs.delete(d) : activeDiffs.add(d);
      }
      updateGrid(hikes);
    });
  });
}

// ── Hike detail ───────────────────────────────────────────────
function metaItem(label, value) {
  if (!value) return '';
  return `<div class="meta-item"><dt>${label}</dt><dd>${value}</dd></div>`;
}

async function renderHike(slug) {
  showLoading();

  let hike;
  try {
    hike = await fetchJSON(`/data/hikes/${slug}.json`);
  } catch {
    render404();
    return;
  }

  // ── Build lightbox array from content_blocks image entries ──
  const blocks = hike.content_blocks ?? [];
  lbImages = [];
  const imageIndexMap = {}; // filename → lbImages index

  blocks.forEach(b => {
    if (b.type === 'image') {
      imageIndexMap[b.file] = lbImages.length;
      lbImages.push(imgPath(b.file));
    }
  });

  // map_image: if not already in content_blocks, append to lightbox
  let mapLbIndex = -1;
  if (hike.map_image) {
    if (hike.map_image in imageIndexMap) {
      mapLbIndex = imageIndexMap[hike.map_image];
    } else {
      mapLbIndex = lbImages.length;
      lbImages.push(imgPath(hike.map_image));
    }
  }

  // ── Render a single content block ──────────────────────────
  function renderBlock(b) {
    if (b.type === 'text') {
      return `<p>${b.text}</p>`;
    }
    if (b.type === 'heading') {
      return `<h2>${b.text}</h2>`;
    }
    if (b.type === 'image') {
      const idx = imageIndexMap[b.file];
      const alt = b.caption ? b.caption.replace(/"/g, '&quot;') : '';
      return `
        <figure>
          <button class="photo-thumb" data-index="${idx}"
                  aria-label="Åpne bilde ${idx + 1} av ${lbImages.length}">
            <img src="${imgPath(b.file)}" alt="${alt}" loading="lazy">
          </button>
          ${b.caption ? `<figcaption>${b.caption}</figcaption>` : ''}
        </figure>`;
    }
    return '';
  }

  app.innerHTML = `
    <div class="hike-detail">

      <a href="#/" class="back-link">Tilbake</a>

      <header class="hike-header">
        <h1>${hike.title}</h1>
        <div class="header-meta">
          <time datetime="${hike.published}">${formatDate(hike.published)}</time>
          ${diffBadge(hike.difficulty_text, hike.difficulty_color)}
        </div>
      </header>

      <dl class="hike-meta-grid">
        ${metaItem('Topphøyde',      hike.summit_height)}
        ${metaItem('Høydemeter',     hike.elevation_gain)}
        ${metaItem('Lengde',         hike.distance)}
        ${metaItem('Tidsbruk',       hike.time)}
        ${metaItem('Sti og merking', hike.trail_info)}
        ${metaItem('Sko',            hike.footwear)}
        ${metaItem('Parkering',      hike.parking)}
      </dl>

      <div class="content-flow">

        ${hike.map_image ? `
          <h2 class="map-heading">Kart</h2>
          <div class="map-section">
            <button class="photo-thumb" data-index="${mapLbIndex}"
                    aria-label="Åpne kart">
              <img src="${imgPath(hike.map_image)}" alt="Kart" loading="lazy">
            </button>
          </div>
        ` : ''}

        ${blocks.map(renderBlock).join('')}

      </div>

      ${hike.categories?.length ? `
        <div class="hike-categories">
          ${hike.categories.map(c => `<span class="category-tag">${c}</span>`).join('')}
        </div>
      ` : ''}

    </div>
  `;

  // Wire up lightbox
  app.querySelectorAll('.photo-thumb').forEach(btn => {
    btn.addEventListener('click', () => openLightbox(+btn.dataset.index));
  });
}

// ── Map overview page ────────────────────────────────────────
function renderKart() {
  app.innerHTML = `
    <div class="page-content">
      <h1>Kart</h1>
      <p style="margin-bottom:1.5rem;color:var(--text-secondary)">Oversikt over alle turer på kart.</p>
      <div class="map-embed">
        <iframe
          src="https://mapsengine.google.com/map/embed?mid=z-F-uHRXJ_jQ.kPbrbEe7UavY"
          title="Fjellglede – turoversikt"
          referrerpolicy="no-referrer"
          allowfullscreen
          loading="lazy"
        ></iframe>
      </div>
      <p style="margin-top:1rem;font-size:0.85rem;color:var(--text-muted)">Kartet viser ikke? <a href="https://mapsengine.google.com/map/embed?mid=z-F-uHRXJ_jQ.kPbrbEe7UavY" target="_blank">Åpne kartet direkte</a></p>
    </div>
  `;
}

// ── Static pages ──────────────────────────────────────────────
async function renderStatic(url) {
  showLoading();
  const data = await fetchJSON(url);
  app.innerHTML = `
    <div class="page-content">
      <h1>${data.title}</h1>
      <div class="page-body">${data.content_html}</div>
    </div>
  `;
}

// ── 404 ───────────────────────────────────────────────────────
function render404() {
  app.innerHTML = `
    <div class="page-content" style="text-align:center;padding:5rem 1rem">
      <h1 style="font-size:5rem;opacity:.3">404</h1>
      <p style="margin:.75rem 0 1.5rem">Siden finnes ikke.</p>
      <a href="#/">← Tilbake til forsiden</a>
    </div>
  `;
}

// ── Lightbox ──────────────────────────────────────────────────
function openLightbox(index) {
  lbIndex = index;
  lb.classList.remove('hidden');
  document.body.style.overflow = 'hidden';
  showLbImage(index);
}

function closeLightbox() {
  lb.classList.add('hidden');
  document.body.style.overflow = '';
  lbImg.src = '';
}

function showLbImage(index) {
  lbIndex = Math.max(0, Math.min(index, lbImages.length - 1));
  lbImg.src = lbImages[lbIndex];
  lbImg.alt = `Bilde ${lbIndex + 1} av ${lbImages.length}`;
  lbCtr.textContent = `${lbIndex + 1} / ${lbImages.length}`;

  // Hide prev/next at boundaries
  lb.querySelector('.lb-prev').style.visibility = lbIndex === 0 ? 'hidden' : '';
  lb.querySelector('.lb-next').style.visibility = lbIndex === lbImages.length - 1 ? 'hidden' : '';

  // Preload neighbours
  if (lbImages[lbIndex + 1]) { const p = new Image(); p.src = lbImages[lbIndex + 1]; }
  if (lbImages[lbIndex - 1]) { const p = new Image(); p.src = lbImages[lbIndex - 1]; }
}

lb.querySelector('.lb-close').addEventListener('click', closeLightbox);
lb.querySelector('.lb-prev').addEventListener('click', () => showLbImage(lbIndex - 1));
lb.querySelector('.lb-next').addEventListener('click', () => showLbImage(lbIndex + 1));

// Close on backdrop click (not on image/buttons)
lb.addEventListener('click', e => { if (e.target === lb) closeLightbox(); });

// Keyboard navigation
document.addEventListener('keydown', e => {
  if (lb.classList.contains('hidden')) return;
  if (e.key === 'Escape')     { closeLightbox(); }
  if (e.key === 'ArrowLeft')  { showLbImage(lbIndex - 1); }
  if (e.key === 'ArrowRight') { showLbImage(lbIndex + 1); }
});

// Touch swipe support for lightbox
let touchStartX = 0;
lb.addEventListener('touchstart', e => { touchStartX = e.touches[0].clientX; }, { passive: true });
lb.addEventListener('touchend', e => {
  const dx = e.changedTouches[0].clientX - touchStartX;
  if (Math.abs(dx) > 50) dx < 0 ? showLbImage(lbIndex + 1) : showLbImage(lbIndex - 1);
}, { passive: true });
