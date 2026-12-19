# Proposal

## Why

Tests written by a local model are the weak part of `prompt complete`: the
same prompt gives different tests each run, some fail against the reference,
some check nothing. For a Python kata miyagi already parses the reference to
build the stubs; the same parse can give tests that come out the same every
time, with no LLM, and that check what a kata cares about most: did the
practiser write the functions the prompt asks for, and use the technique it
is about.

## What Changes

- For a Python kata whose test command starts with `pytest`, `prompt complete`
  writes `test_structure.py` from the reference's syntax tree, with no LLM:
  - **shape**: every function, class and method of the reference exists in
    the practiser's file, with the same parameters;
  - **what this prompt adds**: every imported name the reference's function
    bodies use that the previous prompt's reference did not (for example
    `ThreadPoolExecutor` or `threading.local`) is used in a function body of
    the practiser's file.
  It reads the practiser's files without importing or running them.
- For such a kata the LLM tests become optional: they are asked for only with
  `--tests`, and are written next to `test_structure.py`. A run with no flags
  asks the model only for the brief and `PROMPT.md`.
- `--output` adds `test_output.py`: it runs the reference script, records what
  it prints, and checks that the practiser's script prints the same, with the
  lines sorted and every number masked (so the order of concurrent work and
  timings do not matter). Off unless asked for, per prompt.
- Other languages are unchanged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `prompt-scaffolding`: structural and output tests for Python, and the LLM
  tests made optional there.

## Impact

- `services/stubs.py` (or a sibling) gains the structural analysis;
  `services/scaffold.py` writes the two test files; a `--output` flag on
  `prompt complete`.
- The written tests need only pytest and the standard library.
- User guide: the "Write prompts with an LLM" section.
