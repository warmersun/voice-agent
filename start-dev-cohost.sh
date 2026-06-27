#!/usr/bin/env bash
# Start token server, LiveKit agent (AI co-host), and Vite frontend in a tmux session.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SESSION="${VOICE_TMUX_SESSION:-voice-cohost}"
CONFIG="${AGENT_CONFIG:-agent-cohost.toml}"
ACTIVATE="source \"$ROOT/.venv/bin/activate\""

cd "$ROOT"

if [[ ! -d "$ROOT/.venv" ]]; then
  echo "Missing .venv. Create it first:" >&2
  echo "  python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt" >&2
  exit 1
fi

if [[ ! -f "$ROOT/$CONFIG" ]]; then
  echo "Missing config file: $ROOT/$CONFIG" >&2
  exit 1
fi

if tmux has-session -t "$SESSION" 2>/dev/null; then
  echo "tmux session '$SESSION' already running — attaching"
  exec tmux attach -t "$SESSION"
fi

export AGENT_CONFIG="$CONFIG"

tmux new-session -d -s "$SESSION" -n token -c "$ROOT"
tmux send-keys -t "$SESSION:token" \
  "export AGENT_CONFIG=\"$CONFIG\" && $ACTIVATE && uvicorn token_server:app --reload --port 8000" C-m

tmux new-window -t "$SESSION" -n agent -c "$ROOT"
tmux send-keys -t "$SESSION:agent" \
  "$ACTIVATE && python agent.py dev --config \"$CONFIG\"" C-m

tmux new-window -t "$SESSION" -n frontend -c "$ROOT/frontend"
tmux send-keys -t "$SESSION:frontend" \
  "export VITE_APP_TITLE=\"AI Co-host\" VITE_APP_TAGLINE=\"Real-time voice co-host powered by Grok\" && npm run dev" C-m

tmux select-window -t "$SESSION:token"
echo "Started session '$SESSION' (token | agent | frontend) with config $CONFIG"
echo "Open http://localhost:5173 when the frontend is ready"
exec tmux attach -t "$SESSION"
