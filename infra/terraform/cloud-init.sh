#!/bin/bash
# First boot of the server (Amazon Linux 2023, arm64): Docker, swap, the data disk at /srv/data,
# nightly backups and weekly security updates. The app itself arrives with the first deploy
# (infra/server/deploy.sh). Terraform template: only data_volume_id is substituted.
set -euxo pipefail

dnf -y install docker
COMPOSE_VERSION=v5.8.1
COMPOSE_SHA256=e169103deb35aa6633a78eca0a2a0658275d573dd689a33c839c71badfa00cce
mkdir -p /usr/local/lib/docker/cli-plugins
curl -fsSL -o /usr/local/lib/docker/cli-plugins/docker-compose \
  "https://github.com/docker/compose/releases/download/$COMPOSE_VERSION/docker-compose-linux-aarch64"
echo "$COMPOSE_SHA256  /usr/local/lib/docker/cli-plugins/docker-compose" | sha256sum -c -
chmod 755 /usr/local/lib/docker/cli-plugins/docker-compose
systemctl enable --now docker

# 2 GB swap: the small instance has 2 GB of memory.
if [ ! -f /swapfile ]; then
  dd if=/dev/zero of=/swapfile bs=1M count=2048
  chmod 600 /swapfile
  mkswap /swapfile
  echo '/swapfile none swap defaults 0 0' >> /etc/fstab
fi
swapon -a

# The data disk (attached by Terraform after boot, so wait for it). Formatted only when empty.
SERIAL=$(echo "${data_volume_id}" | tr -d '-')
DEV=""
for _ in $(seq 1 120); do
  DEV=$(lsblk -ndo NAME,SERIAL | awk -v s="$SERIAL" '$2 == s { print "/dev/" $1 }')
  [ -n "$DEV" ] && break
  sleep 5
done
[ -n "$DEV" ]
blkid "$DEV" || mkfs.xfs -L mojenajemne "$DEV"
mkdir -p /srv/data
grep -q 'LABEL=mojenajemne' /etc/fstab || echo 'LABEL=mojenajemne /srv/data xfs defaults,nofail 0 2' >> /etc/fstab
mount -a
install -d /opt/mojenajemne /srv/data/postgres /srv/data/caddy
install -d -o 10001 -g 10001 /srv/data/media /srv/data/static

cat > /etc/systemd/system/mojenajemne-backup.service <<'EOF'
[Unit]
Description=Moje najemne: database and files backup to S3
ConditionPathExists=/opt/mojenajemne/backup.sh
[Service]
Type=oneshot
ExecStart=/bin/bash /opt/mojenajemne/backup.sh
EOF
cat > /etc/systemd/system/mojenajemne-backup.timer <<'EOF'
[Unit]
Description=Nightly backup of Moje najemne
[Timer]
OnCalendar=*-*-* 02:30:00 UTC
Persistent=true
RandomizedDelaySec=10m
[Install]
WantedBy=timers.target
EOF
cat > /etc/systemd/system/security-updates.service <<'EOF'
[Unit]
Description=Install security updates
[Service]
Type=oneshot
ExecStart=/usr/bin/dnf -y upgrade --security --refresh
EOF
cat > /etc/systemd/system/security-updates.timer <<'EOF'
[Unit]
Description=Weekly security updates
[Timer]
OnCalendar=Sun *-*-* 03:30:00 UTC
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now mojenajemne-backup.timer security-updates.timer
