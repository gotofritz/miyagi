# Proposal

## Why

Stuck on a step, the user's options today are to give up or reveal the whole
reference implementation. A hint from an LLM that sees the prompt, the tests,
the reference and the user's current files can nudge without spoiling, in
real time, while the timer runs.

Builds on `add-kata-orchestrator` (attempts, workspace, hidden references)
and `add-prompt-scaffolding` (the `hint` provider).

## What Changes

- `miyagi hint` (and a button in the web UI) asks the `hint` provider for a
  hint on the active step. Each hint goes a level deeper: a nudge, then the
  approach, then a near-solution, never the reference verbatim.
- An optional question: `miyagi hint "why does my second test fail?"`.
- Hints used are recorded on the attempt and shown in the log.
- If no provider is configured or reachable, miyagi says so in one line and
  the attempt carries on untouched.

## Capabilities

### New Capabilities

- `kata-hints`: asking for hints during an attempt, their levels, what the
  model is shown, recording them, and failing gracefully.

### Modified Capabilities

None. The log shows hint counts as part of this capability; the log's own
requirements are unchanged.

## Impact

- A `services/hints.py`, a CLI command and a web control.
- A migration adding a `hint` table.
- Sends the user's workspace files to the configured `hint` provider, which
  may be a cloud service: documented in the user guide.
