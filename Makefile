# Local development (docker-compose.yml). Production: deployment/README.md
.PHONY: up down build restart logs shell bash test check test-data

up:
	docker compose up -d

down:
	docker compose down

build:
	docker compose build

restart:
	docker compose restart

logs:
	docker compose logs -f

shell:
	docker compose exec web python manage.py shell

bash:
	docker compose exec web bash

test:
	docker compose exec web python manage.py test

check:
	docker compose exec web python manage.py check
	docker compose exec web python manage.py makemigrations --check --dry-run

# Deletes ALL content in the LOCAL database and fills it with fake data.
test-data:
	docker compose exec web python manage.py setup_test_data
