# prompt-scaffolding Specification

## Purpose

Helps the author build a kata prompt by prompt: miyagi makes the folders and
placeholders, the author writes the reference solution and rough notes, and
an LLM turns those into tests, stubs and a finished prompt that miyagi checks
against the solution.

## Requirements

### Requirement: Add a prompt
`miyagi prompt add <kata> <step> <slug>` SHALL create `prompts/NN-<slug>/` in the step, after its last prompt or at `--at <position>` (renumbering the others). Run inside a step folder, `<kata>` and `<step>` MAY be left out. The slug SHALL follow the naming rules of `kata-catalogue`.

#### Scenario: From inside the step
- **WHEN** the user runs `miyagi prompt add workers` inside `katas/python/concurrency/steps/01-threads/`
- **THEN** the prompt is added to that step

#### Scenario: A step with no prompts
- **WHEN** the user adds a prompt `parse` to the empty step `01-start` that `miyagi new` made
- **THEN** `prompts/01-parse/` is its first prompt and `prompts/.gitkeep` is removed

### Requirement: One prompt, one set of files
Every new prompt SHALL get its own placeholders: a `PROMPT.md` with a heading and an empty bullet list, an implementation file for the practiser named after the prompt's slug and the kata's language, and a reference file of the same name in `.reference/`, each with a placeholder comment. Nothing SHALL be carried over from earlier prompts; a prompt that builds on earlier code leaves the author to copy it in by hand.

#### Scenario: Python
- **WHEN** the user runs `miyagi prompt add python/concurrency 1 thread-local`
- **THEN** `steps/01-threads/prompts/02-thread-local/` holds `PROMPT.md`, `thread_local.py` and `.reference/thread_local.py`

#### Scenario: A language miyagi does not know
- **WHEN** the kata's language is `cobol` and the slug is `pool`
- **THEN** the placeholders are `pool.txt` and `.reference/pool.txt`

### Requirement: Python references run with uv
A new Python reference file SHALL start with inline script metadata (PEP 723) listing no dependencies, so the author can run it with `uv run` without a `pyproject.toml`.

#### Scenario: Run the reference
- **WHEN** the user adds prompt `thread-local` to a Python kata
- **THEN** `.reference/thread_local.py` starts with a `# /// script` block holding `dependencies = []`

### Requirement: Python dependencies reach the tests
For a Python kata whose test command starts with `pytest`, wherever miyagi runs or shows the test command (`source-verify`, the checks of `prompt complete`, `start`, `advance` and `test`), it SHALL run it as `uv run --with pytest --with <dependency> … <test command>`, with the dependencies of the PEP 723 blocks in the reference files of this prompt and every earlier one. Without such dependencies, or with any other test command, the command SHALL be used as written.

#### Scenario: A reference that needs httpx
- **WHEN** a Python prompt's reference starts with a PEP 723 block listing `httpx`, and the kata's test command is `pytest`
- **THEN** its tests run as `uv run --with pytest --with httpx pytest`

#### Scenario: A test command of the author's own
- **WHEN** the kata's test command is `uv run pytest`
- **THEN** it is used as written

### Requirement: Complete a prompt
`miyagi prompt complete <kata> <step> <prompt>` (or `<prompt>` alone inside a step folder) SHALL ask the `complete` provider for test files, a finished `PROMPT.md` and an implementation file derived from each reference file, and SHALL save the rough notes as `.reference/NOTES.md` (once; a later run reads its notes from there), write the returned files into the prompt folder, overwriting files of the same name, and report what it wrote. It SHALL never write outside the prompt folder.

#### Scenario: Complete
- **WHEN** prompt 2 holds a written reference solution and a rough `PROMPT.md` of bullet points, and the user runs `miyagi prompt complete 2` inside the step
- **THEN** the prompt folder holds new tests, a finished `PROMPT.md` and an implementation file, `.reference/NOTES.md` holds the bullet points, and the system lists the files it wrote

#### Scenario: Run again
- **WHEN** the user runs `miyagi prompt complete 2` a second time
- **THEN** the provider gets the notes from `.reference/NOTES.md`, not the finished `PROMPT.md`

