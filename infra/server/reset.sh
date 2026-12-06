#!/usr/bin/env bash
# Empties production and starts it again from migrations (issue #49): every table, every
# uploaded file in the files bucket, and every login session goes. Then one owner gets their
# account back with fresh organizations (new addresses for bank notices).
#
#   bash /opt/mojenajemne/reset.sh --yes-delete-everything <owner e-mail> "<organization>"...
#
# Run as root through Session Manager, after the release you want is deployed (deployed-tag).
# The last nightly-style backup is taken first, so the old data stay in the ops bucket 35 days.
set -euo pipefail

if [[ "${1:-}" != "--yes-delete-everything" || $# -lt 3 ]]; then
  echo "usage: reset.sh --yes-delete-everything <owner e-mail> <organization>..." >&2
  exit 2
fi
EMAIL="$2"
shift 2
ORG_ARGS=()
for name in "$@"; do ORG_ARGS+=(--create-organization "$name"); done
cd /opt/mojenajemne
TAG=$(cat deployed-tag)

echo "== Záloha před smazáním"
bash backup.sh

echo "== Zastavení aplikace"
docker compose stop backend worker beat

echo "== Prázdná databáze"
docker compose exec -T db dropdb -U mojenajemne --force mojenajemne
docker compose exec -T db createdb -U mojenajemne -O mojenajemne mojenajemne

echo "== Smazání nahraných souborů"
docker compose run --rm --no-deps -T backend python manage.py shell -c '
from django.core.files.storage import default_storage as storage
bucket = getattr(storage, "bucket", None)
if bucket is None:
    raise SystemExit("Soubory nejsou v S3, nic k mazání.")
count = sum(1 for _ in bucket.objects.all())
bucket.objects.all().delete()
left = sum(1 for _ in bucket.objects.all())
print(f"Smazáno {count} souborů z {bucket.name}, zbývá {left}.")
assert left == 0, "Některé soubory zůstaly."
'

echo "== Nasazení $TAG na prázdnou databázi"
bash deploy.sh "$TAG"

echo "== Účet a organizace"
docker compose exec -T backend python manage.py add_member "$EMAIL" --role owner --superadmin "${ORG_ARGS[@]}"
docker compose exec -T backend python manage.py showmigrations --plan | grep -c '\[X\]' |
  xargs -I{} echo "Provedených migrací: {}"
echo "Hotovo. Nové adresy pro avíza jsou výše, nastavte je v bance."
