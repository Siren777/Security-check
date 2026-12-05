# security check

A local defensive review pipeline for a Flask and SQLite application. The demo runs through Spec, Build, Test, Security, and Ship. Python 3.9 or later is required.

## Review a feature from the terminal

Run the launcher from inside the target repository, including a subdirectory. It discovers the repository root and compares committed changes on HEAD against local main in a disposable Git index.

```sh
~/Desktop/dev/c0mpiled/security-check
~/Desktop/dev/c0mpiled/security-check review --working-tree --diff
~/Desktop/dev/c0mpiled/security-check review --patch feature.patch --output PR.md
~/Desktop/dev/c0mpiled/security-check history
~/Desktop/dev/c0mpiled/security-check ask tests
```

Use `--repo /path/to/project` to select another repository. Working-tree mode includes tracked edits and staged new files. Stage untracked files to include them. The five stages report the merge preview, Python syntax and static findings, and a local PR draft. Project regression tests require a separate run. Exit status 0 indicates a completed review with no findings, 1 indicates findings or a blocked review, and 2 indicates an input or operational error. The ask command prompts privately for the API key and sends only the chosen preset question.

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
- The evaluation file is hash-locked. The gate checks exact source overlap with training data. The templated data is for the demo and cannot establish real-world detection performance. MLX/LoRA and pretraining on public examples are outside this MVP.
