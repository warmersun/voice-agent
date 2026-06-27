---
name: voice-kanban-human-gate
description: >-
  Hand a Kanban card to the human via the voice app: run request_voice_session.py,
  then block the card. The human-in-the-loop facilitator talks to the human and
  unblocks the card when the step is done. Use when this task needs human judgment, approval, or answers
  you cannot provide yourself.
version: 1.2.0
author: Hermes Kanban Ops
license: MIT
platforms: [linux, macos]
required_environment_variables:
  - name: INBOUND_WEBHOOK_SECRET
    prompt: Voice app inbound webhook secret
    help: See README.md in this skill folder.
    required_for: signing kanban-human-gate callbacks
  - name: VOICE_APP_BASE_URL
    prompt: Voice app base URL
    help: See README.md in this skill folder.
    required_for: webhook callback URL
  - name: VOICE_OPS_ROOM_NAME
    prompt: LiveKit room for Kanban ops voice session
    help: See README.md in this skill folder.
    required_for: targeting the human's active voice session (optional)
  - name: VOICE_REPO
    prompt: Path to the voice app repository
    help: See README.md in this skill folder.
    required_for: syncing room name with a running voice stack (optional)
metadata:
  hermes:
    tags: [kanban, voice, human-gate, ops, webhook]
    category: operations
---

# Voice Kanban Human Gate

## What this skill does

You are working a **Kanban card** that needs input only a **human** can give —
for example approval, a judgment call, missing facts, or relationship context.

A **human is already in a voice session** in the voice app (separate from you).
This skill tells that voice app which card to discuss. The **human-in-the-loop
facilitator** there will read the card, talk the human through the step, update
files if needed, and **unblock the Kanban card** when the human confirms.

**Your job:** notify the voice app, **block this card**, and **stop**. You do
not wait for the conversation. You do not unblock the card yourself.

## When to use

Use this skill when:

- The card (or your instructions) say the human must decide, approve, or supply
  something you must not invent.
- You have written enough context on the card for the human-in-the-loop facilitator to
  guide the human — see handoff fields below.
- The human is expected to be at the voice app already.

Do **not** use this skill if you can finish the card without the human, or if
you plan to unblock the card yourself after they answer you in text.

## Before you run the script

Make sure the **card body** includes (add them if missing):

- `human_step` — plain-language name of this step
- `action_required` — what you need from the human
- `accepted_response` — what “done” looks like
- `files_to_review_or_edit` — paths the facilitator should read
- `constraints` — rules the human must follow
- `after_unblock` — what happens on the board after this card clears

Use the **board slug** and **task id** of the card you are working on (from your
Kanban context — do not ask the human for the task id).

## Procedure

**1. Run the script** (replace placeholders with this card’s values):

```bash
python3 SKILL_DIR/scripts/request_voice_session.py \
  --board <board> \
  --task-id <task_id> \
  --summary "<One short paragraph: what the human must decide or provide, and any critical context.>"
```

Optional: `--requester "<your profile or role name>"`.

**2. Check the result.**

- Exit code **0** and JSON with `"status": "ok"` → continue to step 3.
- Anything else → add a **comment** on the card with the error output. **Do not
  block.** Stop or retry once after fixing env (see README.md).

**3. Block the card** (required after a successful script run):

```bash
hermes kanban --board <board> block <task_id> --reason awaiting_voice_human_gate
hermes kanban --board <board> comment <task_id> \
  "Handed off to voice app for human input. Card blocked until facilitator unblocks."
```

**4. Stop working this card.** Do not run more tools on it. Do not unblock it.

Hermes will dispatch again after the facilitator unblocks the card.

## Rules

- **Block only after** the script succeeds. Blocking first leaves the card stuck
  with no voice prompt.
- **Always block** after the script succeeds. Otherwise another worker may run
  the same card while the human is on a voice call.
- **Never unblock** this card. Only the human-in-the-loop facilitator may unblock,
  after explicit human confirmation in voice.
- **Do not wait** for the voice session to finish. Blocking is how you hand off.

## If something goes wrong

| Problem | What to do |
|---------|------------|
| Script fails with secret / URL errors | Comment on the card; check README.md env setup |
| Script OK but human hears nothing | Human may not be in the voice session; comment and leave card unblocked |
| Human finished in voice but card still blocked | Facilitator unblocks; you do not |

Environment and installation: [README.md](README.md) (for operators, not part
of your card workflow).