#### Scenario: Placeholders left
- **WHEN** the prompt's reference solution or its `PROMPT.md` is still the placeholder
- **THEN** the system says which, calls no provider, and changes nothing

### Requirement: Implementation files
An implementation file SHALL have the same path as its reference file and keep its structure: every function, class and method the reference defines, with the same signature, a body that does nothing (`pass` in Python), and a comment or docstring saying what it is meant to achieve, without saying how.

#### Scenario: Stubs from the reference
- **WHEN** `.reference/pool.py` defines `fetch(url: str) -> bytes` and `fetch_all(urls: list[str]) -> list[bytes]`
- **THEN** `pool.py` defines both with the same signatures, a `pass` body each, and no line of their implementation

### Requirement: Python stubs without an LLM
When the kata's language is Python and every reference file is Python that parses, the system SHALL build the stubs itself from the syntax tree, with no stubs request: each function, class and method keeps its decorators, signature and docstring, and its body becomes `pass`; imports, module-level variables and a leading PEP 723 block SHALL stay, and everything else SHALL go. Otherwise the stubs request SHALL be made.

#### Scenario: Python reference
- **WHEN** a Python prompt's reference defines `def f(x: int) -> int` with a docstring
- **THEN** the provider is asked only for the brief, the tests and the `PROMPT.md`, and the stub holds `f` with its signature, its docstring and `pass`

#### Scenario: Reference that does not parse
- **WHEN** a Python prompt's reference has a syntax error
- **THEN** the stubs request is made as for any other language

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

### Requirement: Verbose completion
`miyagi prompt complete --verbose` SHALL print to stderr, for each request, which part it asks for and how big it is, then the provider's reply exactly as received, with its status and how long it took.

#### Scenario: A reply that cannot be read
- **WHEN** the user runs `miyagi prompt complete 2 --verbose` and the server answers with something that is not a chat completion
- **THEN** the server's reply is printed in full before the error

### Requirement: What the provider sees
The brief request SHALL hold the kata's title, language and test command, the step's starter files, every earlier prompt's `PROMPT.md`, files and references, and this prompt's notes and reference. Later requests SHALL hold the brief plus: for stubs, the reference; for tests, the test command, reference and stubs; for `PROMPT.md`, the notes, stubs and tests, never the reference. No request SHALL hold anything from `work/` or the practice history.

#### Scenario: Earlier prompts as context
- **WHEN** the user completes prompt 2 of a step
- **THEN** the brief request holds prompt 1's `PROMPT.md`, tests and reference, and prompt 2's notes and reference, and the later requests hold none of prompt 1

### Requirement: Completed prompts are checked
After writing, the system SHALL verify the prompt as `miyagi source-verify` does, and SHALL also run its tests with the prompt's implementation files instead of its reference (earlier prompts' references in place). It SHALL report a failure with the test output, and SHALL warn when the tests pass without the reference, since they then check nothing new. Nothing SHALL be asked again: a slow local model would double the wait.

#### Scenario: Tests pass only with the solution
- **WHEN** the returned tests pass with the reference and fail with the implementation files
- **THEN** the system reports the prompt as complete

#### Scenario: Tests that check nothing
- **WHEN** the returned tests also pass with the implementation files
- **THEN** the system keeps the files and warns that the tests do not need the solution

#### Scenario: Tests that fail
- **WHEN** the returned tests fail with the reference
- **THEN** the system keeps the files, shows the test output, and exits non-zero

### Requirement: Verify references
`miyagi source-verify <kata>` SHALL, for each prompt of each step in order, copy the starter files, the tests and the reference implementation of that and earlier prompts into a scratch folder, run the kata's test command there with a timeout, and report pass or fail per prompt as `step <n> <step>/<prompt>`. A prompt without a reference SHALL fail. It SHALL never touch the workspace or the history.

#### Scenario: All pass
- **WHEN** every prompt's reference passes its tests
- **THEN** the system reports each as passing and exits 0

#### Scenario: A prompt fails
- **WHEN** the reference of prompt `local` in step 1, `threads`, fails its tests
- **THEN** the system reports `step 1 threads/local` as failing with the test output and exits non-zero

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
