#!/usr/bin/env bash
# Start token server, LiveKit agent (Kanban ops), and Vite frontend in tmux.
# Writes .kanban-ops-session.env with the stable room name from agent-kanban-ops.toml.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SESSION="${VOICE_TMUX_SESSION:-voice-kanban-ops}"
CONFIG="${AGENT_CONFIG:-agent-kanban-ops.toml}"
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

export AGENT_CONFIG="$CONFIG"
export VOICE_REPO="$ROOT"
ROOM="$("$ROOT/.venv/bin/python" -c "
from kanban_ops_config import write_session_env, resolve_voice_ops_room_name
write_session_env()
print(resolve_voice_ops_room_name())
")"
export VOICE_OPS_ROOM_NAME="$ROOM"

if tmux has-session -t "$SESSION" 2>/dev/null; then
  echo "tmux session '$SESSION' already running — attaching"
  echo "Room: $ROOM"
  echo "Open http://localhost:5173 when the frontend is ready"
  exec tmux attach -t "$SESSION"
fi

tmux new-session -d -s "$SESSION" -n token -c "$ROOT"
tmux send-keys -t "$SESSION:token" \
  "export AGENT_CONFIG=\"$CONFIG\" VOICE_REPO=\"$ROOT\" VOICE_OPS_ROOM_NAME=\"$ROOM\" && $ACTIVATE && uvicorn token_server:app --reload --port 8000" C-m

tmux new-window -t "$SESSION" -n agent -c "$ROOT"
tmux send-keys -t "$SESSION:agent" \
  "export AGENT_CONFIG=\"$CONFIG\" VOICE_REPO=\"$ROOT\" VOICE_OPS_ROOM_NAME=\"$ROOM\" && $ACTIVATE && python agent.py dev --config \"$CONFIG\"" C-m

tmux new-window -t "$SESSION" -n frontend -c "$ROOT/frontend"
tmux send-keys -t "$SESSION:frontend" \
  "export VITE_APP_TITLE=\"Kanban Ops Facilitator\" VITE_APP_TAGLINE=\"Voice-guided workflow for blocked Kanban cards\" VITE_ENABLE_PRESENTER_VIEW=false VITE_FIXED_ROOM_NAME=\"$ROOM\" && npm run dev" C-m

tmux select-window -t "$SESSION:token"
echo "Started session '$SESSION' (token | agent | frontend)"
echo "Config: $CONFIG"
echo "Room: $ROOM"
echo "Session env: $ROOT/.kanban-ops-session.env"
echo "VOICE_REPO: $ROOT (set this in Hermes when using a copied skill)"
echo "Open http://localhost:5173 when the frontend is ready"
exec tmux attach -t "$SESSION"
