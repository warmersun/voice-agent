#!/usr/bin/env bash
# Stop Kanban ops voice stack and clear runtime session env.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SESSION="${VOICE_TMUX_SESSION:-voice-kanban-ops}"

if tmux has-session -t "$SESSION" 2>/dev/null; then
  tmux kill-session -t "$SESSION"
  echo "Stopped tmux session '$SESSION' (token | agent | frontend)"
else
  echo "No tmux session '$SESSION' — nothing to stop"
fi

if [[ -x "$ROOT/.venv/bin/python" ]]; then
  "$ROOT/.venv/bin/python" -c "from kanban_ops_config import clear_session_env; clear_session_env()"
elif [[ -f "$ROOT/.kanban-ops-session.env" ]]; then
  rm -f "$ROOT/.kanban-ops-session.env"
fi

echo "Cleared $ROOT/.kanban-ops-session.env (if present)"
