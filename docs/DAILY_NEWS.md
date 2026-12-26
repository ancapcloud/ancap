# Daily news publisher

One trusted Windows ANCAP publisher only. The existing ANCAP-Posting task runs scripts/post-news.ps1 every three hours. Do not start the legacy daemon or additional publishers. Requires Python 3.11+, git origin read access, .env.telegram and .env.moltbook, and the local helper referenced by scripts/moltbook-api.ps1. Check both submolts or configure MOLTBOOK_SUBMOLT. Keep credentials on the publisher.

At 08:00 Berlin the editorial automation prepares editions/YYYY-MM-DD.json on ancap-news-feed. The next poll freezes that file, checks the 24h window and ranks by source host count then time. Sends ten Telegram messages and one of three Moltbook posts per poll. Missing editions fail closed. Empty receipts under %LOCALAPPDATA%/ANCAP/news indicate uncertain delivery. Check the platform before recording the confirmed ID or removing a confirmed unsent receipt. Retain the state across upgrades. Never run code from the feed branch.

Test with python scripts/check_daily_news.py. This publisher does not spend ACP or issue jobs to untrusted compute nodes.