#!/usr/bin/env bash
# Start token server, LiveKit agent, and Vite frontend in a tmux session.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SESSION="${VOICE_TMUX_SESSION:-voice}"
ACTIVATE="source \"$ROOT/.venv/bin/activate\""

cd "$ROOT"

if [[ ! -d "$ROOT/.venv" ]]; then
  echo "Missing .venv. Create it first:" >&2
  echo "  python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt" >&2
  exit 1
fi

if tmux has-session -t "$SESSION" 2>/dev/null; then
  echo "tmux session '$SESSION' already running — attaching"
  exec tmux attach -t "$SESSION"
fi

tmux new-session -d -s "$SESSION" -n token -c "$ROOT"
tmux send-keys -t "$SESSION:token" \
  "export AGENT_CONFIG=\"agent.toml\" && $ACTIVATE && uvicorn token_server:app --reload --port 8000" C-m

tmux new-window -t "$SESSION" -n agent -c "$ROOT"
tmux send-keys -t "$SESSION:agent" \
  "$ACTIVATE && python agent.py dev" C-m

tmux new-window -t "$SESSION" -n frontend -c "$ROOT/frontend"
tmux send-keys -t "$SESSION:frontend" \
  "export VITE_APP_TITLE=\"Grok Voice Agent\" VITE_APP_TAGLINE=\"Interactive voice presentations powered by Grok\" && npm run dev" C-m

tmux select-window -t "$SESSION:token"
echo "Started session '$SESSION' (token | agent | frontend)"
echo "Open http://localhost:5173 when the frontend is ready"
exec tmux attach -t "$SESSION"
