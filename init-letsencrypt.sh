#!/bin/bash
# ============================================================
# StudentAbroad — first-time SSL certificate setup (new server only)
# ============================================================
# Run ONCE on a fresh server, after .env is filled in:
#   LETSENCRYPT_EMAIL=info@example.org ./init-letsencrypt.sh
# (or put LETSENCRYPT_EMAIL=... into .env). STAGING=1 requests a test
# certificate first, to avoid Let's Encrypt rate limits while experimenting.
#
# Steps:
#   1. a temporary self-signed certificate, so nginx can start
#   2. start nginx
#   3. replace it with a real Let's Encrypt certificate (webroot challenge)
#   4. run the normal deploy (migrations, static files, health checks)
#
# TLS settings live in deployment/nginx/snippets/tls.conf (nothing is downloaded).
# ============================================================
set -euo pipefail

cd "$(dirname "$0")"

if docker compose version &> /dev/null; then
  DC=(docker compose)
elif command -v docker-compose &> /dev/null; then
  DC=(docker-compose)
else
  echo "Error: Docker Compose is not installed." >&2
  exit 1
fi
dc() { "${DC[@]}" -p studentabroadproject -f docker-compose.prod.yml "$@"; }

domains=(studentabroad.org.ua www.studentabroad.org.ua)
rsa_key_size=4096
data_path="./certbot"
staging="${STAGING:-0}"

email="${LETSENCRYPT_EMAIL:-}"
if [ -z "$email" ] && [ -f .env ]; then
  email="$(grep -E '^LETSENCRYPT_EMAIL=' .env | tail -n 1 | cut -d= -f2- | tr -d '"'"'" || true)"
fi
if [ -z "$email" ]; then
  echo "Set LETSENCRYPT_EMAIL (an organisation mailbox) so Let's Encrypt can warn about expiring certificates." >&2
  exit 1
fi

if [ -d "$data_path/conf/live/${domains[0]}" ]; then
  read -r -p "Existing certificate found for ${domains[0]}. Replace it? (y/N) " decision
  if [ "$decision" != "Y" ] && [ "$decision" != "y" ]; then
    exit 0
  fi
fi

echo "### Creating a temporary certificate for ${domains[0]} ..."
path="/etc/letsencrypt/live/${domains[0]}"
mkdir -p "$data_path/conf/live/${domains[0]}" "$data_path/www"
dc run --rm --entrypoint "\
  openssl req -x509 -nodes -newkey rsa:$rsa_key_size -days 1\
    -keyout '$path/privkey.pem' \
    -out '$path/fullchain.pem' \
    -subj '/CN=localhost'" certbot

echo "### Starting nginx ..."
dc up --force-recreate -d nginx

echo "### Removing the temporary certificate ..."
dc run --rm --entrypoint "\
  rm -Rf /etc/letsencrypt/live/${domains[0]} && \
  rm -Rf /etc/letsencrypt/archive/${domains[0]} && \
  rm -Rf /etc/letsencrypt/renewal/${domains[0]}.conf" certbot

echo "### Requesting a Let's Encrypt certificate for ${domains[*]} ..."
domain_args=()
for domain in "${domains[@]}"; do
  domain_args+=(-d "$domain")
done
staging_arg=()
if [ "$staging" != "0" ]; then
  staging_arg=(--staging)
  echo "  (STAGING: test certificate, not trusted by browsers)"
fi

dc run --rm --entrypoint certbot certbot certonly --webroot -w /var/www/certbot \
  "${staging_arg[@]}" \
  --email "$email" \
  "${domain_args[@]}" \
  --rsa-key-size "$rsa_key_size" \
  --agree-tos --no-eff-email \
  --force-renewal

echo "### Reloading nginx ..."
dc exec nginx nginx -s reload

echo "### Running the deploy (migrations, static files, health checks) ..."
ALLOW_FRESH_DATABASE=1 bash deployment/scripts/deploy.sh

echo "============================================================"
if [ "$staging" != "0" ]; then
  echo "  Test (staging) certificate installed. Run again with STAGING=0 for a real one."
else
  echo "  Certificate installed: https://${domains[0]}"
fi
echo "============================================================"
