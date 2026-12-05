# security check

A local defensive review pipeline for a Flask and SQLite application. The demo runs through Spec, Build, Test, Security, and Ship. Python 3.9 or later is required.

## Review a feature from the terminal

Run the commands below from the CLI directory after completing the setup in the [repository quickstart](../README.md#try-the-demo). The review command discovers the target repository root and compares committed changes on HEAD against local main in a disposable Git index.

```sh
./security-check review --repo /path/to/project
./security-check review --repo /path/to/project --working-tree --diff
./security-check review --repo /path/to/project --patch feature.patch --output PR.md
./security-check history
./security-check ask tests
```

Use `--repo /path/to/project` to select another repository. Working-tree mode includes tracked edits and staged new files. Stage untracked files to include them. The five stages report the merge preview, Python syntax and static findings, and a local PR draft. Project regression tests require a separate run. Exit status 0 indicates a completed review with no findings, 1 indicates findings or a blocked review, and 2 indicates an input or operational error. For general AI advice, set `OPENAI_API_KEY` in the environment or create a Git-ignored `.env` file beside `cli.py`. Enter the key after `OPENAI_API_KEY=`. The environment takes precedence. If both are empty, the command prompts privately. Only the selected preset question is sent.

## Run the pipeline

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python factory.py run
```

Each successful run writes a pull request draft and review evidence to `.factory/runs/<run-id>/`. The feature patch adds the demo to an empty baseline. Failed tests or static checks stop the run before it can produce a review bundle.

After reviewing the files, record a local approval. The command checks the hashes of the review artifacts. Publishing or merging on GitHub is a separate action.

```sh
.venv/bin/python factory.py approve <run-id> --reviewer "Your Name"
```

## Static review and local learning

- Build loads the prepared search feature. Security uses AST rules to inspect SQL execution calls. The reference example is used only as static analysis input.
- A verified run records the before-and-after SQL examples locally in SQLite, deduplicates them, and trains a lightweight classifier. Subsequent runs record the active model's prediction as a separate signal alongside static review.
- The fixed synthetic evaluation contains 20 issue cases and 20 clean cases. A candidate must improve correct detections by at least two and have zero regressions, new false positives, and evaluation failures. Repeating the same candidate retains the current model.
- The evaluation file is hash-locked. The gate checks exact source overlap with training data. The templated data is for the demo and cannot establish real-world detection performance. The demo classifier and the Qwen LoRA adapter have separate training commands and model state.

## Feature generation

Run `./security-check build --repo /path/to/repo --prompt-file feature.txt --check` to generate a feature in a separate Git worktree. Add `--context tracked/file.py` to supply an existing file for editing. Qwen uses a JSON grammar and a default output budget of 4,096 tokens. For larger changes, set `--max-tokens 8192` or split the request into smaller features. The CLI displays the target repository before reading an interactive prompt.

## Local Qwen

From the project directory, use the CLI for an offline conversation or a defensive review of a local source file.

```sh
./security-check chat
./security-check chat --file demo/app.py
./security-check chat --file demo/app.py "Review how the SQL query binds user input."
./security-check train-local
```

Interactive chat keeps the conversation in memory until you enter `/exit`. A prompt supplied as an argument runs one turn. Private code and verified training pairs stay on the Mac. The separate `ask` command uses the external teacher.

Training reads verified SQL fixes from the local factory database. It trains one layer of the four-bit Qwen3.5-4B model for two optimizer steps and saves the candidate under `.factory/qwen-adapters/`. This is a small training run suitable for validating the workflow. The evaluation compares the active and candidate models on 40 hash-locked synthetic SQL cases using the relative likelihood of the Y and N answer tokens. A candidate needs two additional correct detections, zero regressions, zero new false positives, and a complete evaluation before chat switches to it.

### Install on another Apple Silicon Mac

Use Python 3.12 and run the following commands in the project directory. The model download is approximately 3 GB. The main CLI also requires the Flask environment described above.

```sh
python3.12 -m venv .factory/mlx-env
.factory/mlx-env/bin/python -m pip install 'mlx==0.32.5' 'mlx-lm[train]==0.32.2' 'llguidance==1.9.1'
.factory/mlx-env/bin/hf download mlx-community/Qwen3.5-4B-4bit --revision 0e7ffd5c629ef7719d4cbc04069232580bfa9d9c --local-dir .factory/qwen
./security-check demo
```

The CLI prefers the installed Metal runtime. For headless sessions, it can also load a separately built CPU version of the same MLX library from `.factory/mlx-cpu/libmlx.dylib`.

## Train with the external teacher

Run `./security-check train-teacher` to ask OpenAI for two public SQLite parameter-binding examples. Each invocation makes a paid API request using the configured key. The request contains fixed tutorial tasks. Repository files, verified private fixes and evaluation cases stay local.

Both answers must pass eight SQLite checks before training starts. The local Qwen trainer uses both verified answers for one epoch and compares the resulting adapter with the active model on the existing 40-case gate. Each candidate directory contains the API receipt (model, response ID, token use and answers), the exact training data, adapter weights and evaluation results. The gate controls adoption.

## Train the SQL review classifier

Run `./security-check train-classifier` to request a balanced set of synthetic Y/N code examples from OpenAI. The fixed outbound prompt describes a synthetic numeric ledger. Each example is checked on three ordinary numeric inputs using a restricted AST interpreter and an in-memory SQLite database. The checker observes whether input changes the SQL text or only the bound parameters, rejects mismatched labels and duplicates, and checks for exact AST overlap with the locked evaluation set.

The training process fits a rank-eight LoRA adapter on the last MLP output projection. It caches frozen upstream activations for the 32 examples requested from the teacher and optimizes the relative likelihood of the Y and N tokens. The full model with the saved adapter is then scored on the same fixed 40 cases as the active model. The existing adoption criteria apply. Each candidate directory stores the teacher receipt, accepted and rejected examples, training loss, adapter and evaluation report.
