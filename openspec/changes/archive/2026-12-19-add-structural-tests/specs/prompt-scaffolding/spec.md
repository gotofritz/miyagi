# Spec Delta

## ADDED Requirements

### Requirement: Structural tests for Python
For a Python kata whose test command starts with `pytest` and whose reference files all parse, completion SHALL write `test_structure.py` from the reference's syntax tree, with no request, whenever it writes the stubs. It SHALL check, by reading the practiser's files without importing or running them, that every function, class and method of the reference exists with the same parameters and return annotation.

#### Scenario: Missing function
- **WHEN** the reference defines `download_site(url: str) -> None` and the practiser's file does not
- **THEN** `test_structure.py` fails, naming `download_site`

#### Scenario: Different parameters
- **WHEN** the practiser's file defines `download_site(site)`
- **THEN** `test_structure.py` fails, showing the expected `(url: str) -> None`

### Requirement: What the prompt adds
`test_structure.py` SHALL also check that every imported name used inside a function or method body of this prompt's reference, and not inside one of the previous prompt's reference in the same step, is used inside a function or method body of the practiser's files. A dotted use ending in the name SHALL count.

#### Scenario: Technique used
- **WHEN** prompt 2's reference calls `ThreadPoolExecutor` in a function body, prompt 1's does not, and the practiser's code calls `concurrent.futures.ThreadPoolExecutor`
- **THEN** that check passes

#### Scenario: Stubs alone
- **WHEN** the practiser's file is the stub
- **THEN** `test_structure.py` fails, naming `ThreadPoolExecutor`

### Requirement: Output tests on request
`miyagi prompt complete --output` SHALL run the reference once in a scratch folder, record its output, and write `test_output.py`, which runs the practiser's script the same way and compares the two after stripping each line, masking every number, and sorting the lines. Without `--output` no output test SHALL be written.

#### Scenario: Concurrent order and timings
- **WHEN** the reference prints `Read 10 from a.com` and `Read 12 from b.com` then `Took 1.2 s`, and the practiser's script prints the same lines in another order and `Took 0.9 s`
- **THEN** `test_output.py` passes

## MODIFIED Requirements

### Requirement: Four small requests
Completion SHALL make up to four requests in order, each for one part, so each answer is short enough for a slow local model: a **brief** condensed from the full context, the **stubs**, the **tests**, then the finished **PROMPT.md**. The last three SHALL hold the brief and only what they need. Each part SHALL be saved as soon as it is usable (the brief as `.reference/BRIEF.md`). A Python kata with structural tests SHALL ask for tests only with `--tests`.

#### Scenario: Order
- **WHEN** the user completes a prompt of a kata that is not Python
- **THEN** the provider is asked for the brief, the stubs, the tests and the `PROMPT.md`, in that order

#### Scenario: A part that cannot be used
- **WHEN** the tests answer cannot be used
- **THEN** the system names the tests answer, keeps the brief and stubs already saved, writes no tests or `PROMPT.md`, and exits non-zero

#### Scenario: Python without --tests
- **WHEN** the user completes a prompt of a Python kata with no flags
- **THEN** the provider is asked only for the brief and the `PROMPT.md`, and the prompt folder holds the stubs and `test_structure.py`

### Requirement: Complete only some parts
`--brief`, `--stubs`, `--tests` and `--prompt` SHALL limit a run to those parts, in any combination; with none, all of them run, except the tests of a Python kata with structural tests. A part not asked for SHALL be read from what an earlier run saved; when a part needs one that is not saved, the system SHALL say which flag to run first and ask nothing. Tests SHALL be checked only when the run wrote tests or stubs.

#### Scenario: Only the tests
- **WHEN** the brief and stubs are saved and the user runs `miyagi prompt complete 2 --tests`
- **THEN** only the tests are asked for, from the saved brief and stubs, and then checked

#### Scenario: Missing earlier part
- **WHEN** no brief is saved and the user runs `miyagi prompt complete 2 --prompt`
- **THEN** the system says to run with `--brief` first and calls no provider
