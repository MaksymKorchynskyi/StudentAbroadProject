<img src=".github/assets/banner.jpg" alt="StudentAbroad: Ukraine for you, world for you" width="100%">

[English](README.md) · **Українська**

# StudentAbroad

Сайт, де українські студенти знаходять програми навчання за кордоном і читають відгуки тих, хто вже на них побував. Будь-хто може додати програму зі своїм відгуком через публічну форму; модератори перевіряють її в адмінці, перш ніж вона з'явиться на сайті. Інтерфейс і контент доступні українською та англійською.

**Сайт:** [studentabroad.org.ua](https://studentabroad.org.ua)

<table>
  <tr>
    <td width="50%"><img src=".github/assets/screenshots/program-list.png" alt="Список програм"><br><sub>Програми з фільтрами за базовим університетом і рівнем навчання</sub></td>
    <td width="50%"><img src=".github/assets/screenshots/university-list.png" alt="Список університетів"><br><sub>Університети-партнери з фільтром за країною</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src=".github/assets/screenshots/university-page.jpg" alt="Сторінка університету"><br><sub>Сторінка університету</sub></td>
    <td width="50%"><img src=".github/assets/screenshots/share-form.png" alt="Форма Share my program"><br><sub>Публічна форма для додавання програми</sub></td>
  </tr>
</table>

## Можливості

- Каталог програм із фільтрами та пошуком за назвою програми, університетом, факультетом або текстом відгуку
- Каталог університетів: окрема сторінка для кожного з пов'язаними програмами
- Публічна форма для нових програм; вони приховані, доки їх не схвалять в адмінці
- Адмінка на django-unfold: масово публікувати, знімати з публікації й дублювати програми
- JSON API лише для читання, що віддає тільки опублікований контент
- SEO: slug-адреси, `sitemap.xml`, Open Graph, 301-редиректи зі старих адрес `?id=` і `/en/`

## Інженерна частина

**Захист публічної форми від спаму.** Перевірки йдуть від найдешевшої до найдорожчої: ліміт спроб з одного IP, honeypot-поле, підписана серверна позначка часу (відсікає підроблені й надто швидкі відправки), очищення введення від HTML і керівних символів, ліміт успішних відправок з IP і наостанок Cloudflare Turnstile.

**Безпека.** Content-Security-Policy, HSTS, cookie лише через HTTPS, `X-Frame-Options: DENY`. Адмінка живе на нестандартній адресі, а django-axes блокує вхід після кількох невдалих спроб.

**Деплой.** Пуш у `production` спершу запускає CI: тести, `check --deploy`, перевірку, що всі міграції створені, `collectstatic`, `nginx -t`, shellcheck і збірку образу. Якщо все зелене, GitHub Actions деплоїть по SSH через [`deploy.sh`](deployment/scripts/deploy.sh), який:

1. робить `pg_dump` і перевіряє його; якщо бекап не вдався, деплой зупиняється;
2. збирає нові образи, запускає міграції та `collectstatic`, поки працює стара версія;
3. перемикає контейнери (простій близько секунди);
4. чекає на healthcheck, відкриває головні сторінки через nginx і порівнює кількість рядків у таблицях із бекапом;
5. якщо щось із цього не вдалося, автоматично повертає попередні образи.

**Бекапи.** Щоночі cron робить `pg_dump`, копію поза сервером і дзеркало медіа з R2 через rclone. [`restore.sh --check`](deployment/scripts/restore.sh) відновлює дамп у тимчасову базу, щоб переконатися, що бекап справді робочий.

**Медіа.** Завантажені зображення перевіряються й зменшуються через Pillow, а картки у списках використовують згенеровані WebP-мініатюри замість оригіналів. Файли зберігаються в Cloudflare R2.

## Архітектура і стек

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/architecture-dark.png">
  <img src=".github/assets/architecture-light.png" alt="Архітектура: браузер, Cloudflare, далі nginx, Django і PostgreSQL у Docker Compose на VPS; зображення в Cloudflare R2; GitHub Actions деплоїть по SSH через deploy.sh; нічні бекапи копіюються поза сервер через rclone">
</picture>

| Шар | Технології |
|---|---|
| Backend | Python 3.12, Django 5.2, Django REST Framework, django-unfold, django-axes |
| Frontend | шаблони Django, SCSS, vanilla JS (ES-модулі, без збирача) |
| Дані | PostgreSQL 15, Cloudflare R2 через django-storages |
| Інфраструктура | Docker Compose на VPS, nginx, gunicorn, WhiteNoise, Let's Encrypt, Cloudflare |
| CI/CD, моніторинг | GitHub Actions, Sentry |

## Локальний запуск

```bash
cp .env.example .env
docker compose up -d                                       # http://localhost:8000
docker compose exec web python manage.py createsuperuser
make test-data                                             # необов'язково: фейкові дані, стирає локальну базу
```

Локальний compose використовує власну базу, `DEBUG=True`, тестові ключі Turnstile і локальне сховище медіа, тож продакшн не зачіпається.

```bash
make test     # тести Django
make check    # system checks + перевірка, що всі міграції створені
```

## Структура

```
backend/
  config/          налаштування, URL, CSP-middleware, sitemap
  programs/        програми, форма, антиспам, API
  universities/    університети, обробка зображень, API
  faq/             FAQ
  templates/  static/  locale/
deployment/        конфіг nginx, скрипти deploy / backup / restore
.github/workflows/ CI і деплой
```

Деплой, бекапи й обслуговування сервера: [deployment/README.md](deployment/README.md).
