## Why

Running a reference (a multiprocessing one, say) leaves `__pycache__/*.pyc` in `.reference/`, and macOS leaves `.DS_Store`. `prompt complete` took these for part of the reference solution: the AST stubs and `test_structure.py` were skipped, and every later run failed with "no stubs yet" (#19).

## What Changes

- Tool junk (`__pycache__`, `.pytest_cache`, `.DS_Store`, `*.pyc`) in a prompt folder or its `.reference/` is never a file of the prompt or of its reference, and is never copied to a workspace
- `prompt complete --output` checks for stubs like any other run

## Capabilities

### New Capabilities

### Modified Capabilities

- `kata-catalogue`: Prompt contents ignores tool junk

## Impact

`instance.py` (`NOT_COPIED`, `Prompt.reference_files`), `services/scaffold.py`.
