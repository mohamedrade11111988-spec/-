#!/usr/bin/env bash
# Runs the web app, the Telegram bot and the paper worker in one container.
# If any of them exits, the container fails so Railway restarts all three.
# Keep this service at one replica: a second bot or worker would conflict.
set -e
alembic upgrade head

trap 'kill $(jobs -p) 2>/dev/null; exit 0' TERM INT
python -m app.bot &
python -m app.worker &
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" &
wait -n || true
kill $(jobs -p) 2>/dev/null || true
exit 1
