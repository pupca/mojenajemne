#!/usr/bin/env bash
# Every minute (systemd timer mojenajemne-inbound): moves bank notices that Amazon SES stored in
# s3://<bucket>/inbound/ to /srv/data/inbound/new, where the worker reads them (banking/inbox.py).
# Files are downloaded into tmp/ first and renamed into new/ only when complete.
set -euo pipefail
cd /opt/mojenajemne

BUCKET=$(sed -n 's/^BACKUP_BUCKET=//p' .env)
DIR=/srv/data/inbound
install -d -o 10001 -g 10001 -m 700 "$DIR" "$DIR/tmp" "$DIR/new"

aws s3 mv "s3://$BUCKET/inbound/" "$DIR/tmp/" --recursive --only-show-errors
for f in "$DIR"/tmp/*; do
  [ -f "$f" ] || continue
  chown 10001:10001 "$f"
  chmod 600 "$f"
  mv "$f" "$DIR/new/"
done
