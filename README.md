# OAO site (Wagtail CMS)

The IAU Office for Astronomy Outreach website, rebuilt on Django and Wagtail.
It replaces the Next.js app in `../web-site-oao`, which is left unchanged.

- **Editors** manage page copy, images, shared snippets, the menu and the
  footer in the Wagtail admin.
- **API content** (events, news items, banners, carousels, team, projects,
  regions and countries) is still fetched from `api.iauoutreach.org`, and is
  still edited in the existing `/admin-oao` tools.
- **Plan and decisions:** [docs/MIGRATION_PLAN.md](docs/MIGRATION_PLAN.md).

## Requirements

- Python 3.12 or 3.13 (Django 5.2 LTS). Also run on Python 3.14 during development.
- The legacy repo checked out next to this one, at `../web-site-oao`. The
  image steps copy files from it.

## Setup

Run these steps in order. Each one is needed; skipping one leaves the site
empty or without images.

```bash
# 1. Python environment
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Settings (environment variables; see .env.example)
export DJANGO_SECRET_KEY=change-me
export DJANGO_DEBUG=1
export YOUTUBE_API_KEY=...        # optional: YouTube playlists
export GOOGLE_MAPS_API_KEY=...    # optional: maps (phase 2)

# 3. Database schema
python manage.py migrate

# 4. Content: pages, snippets, settings and menu
python manage.py loaddata content/fixtures/oao_content.json

# 5. Images
python manage.py build_oao_fixtures --legacy ../web-site-oao/public
python tools/fetch_live_assets.py --legacy ../web-site-oao/public

# 6. Admin user and server
python manage.py createsuperuser
python manage.py runserver
```

- Site: http://localhost:8000/
- Wagtail admin: http://localhost:8000/admin/

The settings module does not read `.env` by itself. If you keep settings in a
`.env` file, load it with `set -a; source .env; set +a` first.

Without network access to the API, the pages still render. API-driven sections
(items, banners, events, team) are simply empty.

### What each step does

- **`migrate`** creates the database tables.
- **`loaddata`** loads `content/fixtures/oao_content.json`: 28 pages, 34
  snippets, the site settings and the main menu, and 70 image records. This is
  the only step that puts content into the database. Load it into a fresh
  database. Re-loading over an edited site overwrites the pages that share the
  same IDs.
- **`build_oao_fixtures`** copies the images that the fixture refers to from the
  legacy `public/images` into `media/original_images/`. It also rewrites the
  fixture from the legacy source. The committed fixture is current, so only
  re-run it after changing the legacy content. It does not load anything into
  the database.
- **`fetch_live_assets.py`** copies the legacy images that API content links to
  (for example `/images/home/parallax-bg.jpg`) into `media/legacy/`. If a file
  is not in the legacy repo, it downloads it from the live site.

### Static files

The stylesheet is `content/static/content/css/site.css`. With `DEBUG=1`, Django
serves it automatically. With `DEBUG=0`, run `python manage.py collectstatic`
first.

## Tests

```bash
python manage.py test content
```

The tests load the fixture and render every page. They also check the API
blocks against mocked responses, the NOCs region and country routes, the events
filters, the registration form (including the POST to the API), the 404 page,
the navigation, the legacy-image rewriting and the stylesheet. They never call
the real API.

## Project layout

```
oao/                              Django project: settings, URLs
content/
  blocks.py                       StreamField blocks (one per legacy component)
  api.py                          read-only client for api.iauoutreach.org (cached)
  forms.py                        event registration form
  context_processors.py           menu and site settings for every template
  models/
    pages.py                      page models (one per page family)
    snippets.py                   shared content: contacts, FAQs, resources, ...
    settings.py                   site settings (footer, 404 copy) and main menu
  management/commands/
    build_oao_fixtures.py         builds the fixture and copies images
  templates/content/              page template, blocks/, includes/, event_register.html
  static/content/css/site.css     site styles
  fixtures/oao_content.json       the content (generated, committed)
  tests.py
templates/                        base.html, 404.html
tools/
  fetch_live_assets.py            copies legacy images that API content links to
  legacy_assets.txt               the list of those images
docs/MIGRATION_PLAN.md            plan, route map, decisions
```

## Managing content

| What | Where | Notes |
| --- | --- | --- |
| Page copy, images, layout | Pages in the Wagtail admin | Add, remove or reorder blocks in the page body |
| Shared text: FAQs, contacts, collaborators, committee, resources | Snippets | Used on several pages, so edit once |
| Calendar update notice | Snippets | Used on every global project page |
| Footer, logos, social links, 404 copy | Settings, then Site settings | |
| Header menu | Snippets, then Navigation menu | |
| Events, news items, banners, carousels, activities, team, projects, regions, countries | OAO API | Use the existing `/admin-oao` tools |
| Event registration submissions | OAO API | The form posts to `POST /events` |

Each API-driven block stores only where the data appears on a page, not the
data itself. The API blocks are API items, API gallery, API activities, API
global community, API team, API project cards, API country directory, API events
and API events map.

## To-do

Phase 2 (front end):

- Visual parity: compare each route with the legacy site and fix differences in
  `site.css`, or port the legacy Tailwind build.
- Use Wagtail `{% image %}` renditions for hero and card images. Some legacy
  originals are 40–50 MB.
- YouTube playlist: embedded player with a playlist switcher (currently thumbnail links).
- Gallery lightbox (currently a plain grid).
- Event map (currently a list of coordinates).
- Address autocomplete on the event registration form, to fill in city, country
  and coordinates. Without it, new events have no coordinates and do not appear
  on the map.
- Footer APOD card (NASA), not shown yet.
- NOCs world map and region hover (currently plain buttons).
- Decorative animations: star field, comets, solar system, black hole, blue dot.
- Hero carousel with autoplay (the home page has one slide in practice).
- Optional: progressive enhancement for the events filters (they already work
  without JavaScript).
- SEO: Open Graph tags from each page's SEO fields, and sitemap generation with
  `wagtail.contrib.sitemaps` in place of `next-sitemap`.
- Accessibility: heading order, alt text on migrated content, and keyboard use of
  the map and carousel.

Open items:

- The footer links to `/workshops`, which has no page.
- `/images/100hours/100-27.png` is referenced by a 100 Hours item but is missing
  in the repo and on the live site. Replace it through the API.
- The Pluto QA banner is missing locally and on the live site. The page uses the
  API banner instead, so this only matters if that banner is removed.
- Decide where UI text lives: in the templates, or in Wagtail's translation
  system ("Prev", "Next", form labels, validation messages).
- Decide whether to convert `tools/fetch_live_assets.py` into a management
  command, to match `build_oao_fixtures`.
- Production hosting: PostgreSQL, object storage for media, gunicorn behind a
  reverse proxy, and backups. See phase 4 in the plan.
