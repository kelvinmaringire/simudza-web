# Architecture

**Database-first:** Simudza is a registry database with surfaces (public site, marketplace, owner/staff dashboard, Wagtail admin, emails, cron). Do not build a website that happens to have a database.

- **Truth:** PostgreSQL schema (fields, defaults, migrations).
- **Rules:** Python domain layer—`services.py`, `verification/levels.py`, `verification/workflow.py`, `verification/dashboard.py`, model querysets (e.g. `visible_in_search()`).
- **Surfaces:** Templates and views render and collect input; they call domain code and display properties like `level_meta`, `is_trusted`, `freshness`—no duplicated trust/visibility logic in HTML.

When adding behavior, ask: *would a second client (API, export, job) use the same function without copying template `if` blocks?* If not, push logic down.

- **Cursor:** `.cursor/rules/database-first-architecture.mdc` (`alwaysApply`)
- **Claude Code:** `CLAUDE.md`, `.claude/rules/database-first-architecture.md`, and `.claude/rules/templates-no-business-logic.md` (HTML paths)

# Typography

Default app font: **Geist** (single family, light + dark).

- Google Fonts: https://fonts.google.com/specimen/Geist
- Loaded in `simudza/templates/base.html`
- Applied via `--default-font-family` / `--font-sans` in `simudza/static/css/theme.css`
- Weights in use: 400, 500, 600, 700

# Database dump (custom format)

```bash
docker compose exec -T db pg_dump -U postgres -d simudza_db -F c > simudza_db.dump
```

# Media out of the web container (or volume)

```bash
mkdir -p media_export
docker cp simudza_web:/app/media/. media_export/
```

# Restore on the server

```bash
cd /root/srv/simudza-web
```

## Restore DB (destructive — replaces the DB)

```bash
docker compose exec -T db psql -U postgres -d postgres -c "DROP DATABASE IF EXISTS simudza_db;"
docker compose exec -T db psql -U postgres -d postgres -c "CREATE DATABASE simudza_db;"
docker compose exec -T db pg_restore -U postgres -d simudza_db --no-owner --no-acl < simudza_db.dump
```

## Restore media into the web container

```bash
docker compose exec -T web sh -c "rm -rf /app/media/*"
docker cp media_export/. simudza_web:/app/media/
```

# Admin import / export (Wagtail `/admin/`)

Each registry list (Businesses, Products, Categories, Directory, Inventory, Marketplace orders/carts/checkouts, Reviews, Users) has **Import CSV**, **Import Excel**, **Export CSV**, and **Export Excel** in the header actions menu (⋯).

- Upload shows a **dry-run preview** (new / update / skip / errors) before you confirm.
- **Business** and **Product** rows match on `slug` for updates.
- **User** import never includes passwords; new users get an unusable password until reset.
- Importing **orders** or **carts** does not run checkout, payment, or stock workflows — line items appear in export as a read-only `items` column only.

# Site hostname

Wagtail stores the site's own hostname in a database row, which migrations seed
as plain `localhost`. Left there, every absolute URL built without a request —
admin notification emails, "view live" links, `page.get_full_url()` — points at
localhost.

`WAGTAILADMIN_BASE_URL` is the single source for it. It defaults to the first
real host in `DJANGO_ALLOWED_HOSTS`, so production is right on its own; in
development set it in `.env`, because the port the browser uses is the one
docker-compose publishes, not the 8000 the container listens on:

```
WAGTAILADMIN_BASE_URL=http://localhost:8002
```

`entrypoint.sh` runs this after `migrate`, so every environment corrects itself
on restart. It is idempotent and safe to run by hand:

```bash
docker compose exec -T web python manage.py set_default_site --dry-run
docker compose exec -T web python manage.py set_default_site
```

The site's display name (the `- Simudza` in every page title) is filled in only
when blank, so renaming the site in Wagtail admin sticks. Use
`--site-name "New Name"` to overwrite it. To point at a host other than
`WAGTAILADMIN_BASE_URL`, pass `--base-url https://example.com`.

Note the difference from **Settings → SEO and discovery**: this row names the
*host*, while that panel holds the public-facing *name and description* used in
link previews, `manifest.json` and `llms.txt`.

# SEO and discovery files

Served by Django at the site root (nginx only answers `/static/` and `/media/`):

| URL | Source |
|-----|--------|
| `/sitemap.xml` + `/sitemap-<section>.xml` | Generated. Sections: `pages`, `static`, `businesses`, `products`, `marketplace` |
| `/robots.txt` | Generated, plus **Extra robots.txt rules** from admin |
| `/llms.txt`, `/llms-full.txt` | Generated from the registry; the full one is capped and cached for an hour |
| `/humans.txt` | **humans.txt credits** from admin, plus the technology list |
| `/manifest.json` | Site name, colours and icons from admin |
| `/.well-known/security.txt` (and `/security.txt`) | **404 until a security contact is set** in admin |
| `/ads.txt`, `/app-ads.txt` | **404 until records are pasted** in admin |

Edit the content under **Settings → SEO and discovery** in `/admin/`. The three
files above that 404 do so on purpose: a security.txt with no contact is
invalid, and an ads.txt is an assertion about who may sell the site's
advertising, so an empty one is a claim, not a blank.

The sitemap and `llms-full.txt` list only what `visible_in_search()` lists, so a
listing that has gone 365 days without re-confirmation, or whose company is
discontinued, keeps its page but drops out of both. Marketplace URLs disappear
entirely while the marketplace master switch is off.

AI crawlers are deliberately **not** blocked in `robots.txt` — that is what
`llms.txt` is for. Note that naming one (`User-agent: GPTBot`) would make it
ignore the `User-agent: *` group's `Disallow` lines altogether.

# Verification monitor (run daily)

Emails owners whose listings are older than 90 days (at most once every 30 days) and prints how many exceptions staff need to handle.

```bash
docker compose exec -T web python manage.py monitor_verification --dry-run
docker compose exec -T web python manage.py monitor_verification
```

Cron on the server (06:00 daily):

```cron
0 6 * * * cd /root/srv/simudza-web && docker compose exec -T web python manage.py monitor_verification >> /var/log/simudza-monitor.log 2>&1
```

Recompute data-quality scores (verification age and other time-based checks):

```bash
docker compose exec -T web python manage.py refresh_data_quality --dry-run
docker compose exec -T web python manage.py refresh_data_quality
```

Cron (06:15 daily, after verification monitor):

```cron
15 6 * * * cd /root/srv/simudza-web && docker compose exec -T web python manage.py refresh_data_quality >> /var/log/simudza-quality.log 2>&1
```

# Duplicate detection

Businesses and products are checked automatically on save. Possible duplicates are **flagged for review** under **Possible duplicates** in `/admin/` — listings are never edited or deleted automatically. "Not a duplicate" decisions are remembered; a dismissed pair is only reopened if a new hard identifier (barcode, SKU, website, email, phone) starts matching.

Re-check everything (after imports, or nightly):

```bash
docker compose exec -T web python manage.py scan_duplicates
docker compose exec -T web python manage.py scan_duplicates --products-only
```
