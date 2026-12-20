# Tasks

## 1. Structural analysis

- [x] 1.1 Signatures of every function, class and method of a Python source, as text; verify in `tests/services/test_stubs.py` (or a new `test_structure.py`)
- [x] 1.2 Imported names used in function bodies, with dotted uses, and the difference from the previous prompt's reference
- [x] 1.3 The generated `test_structure.py`: run it with pytest against a reference (passes), a stub (fails, naming the technique), and code with a wrong signature; tag "Structural tests for Python" and "What the prompt adds"

## 2. Completion

- [x] 2.1 Write `test_structure.py` whenever the stubs are written, for Python with `pytest`; LLM tests only with `--tests`; tag the modified "Four small requests" and "Complete only some parts" scenarios
- [x] 2.2 `--output`: run the reference in a scratch folder, normalise, write `test_output.py`; tag "Output tests on request"
- [x] 2.3 The existing checks run the new files with the reference and with the stubs

## 3. Docs and archive

- [x] 3.1 User guide: what the generated tests check, `--tests`, `--output`, and keeping hand edits out of `test_structure.py`
- [x] 3.2 `make qa` passes; archive the change in the same PR
