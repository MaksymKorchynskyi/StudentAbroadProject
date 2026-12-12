# StudentAbroadProject

Офіційний сайт StudentAbroad (https://studentabroad.org.ua): платформа, де студенти знаходять програми навчання за кордоном і діляться своїм досвідом.

## Технології

- **Backend:** Python 3.12, Django 5.2, Django REST Framework (публічний API лише для читання), django-unfold (адмінка), django-axes
- **Frontend:** серверні шаблони Django, SCSS → `static/project/css/style.css`, ES-модулі без збірки (`static/js`)
- **Дані:** PostgreSQL 15, медіа в Cloudflare R2
- **Інфраструктура:** Docker Compose на VPS, nginx + gunicorn, Cloudflare (проксі, Turnstile), Let's Encrypt
- **CI/CD:** GitHub Actions: тести, а потім деплой гілки `production`

## Локальна розробка

```bash
cp .env.example .env        # для локального запуску достатньо як є
docker compose up -d        # http://localhost:8000
docker compose exec web python manage.py createsuperuser
make test-data              # (необов'язково) фейкові дані; ВИДАЛЯЄ весь контент локальної бази
```

`docker-compose.yml` сам підставляє локальну базу, `DEBUG=True`, тестові ключі Turnstile і вимикає R2 (завантаження йдуть у `backend/media`), тож локальна робота не зачіпає продакшн.

## Перевірки

```bash
make test     # тести Django
make check    # system checks + перевірка, що всі міграції створені
```

Ті самі перевірки (плюс `check --deploy`, `collectstatic`, `nginx -t`, shellcheck) запускає CI перед кожним деплоєм.

## Деплой

Див. [deployment/README.md](deployment/README.md): як працює деплой, бекапи, відновлення, налаштування Cloudflare.
