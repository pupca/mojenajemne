#!/usr/bin/env bash
# Nightly backup (systemd timer mojenajemne-backup, set up by cloud-init):
# a PostgreSQL dump and the uploaded files (photos, documents) to the private S3 bucket.
# The bucket keeps dumps 35 days and old versions of files 90 days (infra/terraform/storage.tf).
# Restore: see infra/README.md.
set -euo pipefail
cd /opt/mojenajemne

BUCKET=$(sed -n 's/^BACKUP_BUCKET=//p' .env)
STAMP=$(date -u +%Y-%m-%dT%H%M%SZ)

docker compose exec -T db pg_dump -U mojenajemne --format=custom mojenajemne |
  aws s3 cp - "s3://$BUCKET/backups/db/$STAMP.dump" --only-show-errors
aws s3 sync /srv/data/media "s3://$BUCKET/backups/media/" --delete --only-show-errors

echo "Záloha $STAMP je v s3://$BUCKET/backups/"
