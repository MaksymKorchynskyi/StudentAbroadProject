# Деплой і обслуговування StudentAbroad

Сайт працює в Docker Compose на VPS. Схема запиту:

```
відвідувач → Cloudflare (DNS + проксі, Turnstile) → nginx (TLS, статика) → gunicorn/Django → PostgreSQL 15
                                                                           ↘ Cloudflare R2 (медіа)
```

| Що | Де |
|---|---|
| Код на сервері | `~/app/StudentAbroadProject` (гілка `production`) |
| Налаштування | `~/app/StudentAbroadProject/.env` (зразок: `.env.example`) |
| База даних | Docker-том `studentabroadproject_postgres_data_prod` |
| Статика / локальні медіа / кеш | томи `..._static_volume`, `..._media_volume`, `..._cache_volume` |
| Сертифікати | `./certbot/conf` (Let's Encrypt, оновлює контейнер certbot) |
| Бекапи | `~/backups/studentabroad` (+ копія поза сервером, див. нижче) |
| Стан деплою | `./.deploy/` (останній задеплоєний коміт, історія) |

> **Ніколи** не перейменовуйте томи і compose-проєкт (`studentabroadproject`) і не змінюйте мажорну версію Postgres (15) без dump/restore. Нова назва тому означає нову, **порожню** базу.

---

## Звичайний деплой

1. Зміни потрапляють у гілку `production` (merge або push).
2. GitHub Actions (`.github/workflows/deploy.yml`) спершу запускає перевірки: тести, `check --deploy`, `makemigrations --check`, `collectstatic`, перевірку конфігу nginx, shellcheck і збірку образу. Якщо щось червоне, деплою не буде.
3. Потім CI заходить на сервер по SSH, переводить код на `origin/production` і запускає `deployment/scripts/deploy.sh`. Ручні правки відстежуваних файлів на сервері зберігаються в `git stash` (список видно в лозі деплою, `git stash list`), а неврахований файл, що стоїть на шляху нового файлу, переноситься в `.deploy/moved-aside-<час>/`. `.env`, `certbot/` і бекапи не чіпаються.

Що робить `deploy.sh` (до кроку 6 працюючий сайт не змінюється):

1. Перевіряє `.env` (обов'язкові лише `SECRET_KEY`, `DATABASE_PASSWORD`, `ALLOWED_HOSTS`, а також `DEBUG=False`; решта змінних дає лише попередження), місце на диску (якщо менше 2 ГБ, прибирає невикористані образи), блокування від паралельного запуску.
2. Перевіряє, що контейнер бази використовує **саме** том `..._postgres_data_prod`. Якщо ні, зупиняється.
3. Робить `pg_dump` (файл `~/backups/studentabroad/db/studentabroad_<дата>_pre-deploy-<коміт>.dump`) і перевіряє його через `pg_restore --list`. Якщо бекап не вдався, деплой зупиняється.
4. Збирає нові образи, перевіряє `nginx -t` і `manage.py check --deploy`.
5. Застосовує міграції (вони мають бути лише додавальні, сумісні з попередньою версією коду) і `collectstatic`.
6. Перемикає контейнери на нові образи.
7. Чекає healthcheck, відкриває головні сторінки через nginx (усі мають дати 200) і порівнює кількість рядків у таблицях з бекапом.
8. Якщо крок 6 або 7 не вдався, автоматично повертає попередні образи й попередній маніфест статики.

Перемикання займає близько секунди: перезапускаються контейнери web і nginx, база працює далі. Перший деплой після аудиту один раз перестворює і контейнер бази (з'явився healthcheck), тоді це ~10–15 секунд. Поки nginx перезапускається, Cloudflare показує свою сторінку помилки. Якщо nginx уже працює, а Django ще стартує, nginx показує сторінку «Сайт оновлюється».

Запустити вручну на сервері:

```bash
cd ~/app/StudentAbroadProject
git fetch origin production && git merge --ff-only origin/production
bash deployment/scripts/deploy.sh
```

Відкотитися вручну на попередній реліз (образи з тегом `rollback` лишаються після кожного деплою):

```bash
cd ~/app/StudentAbroadProject
IMAGE_TAG=rollback docker compose -p studentabroadproject -f .deploy/rollback-compose.yml \
  --project-directory . up -d --no-deps --no-build web nginx
```

### Правила для міграцій

- Тільки додавальні зміни: нові таблиці, нові поля з `null=True` або з `db_default`.
- Видалення або перейменування поля робиться у два релізи: спершу код перестає ним користуватися, і лише в наступному релізі поле видаляється.
- Перед merge подивіться SQL: `python manage.py sqlmigrate <app> <номер>`.

---

## Бекапи

Щоденний бекап (cron на сервері, `crontab -e`):

```cron
0 3 * * * $HOME/app/StudentAbroadProject/deployment/scripts/backup.sh >> $HOME/backups/studentabroad/backup.log 2>&1
```

Налаштування у `~/.config/studentabroad/backup.env` (необов'язково, але дуже бажано):

```bash
RCLONE_REMOTE=backup:studentabroad-backups   # копія поза VPS (будь-який rclone-remote: B2, S3, Google Drive)
RCLONE_R2_SOURCE=r2:studentabroad-media      # дзеркало медіа з R2
HEALTHCHECK_URL=https://hc-ping.com/<uuid>   # сповіщення, якщо бекап не відпрацював
RETENTION_DAYS=30
```

Без `RCLONE_REMOTE` бекапи лежать лише на тому ж сервері й загинуть разом із ним.

**Перевірка відновлення (раз на місяць):**

```bash
bash deployment/scripts/restore.sh --check ~/backups/studentabroad/db/<файл>.dump
```

Дамп відновлюється у тимчасову базу поруч із продакшеном, скрипт показує кількість програм, університетів і FAQ, потім видаляє тимчасову базу. Продакшн не змінюється.

**Відновлення продакшену з бекапу** (тільки якщо дані справді зіпсовані):

```bash
bash deployment/scripts/restore.sh ~/backups/studentabroad/db/<файл>.dump
```

Скрипт попросить ввести назву бази, спершу зробить свіжий бекап поточного стану (`..._pre-restore.dump`), зупинить web, відновить дамп в одній транзакції й запустить web знову.

---

## Перше встановлення на новому сервері

1. Встановити Docker Engine і плагін Compose.
2. `git clone -b production <repo> ~/app/StudentAbroadProject && cd ~/app/StudentAbroadProject`
3. `cp .env.example .env && chmod 600 .env` і заповнити всі значення (`SECRET_KEY`, `DATABASE_PASSWORD`, `TURNSTILE_*`, `ADMIN_URL`, R2, `LETSENCRYPT_EMAIL`).
4. DNS-записи в Cloudflare мають вказувати на сервер (можна тимчасово з вимкненим проксі).
5. `./init-letsencrypt.sh` (з `STAGING=1` для пробного запуску). Скрипт отримає сертифікат і запустить звичайний деплой.
6. `docker exec -it studentabroad_web_prod python manage.py createsuperuser`
7. Перенести дані: `restore.sh <дамп зі старого сервера>`.

---

## Що налаштувати поза кодом (рекомендовано)

| Що | Навіщо | Як |
|---|---|---|
| Cloudflare SSL/TLS: **Full (strict)** | шифрування Cloudflare → сервер з перевіркою сертифіката | SSL/TLS → Overview |
| Firewall на VPS | сервер приймає 80/443 лише від Cloudflare, нікого не пускає в обхід | `ufw default deny incoming`, `ufw allow OpenSSH`, дозволити 80/443 для діапазонів з https://www.cloudflare.com/ips/ |
| **Cloudflare Access** на шлях адмінки | 2FA / вхід через пошту організації перед логіном Django | Zero Trust → Access → Applications → Self-hosted, шлях `studentabroad.org.ua/<ADMIN_URL>` |
| `ADMIN_URL` у `.env` | адмінку не знаходять сканери `/admin/` | будь-який неочевидний шлях, напр. `manage-7f3k2/` |
| Окремий бакет і токен R2 для продакшену | локальна розробка не чіпає продакшн-медіа | токен з правами Object Read & Write лише на цей бакет |
| Власний домен для R2 | `r2.dev` призначений для розробки й має ліміти | R2 → бакет → Custom Domains (`media.studentabroad.org.ua`), потім `AWS_S3_CUSTOM_DOMAIN` |
| Uptime-моніторинг | дізнатися про падіння раніше за користувачів | UptimeRobot / Better Stack на `https://studentabroad.org.ua/healthz` (відповідає `ok`, якщо працює база) |
| Sentry | бачити 500-помилки | `SENTRY_DSN` у `.env` |
| `SSH_HOST_FINGERPRINT` у секретах GitHub | CI перевіряє, що підключається саме до вашого сервера | `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub -E sha256` |
| Окремий користувач для деплою | ключ у GitHub не дає повного доступу до сервера | користувач у групі `docker` лише з цим репозиторієм |

---

## Корисні команди

```bash
DC="docker compose -p studentabroadproject -f docker-compose.prod.yml"

$DC ps                                   # стан контейнерів і healthcheck
$DC logs -f --tail 100 web               # логи Django/gunicorn
$DC logs -f --tail 100 nginx             # access-лог з реальними IP відвідувачів
docker exec -it studentabroad_web_prod python manage.py shell
docker exec -it studentabroad_web_prod python manage.py createsuperuser
docker exec -it studentabroad_web_prod python manage.py axes_reset_username <логін>   # розблокувати адміна
cat .deploy/history.log                  # історія деплоїв
```

**Content-Security-Policy зламала щось на сторінці?** Тимчасово додайте `CSP_REPORT_ONLY=True` у `.env` і перезапустіть web (`$DC up -d web`): політика лише повідомлятиме про порушення в консолі браузера, нічого не блокуючи.

**Оновити список IP Cloudflare** (для визначення реального IP відвідувача):

```bash
bash deployment/scripts/update-cloudflare-ips.sh   # потім commit + звичайний деплой
```

**Ліміти:** форма приймає до 5 заявок на годину з одного IP (`SHARE_FORM_*` у `.env`), nginx обмежує POST на форму та логін адмінки (10 на хвилину, сплеск до 5), django-axes блокує логін після 5 невдалих спроб на годину.
