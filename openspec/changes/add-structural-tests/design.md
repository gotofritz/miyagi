# Design

## Context

`services/stubs.py` builds Python stubs from the reference with `ast`.
`complete_prompt` asks for brief, stubs, tests and `PROMPT.md`, then checks
the tests pass with the reference and fail with the stubs. See proposal.md
for the why.

## Goals / Non-Goals

**Goals:**

- Tests that are the same on every run, need no model, and pass with the
  reference and fail with the stubs whenever the prompt adds a technique.
- Tests that run offline and fast: they read source, never import it.

**Non-Goals:**

- Proving behaviour. A structural test can be passed by code that names
  the right things and is wrong; the practiser is not trying to fool
  themselves, and the LLM tests are still there for behaviour.
- Other languages.

## Decisions

### The generated file carries its expectations as data

`test_structure.py` is a short fixed checker plus two literals: the
expected signatures (`{"download_site": "(url: str) -> None", ...}`,
methods as `Class.method`) and the required names (`["ThreadPoolExecutor",
"threading.local"]`). Regenerating it is deterministic, and a diff shows
exactly what changed.

### Signatures compare parameters, not formatting

Parameters (names, kinds, annotations, defaults) and the return annotation
are compared as `ast.unparse` of the `arguments` node and the return, so
spacing and comments do not matter.

### "What this prompt adds" is about imported names in function bodies

The names counted are those bound by an import (`threading`,
`ThreadPoolExecutor`) and dotted uses of them (`threading.local`,
`concurrent.futures.ThreadPoolExecutor`), as they appear inside function
and method bodies. Imports themselves do not count: the stubs keep them, so
counting them would pass with the stubs. The required names are this
prompt's reference minus the previous prompt's reference (none for prompt
1 of a step: then every such name counts). A use matches if the practiser's
body uses the name or any dotted name ending in it, so `from concurrent
import futures; futures.ThreadPoolExecutor` passes for `ThreadPoolExecutor`.

### Output check: sorted lines, numbers masked

`--output` runs the reference with the kata's test command environment
(`uv run` with its PEP 723 dependencies) in a scratch folder, once, at
completion time, and stores the normalised output in the test file. The
test runs the practiser's file the same way. Normalising: strip each line,
replace every run of digits (with an optional decimal part) by `#`, sort
the lines. This is opt-in because many scripts print nothing stable (random
data, dates) or need the network, as the concurrency kata does.

### Flags

Python with `pytest`: no flags = brief, stubs, `test_structure.py`,
`PROMPT.md`. `--tests` adds the LLM tests (and alone, does only them).
`test_structure.py` is written whenever the stubs are. `--output` writes
`test_output.py` and can be combined with anything.

## Risks / Trade-offs

- [A prompt that adds no imported name] → `test_structure.py` checks only
  shape and passes with the stubs; the existing "tests check nothing" warning
  says so, and `--tests` or `--output` adds behaviour.
- [False required names] (a helper import used once, like `time` for
  timing) → they are listed in the file, which the author can edit; the
  next run overwrites it, so the guide says to keep edits in a separate test.
