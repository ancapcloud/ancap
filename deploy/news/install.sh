#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
test "$(pwd -P)" = "$(realpath "$HOME/.local/share/ancap-news")" || { echo "Use a dedicated clone in ~/.local/share/ancap-news"; exit 1; }
conf="$HOME/.config/ancap-news.env"
units="$HOME/.config/systemd/user"
mkdir -p "$units" "$HOME/.local/state/ancap-news"
test -f "$conf" || { echo "Missing $conf"; exit 1; }
chmod 600 "$conf"
grep -Eq '^TELEGRAM_BOT_TOKEN=.+$' "$conf"
grep -Eq '^MOLTBOOK_API_TOKEN=.+$' "$conf"
test "$(loginctl show-user "$(id -un)" -p Linger --value)" = yes || { echo 'Enable loginctl linger for this user'; exit 1; }
export GIT_TERMINAL_PROMPT=0
git ls-remote --exit-code origin refs/heads/ancap-news-feed >/dev/null
git fetch --no-tags origin refs/heads/ancap-news-feed
git push --dry-run origin FETCH_HEAD:refs/heads/ancap-news-feed
/usr/bin/python3 scripts/check_daily_news.py
/usr/bin/python3 scripts/check_news_search.py
/usr/bin/python3 scripts/check_news_linux.py
if ! curl -fsS --max-time 5 http://127.0.0.1:9080/ >/dev/null 2>&1; then
    if ! test -s "$HOME/.config/ancap-news-search.key"; then
        /usr/bin/python3 -c "import secrets; print(secrets.token_hex(32))" > "$HOME/.config/ancap-news-search.key"
    fi
    export SEARXNG_SECRET="$(cat "$HOME/.config/ancap-news-search.key")"
    docker compose -p ancap-news -f deploy/news/compose.yml up -d
    curl -fsS --retry 12 --retry-connrefused --retry-delay 3 http://127.0.0.1:9080/ >/dev/null
fi
(cd scripts && /usr/bin/python3 -c 'import news_search; print("Candidates:",len(news_search.collect()))')
test "${WINDOWS_PUBLISHER_STOPPED:-}" = yes || { echo 'Stop Windows ANCAP-Posting and transfer delivery history before activation'; exit 1; }
install -m 644 deploy/news/ancap-news.{service,timer} "$units/"
systemctl --user daemon-reload
systemctl --user enable --now ancap-news.timer
systemctl --user list-timers ancap-news.timer
