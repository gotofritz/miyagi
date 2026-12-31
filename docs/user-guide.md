# miyagi user guide

miyagi helps you practise programming katas: short, focused exercises you
repeat over weeks so a skill stays fresh. It keeps your katas, times your
practice, records how each session went and tells you what to practise next.
You write the code in your own editor, and miyagi runs your work only when you
ask it to test it.

This guide covers what miyagi does today. For how it is built, see the
[developer guide](developer-guide.md).

## Contents

- [Install](#install)
- [Make an instance](#make-an-instance)
- [Write a kata](#write-a-kata)
- [Write prompts with an LLM](#write-prompts-with-an-llm)
- [Practise](#practise)
- [The log](#the-log)
- [What to practise next](#what-to-practise-next)
- [The web UI](#the-web-ui)
- [Terminal integration](#terminal-integration)
- [Command reference](#command-reference)

## Install

You need [uv](https://docs.astral.sh/uv/). Then:

```bash
git clone https://github.com/gotofritz/miyagi.git
cd miyagi
uv tool install .
miyagi --help
```

## Make an instance

Your katas and your practice history live in an **instance**, a folder of its
own, kept apart from the app. Make it a git repository so your katas and
history are versioned:

```bash
miyagi init my-katas
cd my-katas
git init
```

An instance holds:

```
katas/                  your kata definitions, as plain files
work/                   where you practise; not checked in (.gitignore)
.miyagi/miyagi.db       your practice history
.miyagi/settings.toml   which LLM does which job, for `prompt complete`
```

miyagi finds the instance from `--root <folder>`, then the `MIYAGI_ROOT`
environment variable, then the nearest folder at or above the current one
that holds `.miyagi/`. Set `MIYAGI_ROOT` in your shell profile to use one
instance from anywhere.

## Write a kata

### Steps and prompts

A kata is made of three levels:

- **Steps are required.** Every kata has at least one step, and a new kata
  starts with one. A step is one sitting of about 20 to 30 minutes: you start
  it, work, and finish it with an outcome. Most katas need only one step. Add
  more only when the kata is too big for one sitting, so that each step is a
  sitting of its own; or keep one step and stop when your timebox runs out
  (`park` keeps your place).
- **Prompts fill a step.** A step's `prompts/` folder holds one or more
  prompts, done in order within the same sitting: read a prompt, write code,
  run its tests, move on to the next. One prompt is fine when a sitting has no
  natural stages.
- **Each prompt** comes with its tests, any starter files, and a hidden
  reference solution.

So the smallest kata you can practise is one step with one prompt.
`miyagi new` and `miyagi step add` make steps with no prompts yet, for you to
fill with `miyagi prompt add`. A step with no prompts cannot be started.

### Create it

Katas are grouped by **skillset** (a language, a library, a topic) and
addressed as `<skillset>/<kata>`:

```bash
miyagi new python/fizzbuzz --title "Fizz Buzz" --language python \
  --test-command pytest --description "Classic warm-up"
```

This makes `katas/python/fizzbuzz/` with a `kata.toml` and a first step,
`steps/01-start/`, whose `prompts/` is empty (just a `.gitkeep`, so git keeps
the folder; miyagi ignores it). Add prompts with `miyagi prompt add` (see
[Write prompts with an LLM](#write-prompts-with-an-llm)), or make
`prompts/01-<slug>/PROMPT.md` by hand. Names are lower-case kebab-case (`two-sum`,
`async-io`). When you create or move something you can type any name, and
miyagi makes one: `Real Python/Fizz Buzz` becomes `real-python/fizz-buzz`, and
`miyagi prompt add ... Non-concurrent` makes the prompt `non-concurrent`.
Folders you make by hand must already follow the rule. The test command is what you run in the workspace to check your
work, for example `pytest` or `cargo test`.

### What a kata looks like

Everything is a plain file you can edit by hand:

```
katas/python/fizzbuzz/
  kata.toml                    id, title, description, language, test_command
  steps/
    01-parse/                  a step with one prompt
      prompts/
        01-parse/
          PROMPT.md            what to do, in Markdown
          test_parse.py        tests, and any starter files
          .reference/          your solution, kept hidden
            parse.py
    02-evaluate/               a step with several prompts
      helpers.py               starter files for the whole step
      prompts/
        01-plain/
          PROMPT.md
          test_plain.py
          .reference/plain.py
        02-mod/
          PROMPT.md
          test_mod.py
          .reference/mod.py
```

- **A step** holds a `prompts/` folder of ordered prompts, `NN-<slug>`, and
  any starter files for the whole step. It has no `PROMPT.md` of its own.
- **A prompt** is a `PROMPT.md`, the tests that check it, any starter files,
  and a `.reference/` folder with a solution. Prompts in a step follow each
  other: each builds on the work you did for the ones before.
- **`.reference/`** never reaches your workspace, `show` or the web UI. You
  see it only when you ask for it with `reveal`.
- **`kata.toml`'s `id`** is how your history finds the kata. Do not change it;
  you can rename or move the kata freely.

### Manage steps

```bash
miyagi step add python/fizzbuzz evaluate        # at the end
miyagi step add python/fizzbuzz parse --at 1    # at a position
miyagi step mv python/fizzbuzz 3 1              # renumbers the others
miyagi step rm python/fizzbuzz 2                # a kata keeps at least one step
```

A new step is empty. Add a prompt to it with `miyagi prompt add` (see
[Write prompts with an LLM](#write-prompts-with-an-llm)), or make the folder
by hand. Rename, reorder or remove prompts by hand under `prompts/`, keeping
the `NN-<slug>` names.

### Check it

```bash
miyagi source-check            # every problem in every kata, with its path
miyagi show python/fizzbuzz    # details, steps, prompts and their files
miyagi list [skillset]         # all katas with practice and schedule
```

### Move, rename or delete

```bash
miyagi mv python/fizzbuzz rust/fizzbuzz   # history follows the kata
miyagi rm rust/fizzbuzz                   # asks first; history is kept
```

## Write prompts with an LLM

Writing a good prompt takes two things only you can provide: a solution, and
an idea of what the practiser should do. The rest (tests, careful wording, a
file to start from) an LLM can write, and miyagi checks it against your
solution.

### 1. Add a prompt

```bash
miyagi prompt add python/concurrency 1 thread-local
# or, inside katas/python/concurrency/steps/01-threads/:
miyagi prompt add thread-local
```

This makes `steps/01-threads/prompts/NN-thread-local/` with placeholders:

```
PROMPT.md                    a heading and an empty bullet list
thread_local.py              the file the practiser starts from
.reference/thread_local.py   your solution
```

The files are named after the prompt (`.txt` for a language miyagi does not
know). In Python, the reference starts with inline script metadata:

```python
# /// script
# dependencies = []
# ///
```

so `uv run .reference/thread_local.py` runs it without a `pyproject.toml`. Add
what it imports to `dependencies`, or with `uv add --script
.reference/thread_local.py <package>`. The tests get them too: when the test
command starts with `pytest`, miyagi runs it as `uv run --with pytest --with
<each dependency> pytest`, with the dependencies of this prompt's reference and
every earlier one. `start` and `advance` print the command to use as you
practise. uv caches what it downloads (in `~/.cache/uv`), so even a big
dependency such as `torch` is fetched once, not on every run; the first
`source-verify` may need `--timeout 900` while it downloads. If you would rather keep
a heavy kata's packages in an environment of your own, set the kata's
`test_command` to something like `uv run --project ~/envs/torch pytest`:
miyagi adds dependencies only to a command that starts with `pytest`, and runs
any other command as written. Each prompt has its own files; if one builds on an earlier prompt's
code, copy that code into its reference yourself. `--at <n>` puts the prompt
at a position.

### 2. Write the solution and your notes

Replace `.reference/thread_local.py` with a working solution, and the bullet
list in `PROMPT.md` with rough notes on what the practiser should do:

```markdown
- one ThreadLocal session per worker thread
- fetch_all(urls) returns the bodies in order
- must not create a session per call
```

### 3. Complete it

```bash
miyagi prompt complete python/concurrency 1 2
# or, inside the step folder:
miyagi prompt complete 2
```

miyagi asks the LLM four short questions in turn, so a slow local model can
answer each within its timeout:

1. a **brief**: from your notes and solution, the kata's title, language and
   test command, the step's starter files and every earlier prompt of the
   kata, a short summary that the next three work from;
2. the **stubs**, from the brief and your solution. For Python, miyagi
   builds them itself from your solution's syntax tree, with no question:
   your imports, module-level variables, signatures and docstrings stay,
   bodies become `pass`. A docstring on
   each function of your solution is what tells the practiser what it is for;
3. the **tests**, from the brief, your solution and the stubs. For a Python
   kata whose test command starts with `pytest`, this question is asked only
   with `--tests` (see [Python: tests without an LLM](#python-tests-without-an-llm));
4. the **finished `PROMPT.md`**, from the brief, your notes, the stubs and the
   tests. It never sees your solution.

Each part is saved as soon as it arrives, the brief as `.reference/BRIEF.md`
(edit it by hand if you like), so if a later question fails or times out you
keep what came before. To ask again for only some parts, pass `--brief`,
`--stubs`, `--tests` or `--prompt`, in any combination: the others are read
from what is saved. With none, all four run. It writes, in the prompt folder:

- **tests** that check what your notes ask for;
- a **finished `PROMPT.md`** written from your notes;
- a **stub** of your solution, in place of the placeholder: the same
  functions and signatures, empty bodies, and a comment on what each should
  do.

Your notes are kept in `.reference/NOTES.md`, where the practiser never sees
them. Running `complete` again starts from those notes, not from the finished
`PROMPT.md`, so you can run it as often as you like. `--verbose` prints each
question and the LLM's raw answer to stderr, with how long it took: useful
when a local model is slow or answers something miyagi cannot read. It refuses to run while
the placeholders are unchanged.

Then miyagi runs the tests in a scratch folder, twice:

- **with your solution**: they must pass. If they do not, the files stay,
  the test output is shown, and the command exits non-zero. Nothing is
  asked again: run `complete` again, or fix the tests by hand.
- **with the stub**: they should fail. If they pass, you get a warning: the
  tests do not need the solution, so they check nothing new.

Read the result before you practise it: the tests and the wording are the
LLM's, and git shows you the diff.

### Python: tests without an LLM

Tests from a local model vary from run to run. For a Python kata whose test
command starts with `pytest`, miyagi writes `test_structure.py` itself, from
your solution's syntax tree, whenever it writes the stubs. It checks, by
reading the practiser's files without running them:

- **the shape**: every function, class and method of your solution exists,
  with the same parameters and return annotation;
- **what this prompt adds**: every imported name your solution's functions
  use that the previous prompt's solution did not, such as
  `concurrent.futures.ThreadPoolExecutor` or `threading.local`, is used in
  one of the practiser's functions, however they import it. For the first
  prompt of a step, every imported name its functions use counts.

The stubs keep your imports but not your function bodies, so they fail the
second check: that is what makes it a test of the technique. It does not
prove the code works; run it and look, or add `--tests` for the LLM's
behavioural tests, written next to it. So a run with no flags asks the LLM
only for the brief and `PROMPT.md`. The list of names is in the file;
`test_structure.py` is rewritten on every run, so put checks of your own in
a separate test file.

`--output` adds `test_output.py`: miyagi runs your solution once (the file
with `if __name__ == "__main__":`, or the only one), records what it prints,
and checks that the practiser's script prints the same lines, in any order
and with every number masked, so timings and the order of concurrent work do
not matter. It is off unless you ask for it, as many scripts print nothing
stable or need the network. It goes with the other flags: `--output` alone
is a full run plus the output test; `--stubs --output` writes only the stubs,
`test_structure.py` and the output test, and asks the LLM nothing.

### Check the whole kata

```bash
miyagi source-verify python/concurrency [--timeout 120]
```

`source-verify` runs every prompt's tests with its reference and the earlier ones in
place, and reports pass or fail per prompt. With `prompt complete`, it is the
only time miyagi runs code: the kata's own tests against its own solutions,
never your practice work.

### Choose the LLM

`miyagi init` writes `.miyagi/settings.toml` with examples, all commented
out. Uncomment one under `[complete]`:

```toml
[complete]
kind = "anthropic"
model = "claude-opus-5-5"
# key_env = "ANTHROPIC_API_KEY"   # the default; the key itself never goes here
# timeout = 120                   # seconds
```

or a local model through any server that speaks OpenAI's chat completions
API, such as `mlx_lm.server` on Apple silicon, Ollama or LM Studio:

```toml
[complete]
kind = "openai-compatible"
model = "mlx-community/Qwen3-8B-4bit"
base_url = "http://127.0.0.1:8080/v1"
timeout = 600                     # local models can be slow
```

`timeout` is how long miyagi waits for each answer from the LLM;
`--timeout` on `prompt complete` and `source-verify` is how long the tests may run.

**Local thinking models are slow.** A model such as Qwen3 reasons before it
answers, which on a laptop can take minutes per question and push an answer
past the timeout. Thinking barely helps the brief, the stubs or `PROMPT.md`;
it helps most with the tests, which must pass with your solution and fail
with the stubs. So run with thinking off, and if the tests come back wrong,
ask again for them alone with thinking on (`--tests`). With `mlx_lm.server`,
thinking is switched off for the whole server:

```bash
mlx_lm.server --model mlx-community/Qwen3.8-27B-4bit --port 8081 \
  --chat-template-args '{"enable_thinking": false}'
```

The address (`base_url`) of Ollama is `http://127.0.0.1:11434/v1`. If a server
wants a key, `key_env` names the environment variable that holds it.

miyagi asks for up to 32000 tokens per answer, overriding the server's
`--max-tokens`.

API keys come from environment variables only. `miyagi llm check` sends a
minimal request to each configured job and tells you what works. With a cloud
provider, the files listed under step 3 leave your machine.

## Practise

### A run, steps and attempts

Practising a kata from its first step to its last is a **run**. Each step is
done in an **attempt**: one sitting, which may be paused or parked and picked
up later. Only one attempt is active at a time.

### Start

```bash
miyagi start python/fizzbuzz --timebox 25m
```

`start` does the right thing for where you are: it continues a parked
attempt, starts the next step of a run in progress, or begins a new run. It
prints the prompt, the workspace folder, `work/python/fizzbuzz/`, where
you find `PROMPT.md`, the tests and any starter files, and the test command
to run there (the `Tests:` line). Open the folder in your editor, write your
code, and run `miyagi test` to run that command in the workspace;
`advance` prints it again for the next prompt. In cmux,
`start` also opens a pane below, already in the workspace (see
[Terminal integration](#terminal-integration)); `--no-pane` skips it.

A new run empties the workspace first. Later steps and prompts are copied on
top of your work, replacing files of the same name and keeping the rest.

The **timebox** is a target, not a limit: the clock keeps running after it,
and `status` tells you how far over you are.

### During an attempt

```bash
miyagi status    # what is active or parked, time so far, timebox left
miyagi test      # run the prompt's tests in the workspace
miyagi advance   # on to the step's next prompt, once the tests pass
miyagi pause     # stop the clock for a break
miyagi resume
miyagi reveal    # show the current prompt's reference solution
```

`reveal` is recorded, and the log shows that the step was revealed.

So a sitting is a loop: write some code, `miyagi test`, and when it is green,
`miyagi advance` to the next prompt, then `miyagi done <outcome>` after the
last one. `advance` and `done` run the tests themselves first, so you can skip
`miyagi test` when you think you are done. If the tests fail they refuse and
change nothing; `--force` moves on anyway, for when you mean to.
`done wrong` never runs them: it already says the tests did not pass. A kata
without a test command never blocks. The web UI's advance and finish run the
tests the same way, without a force option; use the CLI for that.

### Finish a step

```bash
miyagi done normal --note "forgot the edge case"
```

Pick how it went:

| Outcome  | Meaning                         |
| -------- | ------------------------------- |
| `easy`   | done without effort             |
| `normal` | done, with some thought         |
| `hard`   | done, but it was a struggle     |
| `wrong`  | not done, or done wrong         |

You can finish a step before its last prompt; the log then shows how far you
got, for example `2/3 prompts`. When the last step is done, the run is
complete. Its outcome is its worst step, and its duration the sum of its
attempts.

### Stop for now

```bash
miyagi park                           # keep the step and prompt for another day
miyagi abandon                        # drop the active attempt
miyagi abandon python/fizzbuzz --run  # drop the whole run
miyagi abandon --restart              # drop the attempt and start the step again
miyagi abandon --run --restart        # drop the run and begin a new one
```

`--restart` runs `start` straight after, so it takes `start`'s `--timebox` and
`--no-pane` too. A new run begins with an empty workspace; a restarted step
keeps what is in it.

Parked attempts are listed by `status` and `next`, and `start` picks them up
where you left off, at the same prompt.

## The log

```bash
miyagi log                               # the latest runs
miyagi log python --all                  # every run of a skillset
miyagi log python/fizzbuzz --limit 5
miyagi stats [skillset]                  # runs, outcomes and median time
```

Each run is listed with its id, and each step result as `<run>.<step>`, for
example `42.2`. Correct anything after the fact:

```bash
miyagi log add python/fizzbuzz easy --duration 25m --at 2026-12-01T18:00 \
  --note "on paper, no timer"
miyagi log edit 42.2 --outcome hard --duration 20m
miyagi log edit 42 --note "..."          # when the run has one result
miyagi log rm 42
```

Durations are written like `25m`, `1h30m` or `90s`.

## What to practise next

```bash
miyagi next [skillset] [-n 5]
```

miyagi schedules reviews with five boxes, reviewed after 1, 3, 7, 14 and 30
days. A completed run moves its kata: `wrong` back to box 1, `hard` stays,
`normal` up one box, `easy` up two. `next` lists, in order: runs in progress
(parked ones first), katas that are due, then katas never practised.

The box and due date are worked out from the log every time, so correcting
the log corrects the schedule.

## The web UI

```bash
miyagi serve [--port 7531]
```

Open the address it prints. The web UI shows the same katas, practice
controls, log and schedule as the command line, with prompts rendered. The
active attempt is shown at the top of every page, with a notice when its
timebox is spent. Anything you start in the shell you can finish in the
browser, and the other way round.

It listens on this machine only (`127.0.0.1`) and has no login.

## Terminal integration

miyagi can act on the terminal it runs in. The only terminal it knows is
[cmux](https://cmux.com): when `CMUX_WORKSPACE_ID` is set, which cmux does in
every terminal it opens, miyagi uses it. Anywhere else nothing happens, and
nothing needs setting up either way.

In cmux, `start` (and `abandon --restart`) opens a pane below the current one,
already `cd`'d into the workspace, by running

```bash
cmux new-pane --direction down --command 'cd <workspace>'
```

`miyagi pane` opens one again if you closed it, in the active attempt's
workspace, or in a kata's with `miyagi pane python/fizzbuzz`. `advance` opens
none: the workspace is the same folder. If cmux cannot open the pane, miyagi
says why in one line and carries on. To turn the integration off, pass
`--no-pane`, or set `MIYAGI_TERMINAL=none` in your shell.

## Command reference

`miyagi --help` lists every command; `miyagi <command> --help` shows its
options.

| Command | What it does |
| --- | --- |
| `init [path]` | make an instance |
| `new <kata>` | create a kata |
| `step add\|mv\|rm` | add, move or remove a kata's steps |
| `source-check` | report invalid kata definitions |
| `list [skillset]` | katas with their practice and schedule |
| `show <kata>` | a kata's details, steps and prompts |
| `mv <kata> <new>` | move or rename a kata |
| `rm <kata>` | delete a kata, keeping its history |
| `prompt add` | add a prompt with placeholders |
| `prompt complete` | write the brief, stubs, tests and `PROMPT.md` with an LLM (Python: structural tests instead of LLM tests unless `--tests`); `--brief`, `--stubs`, `--tests`, `--prompt` for only some; `--output` adds an output test; `--verbose` shows the raw answers |
| `source-verify <kata>` | run every prompt's tests against its reference |
| `llm check` | try each configured LLM |
| `start <kata>` | start or continue a kata |
| `test` | run the active prompt's tests in the workspace |
| `advance` | go on to the next prompt once the tests pass; `--force` anyway |
| `pause`, `resume` | stop and restart the clock |
| `park` | stop for now; continue another day |
| `done <outcome>` | finish the active step once the tests pass (not needed for `wrong`); `--force` anyway |
| `abandon [kata]` | discard the attempt, or `--run` the whole run; `--restart` starts again |
| `pane [kata]` | open a terminal pane in the workspace (cmux) |
| `status` | the active and parked attempts |
| `reveal` | the current prompt's reference solution |
| `log` | runs; also `log add\|edit\|rm` |
| `stats [skillset]` | practice summary |
| `next [skillset]` | what to practise next |
| `serve` | the web UI |
