<img src=".github/assets/banner.jpg" alt="StudentAbroad: Ukraine for you, world for you" width="100%">

**English** · [Українська](README.uk.md)

# StudentAbroad

A website where Ukrainian students find study-abroad programs and read reviews from students who have already been on them. Anyone can submit a program with their review through a public form; moderators check it in the admin panel before it goes live. Content and interface are available in Ukrainian and English.

**Live:** [studentabroad.org.ua](https://studentabroad.org.ua)

<table>
  <tr>
    <td width="50%"><img src=".github/assets/screenshots/program-list.png" alt="Program list"><br><sub>Programs, filtered by home university and study level</sub></td>
    <td width="50%"><img src=".github/assets/screenshots/university-list.png" alt="University list"><br><sub>Partner universities, filtered by country</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src=".github/assets/screenshots/university-page.jpg" alt="University page"><br><sub>University page</sub></td>
    <td width="50%"><img src=".github/assets/screenshots/share-form.png" alt="Share my program form"><br><sub>Public form for submitting a program</sub></td>
  </tr>
</table>

## Features

- Program catalog with filters, plus search by program, university, faculty or review text
- University directory with a page per university and the programs linked to it
- Public submission form; new programs stay hidden until approved in the admin
- Admin panel on django-unfold: approve, unpublish and duplicate programs in bulk
- Read-only JSON API that returns only published content
- SEO: slug URLs, `sitemap.xml`, Open Graph tags, 301 redirects from old `?id=` and `/en/` URLs

## Engineering

**Spam protection on the public form.** Checks run from cheapest to most expensive: per-IP attempt limit, honeypot field, signed server timestamp (rejects forged or too-fast submissions), HTML and control characters stripped from input, per-IP submission limit, then Cloudflare Turnstile.

**Security.** Content-Security-Policy, HSTS, secure cookies, `X-Frame-Options: DENY`. The admin lives on a non-default URL, and django-axes locks it after repeated failed logins.

**Deploys.** A push to `production` runs CI first: tests, `check --deploy`, a missing-migrations check, `collectstatic`, `nginx -t`, shellcheck and an image build. If everything passes, GitHub Actions deploys over SSH with [`deploy.sh`](deployment/scripts/deploy.sh), which:

1. takes a `pg_dump` and verifies it, aborting the deploy if the backup fails;
2. builds the new images, runs migrations and `collectstatic` while the old version is still serving;
3. switches containers (about a second of downtime);
4. waits for health checks, requests the main pages through nginx and compares table row counts with the backup;
5. rolls back to the previous images automatically if any of that fails.

**Backups.** A nightly cron `pg_dump` with an off-site copy and an R2 media mirror via rclone. [`restore.sh --check`](deployment/scripts/restore.sh) restores a dump into a throwaway database to prove the backup is usable.

**Media.** Uploaded images are validated and downscaled with Pillow, and list cards use generated WebP thumbnails instead of the originals. Files are stored in Cloudflare R2.

## Architecture and stack

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/architecture-dark.png">
  <img src=".github/assets/architecture-light.png" alt="Architecture: browser, Cloudflare, then nginx, Django and PostgreSQL in Docker Compose on a VPS; images in Cloudflare R2; GitHub Actions deploys over SSH with deploy.sh; nightly backups copied off-site with rclone">
</picture>

| Layer | Technologies |
|---|---|
| Backend | Python 3.12, Django 5.2, Django REST Framework, django-unfold, django-axes |
| Frontend | Django templates, SCSS, vanilla JS (ES modules, no bundler) |
| Data | PostgreSQL 15, Cloudflare R2 via django-storages |
| Infrastructure | Docker Compose on a VPS, nginx, gunicorn, WhiteNoise, Let's Encrypt, Cloudflare |
| CI/CD, monitoring | GitHub Actions, Sentry |

## Running locally

```bash
cp .env.example .env
docker compose up -d                                       # http://localhost:8000
docker compose exec web python manage.py createsuperuser
make test-data                                             # optional: fake data, wipes the local DB
```

The local compose file uses its own database, `DEBUG=True`, Turnstile test keys and local media storage, so nothing touches production.

```bash
make test     # Django tests
make check    # system checks + missing migrations
```

## Project layout

```
backend/
  config/          settings, URLs, CSP middleware, sitemaps
  programs/        programs, submission form, anti-spam, API
  universities/    universities, image processing, API
  faq/             FAQ
  templates/  static/  locale/
deployment/        nginx config, deploy / backup / restore scripts
.github/workflows/ CI and deploy
```

Deployment and operations guide (in Ukrainian): [deployment/README.md](deployment/README.md).
