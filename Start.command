#!/bin/bash
set -e
cd "$(dirname "$0")"
if curl -sf --max-time 3 http://127.0.0.1:8980/api/state >/dev/null; then
  open http://127.0.0.1:8980/
  echo 'Спектр уже запущен'
  exit 0
fi
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
if [ ! -f .venv/.ready ] || [ requirements.txt -nt .venv/.ready ]; then
  .venv/bin/python -m pip install -r requirements.txt
  touch .venv/.ready
fi
.venv/bin/python prepare.py
echo 'Запускаю Спектр. Чтобы остановить сервер, нажмите Ctrl+C.'
( for i in {1..120}; do
    if curl -sf --max-time 3 http://127.0.0.1:8980/api/state >/dev/null; then
      open http://127.0.0.1:8980/
      exit
    fi
    sleep 2
  done ) &
exec .venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8980 --no-access-log
