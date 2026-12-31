# Design

## Context

Builds on attempts and the workspace (`add-kata-orchestrator`) and the
provider layer (`add-prompt-scaffolding`). See proposal.md for the why and
`specs/kata-hints/spec.md` for the behaviour.

## Goals / Non-Goals

**Goals:**

- Hints are quick enough to use mid-practice; a local model is a good fit.
- Never blocks or damages practice.

**Non-Goals:**

- Chat or multi-turn conversation beyond the hints already given.
- Hints on parked attempts or outside an attempt.
- Running the tests to diagnose failures (the user pastes output in a
  question if they want).

## Decisions

### Storage

```sql
hint(id INTEGER PK, attempt_id INTEGER REFERENCES attempt ON DELETE CASCADE,
     level INTEGER CHECK (level BETWEEN 1 AND 3), question TEXT NOT NULL DEFAULT '',
     text TEXT, model TEXT, prompt_version INTEGER, asked_at TEXT)
```

A new migration, appended. Abandoning an attempt deletes its hints with it.

### Prompting

One versioned system prompt that states the level rules and forbids quoting
the reference; the reference is sent so the model knows the intended
solution, which gives much better hints than prompt and tests alone. A cheap
guard: if the answer contains a run of 3 or more consecutive lines identical
to the reference, it is replaced with a request for a level-3 hint without
code, once, then refused.

### Workspace files

Text files only (decoded as UTF-8, binary skipped), `.git` and common build
folders skipped, 200 KB cap with the largest files dropped first and named in
a note to the model.

### Reveal versus hint

`reveal` (core) stays the way to see the reference. A level-3 hint is
deliberately short of it; the log records both, so the user can tell a run
done with help from one done alone.

### Web

The active-attempt panel gets a Hint button posting to the same service via
htmx; the hint is appended under the prompt; failures render the same
one-line message.

## Risks / Trade-offs

- [Workspace files go to a cloud provider] → the user chooses the provider
  per job; the user guide says what is sent.
- [Model leaks the solution anyway] → the guard catches verbatim copies only;
  accepted, the user is trusted.
- [Slow local models] → 20 s timeout, clear message.

## Migration Plan

One appended migration adding `hint`; no data changes.
