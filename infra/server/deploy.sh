#!/usr/bin/env bash
# Deploys one release on the server: deploy.sh <image-tag>
# Run as root through AWS Session Manager (the GitHub deploy job does this after copying
# infra/server/ from S3 into /opt/mojenajemne). Safe to run again with the same tag.
set -euo pipefail

TAG="${1:?usage: deploy.sh <image-tag>}"
DIR=/opt/mojenajemne
PARAMS=/mojenajemne/prod/
cd "$DIR"

imds() {
  local token
  token=$(curl -fsS -X PUT http://169.254.169.254/latest/api/token \
    -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
  curl -fsS -H "X-aws-ec2-metadata-token: $token" "http://169.254.169.254/latest/meta-data/$1"
}
REGION=$(imds placement/region)
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com"

# Configuration and secrets: every parameter under $PARAMS becomes NAME=value (readable only by root).
umask 077
{
  aws ssm get-parameters-by-path --region "$REGION" --path "$PARAMS" --recursive \
    --with-decryption --query 'Parameters[].[Name,Value]' --output text |
    while IFS=$'\t' read -r name value; do printf '%s=%s\n' "${name##*/}" "$value"; done
  echo "REGISTRY=$REGISTRY"
  echo "IMAGE_TAG=$TAG"
} > .env.new
mv .env.new .env
umask 022

aws ecr get-login-password --region "$REGION" |
  docker login --username AWS --password-stdin "$REGISTRY" >/dev/null

install -d -o 10001 -g 10001 /srv/data/media /srv/data/static /srv/data/inbound
install -d /srv/data/postgres /srv/data/caddy

docker compose pull --quiet
docker compose up -d --wait db redis
docker compose run --rm --no-deps backend python manage.py migrate --noinput
docker compose run --rm --no-deps backend python manage.py collectstatic --noinput -v 0
docker compose up -d --remove-orphans

# Timers that come with the release (cloud-init only sets up what the first boot needs).
install -m 644 systemd/*.service systemd/*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now mojenajemne-inbound.timer

# The backend answers through Caddy's local admin port before the release counts as deployed.
for _ in $(seq 1 30); do
  if curl -fsS -o /dev/null -H 'Host: localhost' http://127.0.0.1:8080/api/auth/csrf/; then
    echo "$TAG" > deployed-tag
    docker image prune -af --filter until=168h >/dev/null
    echo "Nasazeno: $TAG"
    exit 0
  fi
  sleep 2
done
docker compose ps
docker compose logs --tail 50 backend web
echo "Backend neodpovídá, nasazení $TAG selhalo." >&2
exit 1
