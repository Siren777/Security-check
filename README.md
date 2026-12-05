# security check

Review a feature branch against local `main` before opening a pull request. The command-line tool previews the merge in a disposable Git index, checks changed Python files, and produces a Markdown review draft. On an Apple Silicon Mac, you can also discuss a source file with a local Qwen model and train a SQL review adapter from verified examples.

## Try the demo

You need Git and Python 3.9 or later. The demo runs locally without a model download or API key.

```sh
git clone https://github.com/Siren777/Security-check.git
cd Security-check/security-check
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./security-check demo
```

The demo runs a prepared Flask and SQLite feature through regression tests and static review. Open `PR.md` in the run directory printed at the end to inspect the patch, test log, findings, and local learning results.

## Build from a feature prompt

After [setting up local Qwen](security-check/README.md#install-on-another-apple-silicon-mac), launch the CLI in the target repository, paste your feature prompt, and enter `/end` on its own line. Qwen writes proposed files in a separate Git worktree. Enter `/run` to review its changes against local main.

From the CLI directory, you can also build from a prompt file and immediately review the result:

```sh
./security-check build --repo /path/to/project --prompt-file feature.txt --check
```

Use `--context app.py` to include an existing file from the target commit. The generated worktree path is printed for inspection.

## Review your own changes

From the same directory, point the CLI at a repository with a local `main` branch. Check out the feature branch in that repository first.

```sh
./security-check review --repo /path/to/project --output PR.md
```

The default input is the committed feature diff. Add `--working-tree` to include tracked local edits, or supply a Git patch with `--patch feature.patch`. A conflict blocks the draft. A clean merge preview still requires the target project's own regression tests and human review.

## Local AI and the external teacher

| Command | What it does |
| --- | --- |
| `chat --file demo/app.py` | Opens an offline Qwen conversation about the file. |
| `train-local` | Trains a LoRA adapter on verified fixes from the local demo. |
| `train-teacher` | Asks OpenAI for parameterized SQL examples, checks the results in SQLite, then trains Qwen locally. |
| `train-classifier` | Asks OpenAI for labeled Python examples, verifies how each handles SQL inputs, then trains and evaluates a local classifier adapter. |

Run these commands with the `./security-check` launcher. Qwen requires a separate MLX environment and a model download. The external teacher receives fixed synthetic tasks. Repository code, evaluation cases, and adapter weights stay on the Mac. See the [CLI guide for model installation and API key setup](security-check/README.md).

## Verified classifier result

In one local run, the external teacher produced 32 examples, evenly split between dynamic SQL and bound parameters. All 32 labels passed local checks on three numeric inputs each. The resulting Qwen adapter was evaluated on the same 40 held-out synthetic cases as the base model.

| Measure | Base Qwen | Trained adapter |
| --- | ---: | ---: |
| Correct detections among 20 issue cases | 10 | 12 |
| False positives among 20 clean cases | 16 | 0 |

The candidate met the adoption rule with two additional detections, zero regressions, zero new false positives, and zero evaluation failures. Eight issue cases were still missed. This result covers the fixed synthetic SQL benchmark. A fresh clone starts with the base model after setup. Training receipts and learned weights are local artifacts.
