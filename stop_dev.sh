#!/usr/bin/env bash
# Stop token server, LiveKit agent, and Vite frontend started by start-dev.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SESSION="${VOICE_TMUX_SESSION:-voice}"

if ! tmux has-session -t "$SESSION" 2>/dev/null; then
  echo "No tmux session '$SESSION' — nothing to stop"
  exit 0
fi

tmux kill-session -t "$SESSION"
echo "Stopped session '$SESSION' (token | agent | frontend)"
