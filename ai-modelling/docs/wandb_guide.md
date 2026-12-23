# W&B guide: bushfire tuning

How to set up, run and read tuning runs in Weights & Biases (W&B). For why we use Optuna and W&B, and how the tuning works, see [tuning_workflow.md](tuning_workflow.md).

## Set up once

1. Install the requirements (they include `wandb`): `pip install -r requirements.txt`
2. Log in to the shared team account with `wandb login`, using the team's API key (ask in the stream channel). Never put the key in code or commit it. Without a login, the script stops at the first trial and waits for an answer.
3. On a personal computer, set two environment variables so your details are not uploaded to the shared account:
   - `WANDB__DISABLE_META=true` stops W&B recording system details such as your username, file paths and git remote. Note the double underscore.
   - `WANDB_HOST=laptop` replaces your computer's name, which often contains your own name, with `laptop`.

Leave both unset on the GCP machine: it holds no personal details, and its machine details help confirm which runs used the L4. On GCP, store the API key as a secret (Secret Manager) rather than in code.

**For one terminal session** (set again in each new terminal):

```bash
# macOS / Linux
export WANDB__DISABLE_META=true
export WANDB_HOST=laptop
```

```powershell
# Windows (PowerShell)
$env:WANDB__DISABLE_META="true"
$env:WANDB_HOST="laptop"
```

**Permanently:**

- **macOS:** add the two `export` lines to `~/.zshrc`, then open a new terminal.
- **Linux:** add the two `export` lines to `~/.bashrc`, then open a new terminal.
- **Windows:** search for "Edit environment variables for your account", add both under *User variables*, then open a new terminal.

To check, run `echo $WANDB_HOST` (macOS/Linux) or `echo $env:WANDB_HOST` (PowerShell). It should print `laptop`.

## Run

Run from `ai-modelling/` with the virtual environment active.

| Goal | Command (macOS / Linux) | Logged to W&B? |
| --- | --- | --- |
| Real study | `python -m src.training.tune_convlstm --variant baseline --loss tversky` | Yes |
| Check the pipeline works | `python -m src.training.tune_convlstm --variant bilstm --quick --n-trials 1` | Yes, tagged `quick` |
| Smoke test, nothing logged | `WANDB_MODE=disabled python -m src.training.tune_convlstm --variant bilstm --quick --n-trials 1` | No |
| No internet | `WANDB_MODE=offline python -m src.training.tune_convlstm ...` | Later, with `wandb sync wandb/offline-run-*` |

`--quick` runs each trial for 2 epochs instead of up to 40, to check that the pipeline works end to end. It is not for tuning: trials are too short to be pruned (pruning starts at epoch 25), the scores say nothing about which settings are best, and the best settings are not saved, so a quick run can't be mistaken for a real study's results. A quick trial takes about 30 minutes on a laptop CPU. Full trials need the GCP GPU.

On Windows (PowerShell), set the mode first. It applies until the terminal is closed, or until removed with `Remove-Item Env:WANDB_MODE`:

```powershell
$env:WANDB_MODE="disabled"
python -m src.training.tune_convlstm --variant bilstm --quick --n-trials 1
```

## Find your runs

- **Project:** `firefusion-bushfire-tuning`
- **Group:** one per study, named `{variant}-{loss}-{UTC start time}`, for example `baseline-tversky-20261218-1112`. This is also the Optuna study name.
- **Run:** one per trial, named `trial-0`, `trial-1` and so on. Numbering restarts in every study, so always look at runs within one group.
- **Results file:** a real study saves its best settings to `src/models/bushfire/checkpoints/optuna_best_params_{study}.json`, matching its W&B group. Final training should be given the file for the study the team chose, not the newest one.

## Read the results

Open the saved view **Bushfire_Tuning: Trial View** from the workspace's view list, and change its Group filter to your study. It shows each trial's `val_pr_auc`, `val_f2`, `train_loss` and `val_loss` per epoch, and a runs table sorted by `best_val_pr_auc`.

- **Rank trials by `best_val_pr_auc`, not `val_pr_auc`.** W&B copies each metric's last logged value into the summary, so the unprefixed `val_*` columns show the epoch a trial stopped at, not its best.
- **Compare `best_f2` with `persistence_f2`.** Persistence F2 is the bar a trial needs to beat. It's the same for every trial in a study.
- **Use `best_scores.precision` and `best_scores.recall`** to see why F2 is high or low.
- **Don't compare loss values between trials.** Settings like Tversky alpha change the loss formula itself, so losses are only useful for reading one trial's own curve (for example, val loss rising while train loss falls).
- **Pruned runs have no `best_*` values**, because they stop before the result is recorded. `end_reason` shows `completed`, `pruned` or `failed`.
- **Sum `runtime_min`** to track GPU hours against the 200-hour budget.

**Everything logged per run:**

- **Config:** every `TrialConfig` field, plus `data_path`, `label_path` and `features`. Only the settings in Optuna's parameters were tuned. The rest are fixed, or unused by that run's variant and loss (for example `focal_gamma` on a Tversky run).
- **Each epoch:** `train_loss`, `val_loss`, `val_pr_auc`, `val_f2` and `best_val_pr_auc`.
- **Summary:** `best_val_pr_auc`, `best_epoch`, `best_f2` and `best_threshold`; the full `compute_metrics()` output at the best epoch under `best_scores.*`; `persistence_f2`; `end_reason`; and `runtime_min`.

## Keep the project tidy

- Use `WANDB_MODE=disabled` for smoke tests, and `--quick` for pipeline checks, so tests don't mix with real results.
- Delete runs that were mistakes, such as a run started with the wrong options or a connection test: select them in the runs table and delete them. Keep pruned and failed runs from real studies: they used GPU hours and are part of the study's record.
- Don't rename runs or groups: the group name links a study to its results file.
- Don't change the team's default workspace. Make your own saved view instead, or copy one to your workspace.

## Not tracked yet

- Final training (`ts_convlstm_forecaster_train.py`) doesn't log to W&B yet.
- Test metrics are logged once per final model, separately from tuning.
