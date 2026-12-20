## MODIFIED Requirements

### Requirement: Prompt contents
A prompt folder SHALL hold `PROMPT.md` (what to do), any starter files, its tests, and a `.reference/` folder with the reference implementation as it stands after that prompt. Only `PROMPT.md` is required. Files left by tools (`__pycache__/`, `.pytest_cache/`, `.DS_Store`, `*.pyc`) SHALL never count as files of the prompt or of its reference, nor be copied to the workspace.

#### Scenario: Prompt without PROMPT.md
- **WHEN** `prompts/02-thread-local/` holds tests but no `PROMPT.md`
- **THEN** `miyagi source-check` reports the prompt and the kata is skipped as invalid

#### Scenario: Tool junk
- **WHEN** `.reference/` holds `pool.py`, `__pycache__/pool.cpython-314.pyc` and `.DS_Store`
- **THEN** the reference is `pool.py` alone, and `prompt complete` writes AST stubs and `test_structure.py` from it
