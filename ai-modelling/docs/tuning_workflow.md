# Tuning and Tracking Approach

> **Status:** Implemented in `src/training/tune_convlstm.py`. Tested end to end locally on CPU; not yet run on the GCP L4.

## Decision

We will use **Optuna** to search hyperparameters and **Weights & Biases (W&B)** to track and compare runs, using our existing W&B academic account.

What gets tuned, the search spaces and the GPU budget are set out in the [T3 tuning and training plan](t3_tuning_training_plan.md). This document covers how runs are searched and tracked, and why this approach was chosen.

## Context

- We are tuning 4 ConvLSTM variants (M1 baseline, BiLSTM, BiConvLSTM, attention) after first comparing 3 losses (Tversky, Focal, weighted BCE) on the M1 baseline.
- Only about 0.01% of cells are burning, so loss and accuracy are poor guides to quality. Trials are scored on validation PR-AUC, with F2 compared against the persistence baseline.
- We have 200 GPU hours on a GCP g2 machine (NVIDIA L4), so runs and time used need to be visible as tuning progresses.
- The Bushfire and Misinformation streams need to log experiments to one shared place.

## How it works

1. `prepare_data()` loads, splits and scales the data once per study.
2. Optuna's TPE sampler picks a config for each trial, as set out in the plan.
3. `train_and_evaluate(config)` in `tune_convlstm.py` trains one model and returns its validation scores. It never touches the test set.
4. Validation PR-AUC is calculated every epoch and drives every stopping decision, so they all match the score the study maximises:
   - **Pruning:** a per-epoch callback reports it to Optuna with `trial.report()`, and `MedianPruner(n_warmup_steps=25)` prunes weak trials from epoch 25.
   - **Early stopping:** patience 10, with the counter running from epoch 1, but a trial can only stop from epoch 25 onwards (a minimum-epoch floor). Trials run for up to 40 epochs.
   - **Best epoch:** the epoch with the highest validation PR-AUC. Its scores are the trial's result.

   The same callback logs these values to W&B.
5. Each trial becomes one W&B run named `trial-N` in the `firefusion-bushfire-tuning` project. All trials in a study share a group named `{variant}-{loss}-{UTC start time}`, for example `baseline-tversky-20261217-0330`, which is also the Optuna study name.
6. When the study finishes, the best trial's settings and scores are saved to `src/models/bushfire/checkpoints/optuna_best_params_{study name}.json`, with the study name also stored inside the file as `study`. Each study gets its own file, so repeat studies of one variant and loss don't overwrite each other. Final training should be given the file for the study the team chose, rather than picking up the newest one.

**Logged per run:**

- **Config (inputs):** every `TrialConfig` field, plus `data_path`, `label_path` and `features`. Only the settings listed in Optuna's parameters were tuned. The rest are fixed, or unused by that run's variant and loss (for example `focal_gamma` on a Tversky run).
- **Each epoch:** `train_loss`, `val_loss`, `val_pr_auc`, `val_f2` and `best_val_pr_auc`.
- **Summary (one value per run):** `best_val_pr_auc`, `best_epoch`, `best_f2` and `best_threshold`; the full `compute_metrics()` output at the best epoch under `best_scores.*` (precision, recall, tp/fp/fn and more); `persistence_f2`, the bar to beat; `end_reason` (`completed`, `pruned` or `failed`); and `runtime_min`. Summing `runtime_min` shows GPU hours used against the 200-hour budget.

**Reading the runs table:**

- Rank trials by `best_val_pr_auc`, not `val_pr_auc`. W&B copies each metric's last logged value into the summary, so the unprefixed `val_*` columns show the epoch a trial stopped at, not its best.
- Pruned runs have no `best_*` values, because they stop before the result is recorded. Their progress is still in the per-epoch charts.

