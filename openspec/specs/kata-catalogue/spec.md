# kata-catalogue Specification

## Purpose

Defines an instance: a folder, usually its own git repository, holding kata
definitions as plain files, a practice workspace and the practice history,
and lets the user create, find, change and remove katas and their steps.

## Requirements

### Requirement: Instance
An instance SHALL be a folder holding `katas/` (definitions), `work/` (practice workspaces) and `.miyagi/` (the practice database). `miyagi init` SHALL create them and a `.gitignore` that ignores `work/`, and SHALL refuse a folder that is already an instance.

#### Scenario: Init
- **WHEN** the user runs `miyagi init` in an empty folder `my-katas`
- **THEN** `my-katas/katas/`, `my-katas/work/`, `my-katas/.miyagi/miyagi.db` and a `.gitignore` listing `work/` exist

#### Scenario: Already an instance
- **WHEN** the user runs `miyagi init` in an instance
- **THEN** the system refuses and changes nothing

### Requirement: Finding the instance
The instance SHALL be, in order: the `--root` option, the `MIYAGI_ROOT` environment variable, or the nearest folder at or above the current one that holds `.miyagi/`. With none, every command but `init` SHALL fail and suggest `miyagi init`.

#### Scenario: From a subfolder
- **WHEN** the user runs `miyagi list` inside `my-katas/work/python/fizzbuzz/`
- **THEN** the system uses `my-katas` as the instance

#### Scenario: No instance
- **WHEN** the user runs `miyagi list` outside any instance with no `--root` or `MIYAGI_ROOT`
- **THEN** the system says there is no instance, suggests `miyagi init`, and exits with a non-zero status

### Requirement: Kata definition
A kata SHALL be the folder `katas/<skillset>/<kata>/` holding `kata.toml` (stable id, title, description, language, test command) and one or more steps in `steps/<NN>-<slug>/`, taken in the order of `NN`. A kata SHALL be addressed as `<skillset>/<kata>`. The files are the source of truth: the user may edit them by hand.

#### Scenario: Hand edit
- **WHEN** the user changes the title in `kata.toml` with an editor
- **THEN** `miyagi show` shows the new title

#### Scenario: Step order
- **WHEN** a kata has `steps/01-parse/` and `steps/02-evaluate/`
- **THEN** `01-parse` is its first step and `02-evaluate` its second

### Requirement: Step contents
A step SHALL be one sitting of practice, meant to take about 20–30 minutes, made of prompts in order; a kata that fits in one sitting SHALL have a single step. Its prompts SHALL be folders `prompts/<NN>-<slug>/`, taken in the order of `NN`. Other files in the step SHALL be starter files for the whole step. A step with no prompt folders SHALL be valid, with no prompts yet.

#### Scenario: Minimal step
- **WHEN** a step holds only `prompts/01-parse/PROMPT.md`
- **THEN** the kata is valid and the step can be practised as a step with one prompt

#### Scenario: Step with prompts
- **WHEN** `steps/01-threads/` holds `prompts/01-pool/PROMPT.md` and `prompts/02-thread-local/PROMPT.md`
- **THEN** step 1 has two prompts, `pool` then `thread-local`

#### Scenario: Both forms
- **WHEN** a step folder holds a `PROMPT.md` of its own, outside `prompts/`
- **THEN** `miyagi source-check` reports the step, saying the file belongs in `prompts/NN-<slug>/`, and the kata is skipped as invalid

#### Scenario: Step without prompts
- **WHEN** `steps/02-evaluate/` is empty, or holds an empty `prompts/`
- **THEN** the kata is valid, and `show` and the web UI say step 2 has no prompts yet

### Requirement: Names
Skillset, kata, step and prompt slug names SHALL be lower-case kebab-case (`[a-z0-9]+(-[a-z0-9]+)*`). When the user creates or moves something, the system SHALL slugify the name given: accents dropped, lower case, every run of other characters one hyphen, trimmed. A name with nothing left SHALL be refused with the naming rule, writing nothing. Existing katas and hand-made folders SHALL already follow the rule.

#### Scenario: Loose name
- **WHEN** the user creates kata `Real Python/Fizz Buzz`
- **THEN** the kata is created as `real-python/fizz-buzz`

#### Scenario: Loose prompt name
- **WHEN** the user runs `miyagi prompt add real-python/concurrency 1 Non-concurrent`
- **THEN** the prompt is created as `non-concurrent`

#### Scenario: Invalid name
- **WHEN** the user creates kata `python/!!!`
- **THEN** the system refuses, writes nothing, and explains the naming rule

#### Scenario: Invalid prompt folder
- **WHEN** a step holds `prompts/Pool/`
- **THEN** `miyagi source-check` reports it with the naming rule

### Requirement: Create a kata
`miyagi new <skillset>/<kata>` SHALL write `kata.toml` with a new id, the given title (default: the kata name), description, language and test command, and a first step `01-start` with no prompts: an empty `prompts/` holding only a `.gitkeep`, so git keeps it. It SHALL refuse an address that is taken.

#### Scenario: Create
- **WHEN** the user runs `miyagi new python/fizzbuzz --language python --test-command "pytest" --description "Classic warm-up"`
- **THEN** `katas/python/fizzbuzz/kata.toml` exists with those values, and `katas/python/fizzbuzz/steps/01-start/` holds only `prompts/.gitkeep`

