# Voice Agent

Real-time voice presentations powered by **Grok Voice** (xAI) and **LiveKit**. The agent speaks from slide decks you author as folders of images and markdown, pushes visuals to a read-only web UI, and supports three focused use cases out of the box.

## Use cases

### 1. Learning — voice-delivered lessons

Prepare material as a **slide deck** (see `examples/learning/voice-agent-intro/`), then let the voice agent teach it conversationally. The learner talks; the agent shows slides and speaks from presenter notes.

```bash
./start-dev.sh
# or manually: python agent.py dev --config agent.toml
```

Each lesson is a folder with `index.md` (title + default sequence) and numbered slide folders (`01-slide-welcome/`, etc.). Each slide has:

- `slide-image-<slug>.png` — what appears on screen
- `presenter-notes-<slug>.md` — what the agent says
- `slide-meta-<slug>.md` — navigation (`recommended_next`, optional branches)

The agent can also generate ad-hoc visuals during a session via `create_slide` (xAI Grok Imagine).

### 2. AI co-host — recording video with a human presenter

For recorded walkthroughs, the agent alternates scripted narration with live human demos. Presenter notes use `## AI Co-host` and `## Human Presenter` sections for turn-taking. Open **Presenter View** for human cues while recording.

```bash
./start-dev-cohost.sh
# example deck: examples/cohost/demo-recording/
```

Brief example: two slides — AI opens and frames, human opens a local file as the demo, AI wraps.

### 3. Human-in-the-loop — Hermes Agent Kanban

When a multi-agent workflow hits a blocked **human-action** card on a Hermes Kanban board, the voice agent facilitates that step: loads card context, shows markdown on screen, appends to workspace files, records comments, and unblocks only after explicit human confirmation.

```bash
./start-kanban-ops.sh
```

Requires the [Hermes](https://github.com/) CLI (`hermes kanban …`) and a configured board. Set `KANBAN_OPS_BOARD` and `KANBAN_OPS_WORKSPACE_ROOT` in `.env`. Hermes workers can trigger a voice session via the webhook at `/webhooks/kanban-human-gate` — see `integrations/hermes/voice-kanban-human-gate/`.

## Architecture

```
frontend/          React + Vite + LiveKit Agents UI
token_server.py    FastAPI token endpoint + static lesson/workspace hosting
agent.py           LiveKit Python agent (function-calling tools)
lessons_repo.py    Slide-deck discovery, slide-meta parsing, presenter notes
examples/          Minimal learning, co-host, and Kanban workspace collateral
```

## Prerequisites

- Python 3.12+
- Node.js 18+
- [LiveKit Cloud](https://livekit.io/) project (or self-hosted)
- xAI API key with access to Grok Voice

Optional for Kanban ops mode: Hermes CLI and a Kanban board.

## Setup

```bash
cp .env.example .env
# fill in LIVEKIT_* and XAI_API_KEY

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cd frontend && npm install && cd ..
```

## Configuration

Agent behavior is driven by TOML configs at the project root:

| Config | Mode | `lessons_dir` |
|--------|------|---------------|
| `agent.toml` | Learning (default) | `examples/learning` |
| `agent-cohost.toml` | AI co-host | `examples/cohost` |
| `agent-kanban-ops.toml` | Kanban human gate | (unused) |

Override with `--config path/to/agent.toml` or `AGENT_CONFIG` env var.

## Running

Three terminals (or use the `start-*.sh` tmux helpers):

**Terminal 1 — token server (port 8000)**

```bash
source .venv/bin/activate
uvicorn token_server:app --reload --port 8000
```

**Terminal 2 — agent**

```bash
source .venv/bin/activate
python agent.py dev
# python agent.py dev --config agent-cohost.toml
# python agent.py dev --config agent-kanban-ops.toml
```

**Terminal 3 — frontend (port 5173)**

```bash
cd frontend && npm run dev
```

Open http://localhost:5173 and click **Start Session**.

## Authoring slide decks

```
examples/learning/my-topic/
  index.md
  01-slide-intro/
    slide-image-intro.png
    presenter-notes-intro.md
    slide-meta-intro.md
  02-slide-main/
    ...
```

`index.md` must include a **Default sequence** section listing slide folders in teaching order. Lesson folder names are slugs only (`my-topic`); slide folders keep numeric prefixes (`01-slide-intro/`).

## Tools (learning / co-host modes)

| Tool | Purpose |
|------|---------|
| `select_lesson` | Load a lesson and show the first slide |
| `show_slide` | Show a slide by folder path; returns presenter notes |
| `show_next_slide` | Advance via `recommended_next` or default sequence |
| `get_slide_branches` | List optional branch topics from slide-meta |
| `read_lesson_content` | Load all presenter notes for Q&A |
| `create_slide` | Generate an ad-hoc image via Grok Imagine |

## Tests

```bash
source .venv/bin/activate
pytest
```

## License

MIT — see [LICENSE](LICENSE).