Tracking is optional: see [Local setup](#local-setup-optional) to run without W&B.

The Misinformation stream's Hugging Face training can log to the same W&B account by setting `report_to="wandb"`. Shared naming conventions are covered in the separate shared-setup card.

## Local setup (optional)

Runs go to the shared W&B account, so everyone on the team can see them. On a personal computer, set two environment variables before running so your details are not uploaded:

- `WANDB__DISABLE_META=true` stops W&B recording system details such as your username, file paths and git remote. Note the double underscore.
- `WANDB_HOST=laptop` replaces your computer's name, which often contains your own name, with `laptop`.

Leave both unset on the GCP machine: it holds no personal details, and its machine details help confirm which runs used the L4.

### Setting them for one terminal session

Each terminal needs them set again after it is closed.

**macOS / Linux:**

```bash
export WANDB__DISABLE_META=true
export WANDB_HOST=laptop
```

**Windows (PowerShell):**

```powershell
$env:WANDB__DISABLE_META="true"
$env:WANDB_HOST="laptop"
```

### Setting them permanently

- **macOS:** add the two `export` lines to `~/.zshrc`, then open a new terminal.
- **Linux:** add the two `export` lines to `~/.bashrc`, then open a new terminal.
- **Windows:** search for "Edit environment variables for your account", add both under *User variables*, then open a new terminal.

To check they are set, run `echo $WANDB_HOST` (macOS/Linux) or `echo $env:WANDB_HOST` (PowerShell). It should print `laptop`.

### Running without W&B

Log in once with `wandb login` before your first tracked run. Without a login, the script stops at the first trial and waits for an answer.

For smoke tests, or anything that should not appear in the shared project, set `WANDB_MODE`:

- `disabled`: nothing is saved. The script runs exactly as normal otherwise.
- `offline`: runs are saved only in the local `wandb/` folder, and can be uploaded later with `wandb sync`.

**macOS / Linux** (applies to this one command only):

```bash
WANDB_MODE=disabled python -m src.training.tune_convlstm --variant bilstm --quick --n-trials 1
```

**Windows (PowerShell)** (applies until the terminal is closed, or until removed with `Remove-Item Env:WANDB_MODE`):

```powershell
$env:WANDB_MODE="disabled"
python -m src.training.tune_convlstm --variant bilstm --quick --n-trials 1
```

### Quick pipeline checks

`--quick` runs each trial for 2 epochs instead of up to 40, to check that the pipeline works end to end. It is not for tuning:

- Trials are too short to be pruned (pruning starts at epoch 25), and the scores mean nothing about which settings are best.
- Runs are tagged `quick` in W&B, so they can be filtered out of the dashboard.
- The best settings are not saved, so a quick run can't be mistaken for a real study's results.

Each quick trial takes about 30 minutes on a laptop CPU.

## Where tracking fits in the plan

| Plan step | What tracking provides |
| --- | --- |
| Smoke test all 4 variants (Sprint 1, local) | Run with `--quick` and `WANDB_MODE=disabled` (see [Local setup](#local-setup-optional)), so test runs are short and don't mix with real results |
| Pick tuning data (area × years) | Each run records its data file and input features, so results stay tied to the data they came from |
| L4 timing trials | `runtime_min` per run gives the hours-per-trial figure that decides whether to keep or trim the search space |
| Loss comparison on M1 | The 3 runs are logged as their own group and compared on validation PR-AUC to pick the loss |
| Tune all 4 variants | One group per variant, with trials compared on the dashboard and GPU hours tracked against the budget |
| Review tuning results | The dashboard shows each variant's best trial against the persistence F2 bar, to decide which go to final training |
| Final training on 10 years | Final runs should also be logged. This needs tracking added to `ts_convlstm_forecaster_train.py`, not only the tuning script |
| Test once | Test metrics are logged once per final model, separately from tuning, and recorded in the training log |

## Why it suits the project

- **Effort:** it builds on the existing Optuna script. The main change is adding logging, not rewriting the search.
- **Cost:** no extra cost, because the W&B academic account is already set up.
- **Pipeline fit:** it works with our PyTorch training functions and the shared `metrics.py` as they are, keeps Optuna's TPE sampler and pruning, and supports both streams' frameworks.
- **Portability:** the same script runs locally for smoke tests and on the GCP g2 machine for the real studies. Only the W&B API key needs setting up, stored as a secret (Secret Manager on GCP) rather than in code.

## How this supports the T3 roadmap

- **Delivers roadmap item 1.3:** the prepared Optuna script is the planned tuning tool. This adds tracking so every trial is recorded and comparable, not just a best-params JSON.
- **Covers the 1.6 optimisation work:** the loss comparison, loss tuning, threshold selection, the variant studies and the persistence comparison all appear as logged, comparable runs.
- **Handles changing data:** each run records its data file and input features, so results stay comparable as new inputs (1.2) and longer training data (1.4) are added.
- **Protects the GPU budget:** runtime per run is tracked, so the team can see whether spare hours remain for the plan's optional extras.
- **Continuity:** runs are stored in the team W&B account, so the next trimester inherits the full history. Final runs recorded in `bushfire_forecaster_training_logs.md` can link to their W&B runs.
- **Shared with Misinformation:** their backbone comparisons (DeBERTa, RoBERTa, Qwen3) can log to the same account.

## Options considered

| Option | Changes needed | Search and pruning | Local smoke tests | Comparing trials | Verdict |
| --- | --- | --- | --- | --- | --- |
| **Optuna + W&B** (chosen) | Add tracking to the existing Optuna script | Keeps the plan's TPE sampler and pruning | Yes, same script locally and on GCP | W&B runs table and charts | Chosen |
| **W&B Sweeps** | Rewrite the search as a sweep config and agent | Replaces Optuna's TPE sampler and pruning | Yes | Same as Optuna + W&B | No benefit over Optuna + W&B for our setup |
| **Vertex AI (Vizier + Experiments)** | Containerise training and run as custom jobs | Replaced by Vizier | No, tied to GCP | Weaker | Pay-per-use on top of our allocation, and harder to test locally |

## Tracking changes to the script

These were made alongside the script changes in the tuning plan:

- `train_and_evaluate()` takes an `on_epoch_end` callback. `objective()` uses it to report validation PR-AUC to Optuna and log each epoch to W&B.
- Validation PR-AUC, not validation loss, drives pruning, patience and the choice of best epoch, so all three match the score the study maximises.
- The minimum-epoch floor: the patience counter runs from epoch 1, but neither pruning nor early stopping can end a trial before epoch 25.
- One W&B run per trial, grouped by study, with the config, data file, features, per-epoch metrics, the best epoch's full metrics, `end_reason` and `runtime_min`.
- The persistence F2 is stored with every run.
- W&B is optional through `WANDB_MODE`.

## When to revisit

Revisit Vertex AI if tuning outgrows a single GCP VM and needs managed, large-scale jobs.
