#!/usr/bin/env bash
# Sets up the scraper on a Linux server with systemd (Debian, Ubuntu...), from
# this checkout: installs the Python dependencies and two systemd units,
#   wallapop-notif.service  runs the scraper and restarts it whenever it stops,
#   wallapop-deploy.timer   deploys new commits of main every minute.
#
# Run it as the user who owns the checkout (it uses sudo where needed):
#   git clone https://github.com/ettaounatymed/wallapop-notif.git /data/workspace/wallapop-notif
#   /data/workspace/wallapop-notif/deploy/install.sh
#
# Safe to run again. Do run it again after changing anything in deploy/:
# the timer deploys the scraper's code, not these files.
set -euo pipefail

APP_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
RUN_USER=$(stat -c %U "$APP_DIR")
if [ "$(id -un)" != "$RUN_USER" ]; then
  echo "Run this as $RUN_USER, the owner of $APP_DIR." >&2
  exit 1
fi
SUDO=; [ "$(id -u)" = 0 ] || SUDO=sudo
cd "$APP_DIR"

if ! python3 -c 'import ensurepip' 2>/dev/null; then
  $SUDO apt-get install -y python3-venv
fi
[ -x files/venv/bin/python ] || python3 -m venv files/venv
files/venv/bin/pip install -q --upgrade pip
files/venv/bin/pip install -q -r files/requirements.txt

# The server keeps its own list of listings it has seen, apart from the copy in
# git. On a first install, start with none: the first check then remembers
# what is online now instead of sending a backlog of alerts.
# (Once set up, git marks the file skip-worktree: "S" below.)
flag=$(git ls-files -v files/seen_items.json | cut -c1)
if [ -n "$flag" ] && [ "$flag" != S ]; then
  git update-index --skip-worktree files/seen_items.json
  rm -f files/seen_items.json
fi

$SUDO install -m 0755 deploy/wallapop-deploy /usr/local/bin/wallapop-deploy
for unit in wallapop-notif.service wallapop-deploy.service wallapop-deploy.timer; do
  sed -e "s|@APP_DIR@|$APP_DIR|g" -e "s|@USER@|$RUN_USER|g" "deploy/$unit" \
    | $SUDO tee "/etc/systemd/system/$unit" >/dev/null
done
$SUDO systemctl daemon-reload
$SUDO systemctl enable -q wallapop-notif.service wallapop-deploy.timer
$SUDO systemctl restart wallapop-notif.service
$SUDO systemctl start wallapop-deploy.timer

sleep 3
systemctl --no-pager status wallapop-notif.service | head -3
echo "Scraper log:   sudo journalctl -u wallapop-notif -f"
echo "Deploy log:    sudo journalctl -u wallapop-deploy -o cat | grep -E '^(Deploying|Deployed|.* crashed)'"
