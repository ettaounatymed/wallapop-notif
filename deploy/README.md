# Running the scraper on a server

Runs the scraper 24/7 on a Linux server with systemd, and deploys every new
commit of `main` to it within a minute.

## Set up a server

As the user that will run the scraper (it needs sudo):

```bash
git clone https://github.com/ettaounatymed/wallapop-notif.git /data/workspace/wallapop-notif
/data/workspace/wallapop-notif/deploy/install.sh
```

Any folder works in place of `/data/workspace/wallapop-notif`. The installer
creates the Python virtualenv in `files/venv`, then installs and starts:

| Unit | What it does |
|---|---|
| `wallapop-notif.service` | Runs `scraper.py` and restarts it whenever it stops, and at boot. |
| `wallapop-deploy.timer` | Every minute, runs `wallapop-deploy.service` (the script `deploy/wallapop-deploy`, installed as `/usr/local/bin/wallapop-deploy`). |

To change the Telegram bot or chat without a commit, put `TELEGRAM_TOKEN=...`
and `TELEGRAM_CHAT_ID=...` in `files/.env` on the server (gitignored), then
`sudo systemctl restart wallapop-notif`.

## Deploying

Push to `main`. Within a minute the server:

1. updates its checkout to the new commit,
2. reinstalls dependencies if `files/requirements.txt` changed,
3. restarts the scraper,
4. checks the scraper is still running 30 seconds later. If it crashed, the
   server goes back to the previous commit and does not try that commit again;
   push a new commit to fix it.

The server keeps its own `files/seen_items.json`: a copy committed to git never
replaces it, so a deploy does not resend old listings.

The rollback only catches code that dies at startup. An error inside a check
(Wallapop or Telegram failing) is logged and the scraper carries on, so read the
log after a deploy.

Changes to the files in `deploy/` are not applied by the timer: run
`deploy/install.sh` again on the server after pulling them.

## Commands on the server

```bash
sudo journalctl -u wallapop-notif -f                       # scraper log
sudo journalctl -u wallapop-deploy -o cat | grep -E '^(Deploying|Deployed|.* crashed)'   # deploy history
sudo systemctl start wallapop-deploy                       # deploy now
sudo systemctl restart wallapop-notif                      # restart the scraper
```

Anyone who can push to `main` runs code on the server, as the user the
scraper runs as.
