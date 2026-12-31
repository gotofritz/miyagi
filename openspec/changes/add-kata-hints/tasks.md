# Tasks

## 1. Storage

- [ ] 1.1 Append a migration adding the `hint` table; verify in `tests/test_store.py` that it applies to an existing database and cascades with its attempt

## 2. Hint service

- [ ] 2.1 Collect the context (prompt, tests, reference, workspace text files with the 200 KB cap, earlier hints, question); verify the "What the model sees" scenario in `tests/services/test_hints.py`
- [ ] 2.2 Ask the provider with level progression and `--level`, record the hint, and apply the verbatim-reference guard; verify the "Ask for a hint", "Levels" and "Hints are recorded" scenarios with the FakeProvider
- [ ] 2.3 Map every provider failure to the one-line message with nothing recorded; verify the "Fails gracefully" scenarios

## 3. Interfaces

- [ ] 3.1 Add `miyagi hint` and `--history` to the CLI and hint counts to the log output; verify through `tests/test_cli.py` and document hints, and what they send, in `docs/user-guide.md`
- [ ] 3.2 Add the Hint button to the web UI's active attempt; verify success and failure with `TestClient` in `tests/web/test_hints.py`

## 4. Integration

- [ ] 4.1 In a temporary instance, start a step, take two hints (FakeProvider), finish, and check the log; then repeat with the provider unreachable; verify `make qa` passes
