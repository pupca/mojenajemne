#!/usr/bin/env bash
# Nightly backup (systemd timer mojenajemne-backup, set up by cloud-init): a PostgreSQL dump to
# the private ops bucket, kept 35 days (infra/terraform/storage.tf). Uploaded files live in their
# own versioned S3 bucket (infra/terraform/files.tf) and need no copy here.
# Restore: see infra/README.md.
set -euo pipefail
cd /opt/mojenajemne

BUCKET=$(sed -n 's/^BACKUP_BUCKET=//p' .env)
STAMP=$(date -u +%Y-%m-%dT%H%M%SZ)

docker compose exec -T db pg_dump -U mojenajemne --format=custom mojenajemne |
  aws s3 cp - "s3://$BUCKET/backups/db/$STAMP.dump" --only-show-errors

echo "Záloha $STAMP je v s3://$BUCKET/backups/db/"