#### Scenario: Address taken
- **WHEN** the user creates a kata whose folder already exists
- **THEN** the system refuses and changes nothing

### Requirement: Manage steps
The system SHALL add a step with no prompts yet, holding only `prompts/.gitkeep`, at the end or at a given position, remove a step, and move a step to another position, renumbering step folders so their numbers stay contiguous. A kata SHALL keep at least one step. Steps can also be added by hand as folders.

#### Scenario: Add a step
- **WHEN** the user runs `miyagi step add python/fizzbuzz evaluate`
- **THEN** `steps/02-evaluate/` exists and holds only `prompts/.gitkeep`

#### Scenario: Move a step
- **WHEN** the user moves step 3 of 3 to position 1
- **THEN** it becomes `01-…` and the other two are renumbered `02-…` and `03-…` in their old order

#### Scenario: Last step
- **WHEN** the user removes the only step of a kata
- **THEN** the system refuses

### Requirement: Check definitions
`miyagi source-check` SHALL report every kata whose definition is invalid (unreadable or incomplete `kata.toml`, no steps, a prompt folder without `PROMPT.md`, a `PROMPT.md` outside `prompts/`, a duplicate id, a bad name) with the file at fault, and exit non-zero if any. Other commands SHALL skip an invalid kata with a warning rather than fail.

#### Scenario: Invalid kata
- **WHEN** a step folder holds a `PROMPT.md` outside `prompts/`
- **THEN** `miyagi source-check` names that folder and exits with a non-zero status, and `miyagi list` warns that it skips the kata and lists the others

### Requirement: List and show katas
`miyagi list` SHALL show katas grouped by skillset with title, step count, practice summary and schedule, filterable by skillset. `miyagi show` SHALL add the description, language, test command, steps with their prompts in order, and where a run in progress stands.

#### Scenario: Show
- **WHEN** the user runs `miyagi show python/fizzbuzz`
- **THEN** the system shows its details and its steps in order, without any reference implementation

#### Scenario: Show prompts
- **WHEN** the user runs `miyagi show python/concurrency` for a kata whose single step has three prompts
- **THEN** the step is listed with its three prompts in order, each with its files

### Requirement: Reference implementations stay hidden
The system SHALL never show, print or copy a `.reference/` folder except through `miyagi reveal`, and as input to `miyagi source-verify` and `miyagi prompt complete`. `reveal` shows the reference of the active attempt's current prompt and records on the attempt that it was revealed.

#### Scenario: Reveal
- **WHEN** an attempt is active at prompt 2 of its step and the user runs `miyagi reveal`
- **THEN** the system prints prompt 2's reference files and the attempt is marked as revealed

#### Scenario: Nothing to reveal
- **WHEN** the active prompt has no `.reference/`
- **THEN** the system says so and marks nothing

### Requirement: Move or rename a kata
`miyagi mv` SHALL move a kata's definition folder and workspace to a new address, in the same or another skillset; its history SHALL follow it by id, also when the folder is moved by hand.

#### Scenario: Move
- **WHEN** the user runs `miyagi mv python/fizzbuzz rust/fizzbuzz`
- **THEN** the folder is `katas/rust/fizzbuzz/` and `miyagi show rust/fizzbuzz` shows the same history

#### Scenario: Target taken
- **WHEN** the target address already exists
- **THEN** the system refuses and moves nothing

### Requirement: Delete a kata
`miyagi rm` SHALL delete a kata's definition folder and workspace after the user confirms (`--yes` skips it). Its practice history SHALL be kept, under its id and last address.

#### Scenario: Delete
- **WHEN** the user runs `miyagi rm python/fizzbuzz` and confirms
- **THEN** the kata is no longer listed and `miyagi log` still shows its runs marked as belonging to the deleted `python/fizzbuzz`

#### Scenario: Declined
- **WHEN** the user answers no to the confirmation
- **THEN** nothing is deleted

### Requirement: Prompt contents
A prompt folder SHALL hold `PROMPT.md` (what to do), any starter files, its tests, and a `.reference/` folder with the reference implementation as it stands after that prompt. Only `PROMPT.md` is required. Files left by tools (`__pycache__/`, `.pytest_cache/`, `.DS_Store`, `*.pyc`) SHALL never count as files of the prompt or of its reference, nor be copied to the workspace.

#### Scenario: Prompt without PROMPT.md
- **WHEN** `prompts/02-thread-local/` holds tests but no `PROMPT.md`
- **THEN** `miyagi source-check` reports the prompt and the kata is skipped as invalid

#### Scenario: Tool junk
- **WHEN** `.reference/` holds `pool.py`, `__pycache__/pool.cpython-314.pyc` and `.DS_Store`
- **THEN** the reference is `pool.py` alone, and `prompt complete` writes AST stubs and `test_structure.py` from it

### Requirement: Keeping empty steps in git
A step with no prompts made by miyagi SHALL hold `prompts/.gitkeep`. A `.gitkeep` SHALL never count as a file of a step or prompt, nor be copied to the workspace or a `source-verify` scratch folder.

#### Scenario: Ignored
- **WHEN** a step's `prompts/` and its prompt folder hold a `.gitkeep` and the user starts it
- **THEN** `show` lists no `.gitkeep` and the workspace has none
