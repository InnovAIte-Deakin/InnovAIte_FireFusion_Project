"""
Optuna hyperparameter tuning for the ConvLSTM bushfire classifier.

Tunes one model variant with one loss per study, following the T3 tuning
plan (docs/t3_tuning_training_plan.md): scored on validation PR-AUC, up to
MAX_EPOCHS per trial with a MIN_EPOCHS floor, TPE sampler and median pruner.

Usage (from ai-modelling/, with the virtual environment from README.md active):
    python -m src.training.tune_convlstm --variant baseline --loss tversky
    python -m src.training.tune_convlstm --variant attention --loss focal --n-trials 13
    python -m src.training.tune_convlstm --variant bilstm --quick --n-trials 1

Variants: baseline, bilstm, biconvlstm, attention
Losses: tversky, focal, bce (weighted BCE)

W&B tracking:
    Log in once with `wandb login` before the first run, or the script will stop
    at the first trial and wait for an answer. To run without W&B, set
    WANDB_MODE=disabled (or WANDB_MODE=offline to keep runs local for a later
    `wandb sync`). On a personal computer, also set WANDB__DISABLE_META=true and
    WANDB_HOST=laptop so your computer name, username and file paths are not
    uploaded. See "Local setup" in docs/tuning_workflow.md.

    Example (macOS/Linux):
        WANDB_MODE=disabled python -m src.training.tune_convlstm --variant bilstm --quick --n-trials 1
"""

import argparse
from datetime import datetime, timezone
import json
import os
import time
from dataclasses import asdict, dataclass
import numpy as np
import optuna
import torch
import wandb
from torch.utils.data import DataLoader
from sklearn.preprocessing import StandardScaler
from ..models.bushfire.ts_convlstm_forecaster import ForecasterConfig, MultivariateTSForecaster
from ..evaluation.metrics import compute_metrics, find_best_threshold, flatten_valid, persistence_predictions
from .ts_convlstm_forecaster_train import (
    DATA_PATH,
    LABEL_PATH,
    LABEL_CACHE,
    FEATURES,
    HORIZON,
    DEVICE,
    GriddedTimeSeriesDataset,
    MaskedTverskyLoss,
    MaskedFocalLoss,
    load_and_format_gridded_data,
    load_and_format_label_grid,
    train_one_epoch,
    evaluate,
    predict,
)

N_TRIALS = 10
MAX_EPOCHS = 40
MIN_EPOCHS = 25
PATIENCE = 10
# --quick: just enough epochs to check the pipeline end to end, not to tune
QUICK_MAX_EPOCHS = 2
QUICK_MIN_EPOCHS = 1
QUICK_PATIENCE = 1
VARIANTS = ("baseline", "bilstm", "biconvlstm", "attention")
LOSSES = ("tversky", "focal", "bce")
WANDB_PROJECT = "firefusion-bushfire-tuning"


@dataclass
class TrialConfig:
    """
    Settings for one tuning trial: what to train and how to train it.

    Defaults match the T3 tuning plan's fixed values and the current defaults
    in ForecasterConfig and the loss classes, so only the tuned settings need
    to be passed in.
    """
    # What to train
    variant: str = "baseline"           # "baseline", "bilstm", "biconvlstm" or "attention"
    loss: str = "tversky"               # "tversky", "focal" or "bce" (weighted BCE)

    # Tuned for every variant
    learning_rate: float = 1e-3
    batch_size: int = 4

    # Loss settings (only the chosen loss's setting is tuned)
    tversky_alpha: float = 0.3          # beta is always 1 - alpha
    focal_gamma: float = 2.0            # weighted BCE always uses gamma = 0
    focal_alpha: float = 0.85           # also weighted BCE's alpha

    # Variant settings (only the chosen variant's setting is tuned)
    bilstm_hidden_size: int = 8
    biconvlstm_hidden_size: int = 8
    footprint: int = 7

    # Fixed during tuning
    input_steps: int = 30
    hidden_size_1: int = 32
    hidden_size_2: int = 16
    dropout: float = 0.2
    seed: int = 42                      # same for every trial, so score differences come from the settings

    # Stopping rules: the T3 plan's values by default
    max_epochs: int = MAX_EPOCHS
    min_epochs: int = MIN_EPOCHS
    patience: int = PATIENCE


def prepare_data():
    """Load, split, and scale the data once, shared across all trials."""
    grid_cache = "src/data/bushfire/data_grid_cache.npy"
    # Delete this cache after any change to the weather data or FEATURES: it's loaded whenever it exists, so the change would be silently ignored
    if os.path.exists(grid_cache):
        data_grid = np.load(grid_cache)
    else:
        data_grid = load_and_format_gridded_data(DATA_PATH, feature_cols=FEATURES)
        np.save(grid_cache, data_grid)

    n_timesteps, h, w, n_features = data_grid.shape
    valid_mask = ~np.all(np.isnan(data_grid), axis=(0, -1))

    # Delete LABEL_CACHE after any change to how labels are built: it's loaded whenever it exists, so the change would be silently ignored
    if os.path.exists(LABEL_CACHE):
        label_grid = np.load(LABEL_CACHE)
    else:
        label_grid = load_and_format_label_grid(LABEL_PATH, DATA_PATH, (h, w))
        np.save(LABEL_CACHE, label_grid)

    split_idx = int(len(data_grid) * 0.9)
    val_split_idx = int(split_idx * 0.85)

    train_grid, val_grid = data_grid[:val_split_idx], data_grid[val_split_idx:split_idx]
    train_labels, val_labels = label_grid[:val_split_idx], label_grid[val_split_idx:split_idx]

    scaler = StandardScaler()
    train_flat = train_grid.reshape(-1, n_features)
    scaler.fit(train_flat[~np.all(np.isnan(train_flat), axis=1)])

    def scale_and_fill(grid):
        flat = scaler.transform(grid.reshape(-1, n_features))
        flat[np.isnan(flat)] = 0.0
        return flat.reshape(grid.shape)

    train_input = np.concatenate([scale_and_fill(train_grid), train_labels], axis=-1)
    val_input = np.concatenate([scale_and_fill(val_grid), val_labels], axis=-1)

    return {
        "train_input": train_input, "train_labels": train_labels,
        "val_input": val_input, "val_labels": val_labels,
        "n_features": n_features,
        "valid_mask_tensor": torch.tensor(valid_mask, dtype=torch.bool),
    }


def persistence_f2(data, input_steps):
    """
    F2 of the persistence baseline on the validation split: the bar each trial must beat.

    Persistence predicts that a cell burning at the last input timestep is
    still burning at the target timestep. It only predicts 0 or 1, so it is
    compared on F2 rather than PR-AUC.

    Inputs:
        data (dict): output of prepare_data()
        input_steps (int): must match the trials' input_steps, so both are scored on the same windows

    Outputs:
        float or None: validation F2, or None if the split has only one class
    """
    y_true, y_pred = persistence_predictions(data["val_labels"], input_steps=input_steps, horizon=HORIZON)
    y_true, y_pred = flatten_valid(y_true, y_pred, data["valid_mask_tensor"].numpy())
    return compute_metrics(y_true, y_pred, threshold=0.5)["f2"]


def build_model_config(cfg, n_features):
    """
    Build the ForecasterConfig for the variant named in cfg.variant.

    Inputs:
        cfg (TrialConfig): settings for this run
        n_features (int): number of weather features, before the label channel is added

    Outputs:
        ForecasterConfig: model settings for MultivariateTSForecaster
    """
    if cfg.variant not in VARIANTS:
        raise ValueError(f"Unknown variant {cfg.variant!r}. Choose from {VARIANTS}.")

    return ForecasterConfig(
        input_channels=n_features + 1,
        horizon=HORIZON,
        output_channels=1,
        hidden_size_1=cfg.hidden_size_1,
        hidden_size_2=cfg.hidden_size_2,
        dropout=cfg.dropout,
        # Always pass attention: ForecasterConfig defaults to "patchwise", so leaving it out adds attention to every variant
        attention="patchwise" if cfg.variant == "attention" else "none",
        footprint=cfg.footprint,
        use_bilstm=cfg.variant == "bilstm",
        bilstm_hidden_size=cfg.bilstm_hidden_size,
        use_biconvlstm=cfg.variant == "biconvlstm",
        biconvlstm_hidden_size=cfg.biconvlstm_hidden_size,
    )


def build_criterion(cfg, valid_mask):
    """
    Build the loss named in cfg.loss.

    Inputs:
        cfg (TrialConfig): settings for this run
        valid_mask (torch.Tensor): [H, W] boolean, True where cells count towards the loss

    Outputs:
        nn.Module: the loss, not yet moved to DEVICE
    """
    if cfg.loss == "tversky":
        return MaskedTverskyLoss(valid_mask, alpha=cfg.tversky_alpha, beta=1 - cfg.tversky_alpha)
    if cfg.loss == "focal":
        return MaskedFocalLoss(valid_mask, alpha=cfg.focal_alpha, gamma=cfg.focal_gamma)
    if cfg.loss == "bce":
        # Keep gamma=0: that is what turns focal loss into weighted BCE, so passing cfg.focal_gamma here would make it focal loss
        return MaskedFocalLoss(valid_mask, alpha=cfg.focal_alpha, gamma=0.0)
    raise ValueError(f"Unknown loss {cfg.loss!r}. Choose from {LOSSES}.")


def suggest_config(trial, variant, loss):
    """
    Choose one trial's settings from the T3 plan's search space.

    Learning rate and batch size are tuned for every run. On top of those,
    only the chosen loss's setting and the chosen variant's setting are tuned.
    Everything else keeps its TrialConfig default.

    Inputs:
        trial (optuna.Trial): the trial choosing the settings
        variant (str): one of VARIANTS
        loss (str): one of LOSSES

    Outputs:
        TrialConfig: settings for this trial
    """
    cfg = TrialConfig(
        variant=variant,
        loss=loss,
        learning_rate=trial.suggest_float("learning_rate", 3e-4, 3e-3, log=True),
        batch_size=trial.suggest_categorical("batch_size", [2, 4, 8]),
    )

    if loss == "tversky":
        cfg.tversky_alpha = trial.suggest_float("tversky_alpha", 0.2, 0.5)
    elif loss == "focal":
        cfg.focal_gamma = trial.suggest_float("focal_gamma", 1.0, 3.0, step=1.0)
    elif loss == "bce":
        cfg.focal_alpha = trial.suggest_float("focal_alpha", 0.75, 0.95)

    if variant == "bilstm":
        cfg.bilstm_hidden_size = trial.suggest_categorical("bilstm_hidden_size", [4, 8, 16])
    elif variant == "biconvlstm":
        cfg.biconvlstm_hidden_size = trial.suggest_categorical("biconvlstm_hidden_size", [4, 8, 16])
    elif variant == "attention":
        cfg.footprint = trial.suggest_categorical("footprint", [5, 7])

    return cfg


def train_and_evaluate(cfg, data, on_epoch_end=None):
    """
    Train one model with the given settings and score it on the validation split.

    Knows nothing about Optuna or W&B, so the same function can be used for
    tuning and for final training. Progress is passed to on_epoch_end, if
    given, after every epoch. The test split is never used.

    Each epoch is scored on validation PR-AUC, which can be compared across
    losses, unlike the loss value itself.

    Inputs:
        cfg (TrialConfig): settings for this run
        data (dict): output of prepare_data()
        on_epoch_end (callable, optional): called as on_epoch_end(epoch, metrics)
            after every epoch, where metrics is a dict of that epoch's values

    Outputs:
        dict: best_val_pr_auc, the epoch it was reached (best_epoch), the
            F2 and threshold at that epoch (best_f2, best_threshold), and the
            full compute_metrics() output at that epoch (best_scores)
    """
    # Seed before building the model and loaders: weight init and batch shuffling both draw from these generators
    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)

    train_ds = GriddedTimeSeriesDataset(data["train_input"], data["train_labels"], cfg.input_steps, HORIZON)
    val_ds = GriddedTimeSeriesDataset(data["val_input"], data["val_labels"], cfg.input_steps, HORIZON)

    if len(train_ds) == 0 or len(val_ds) == 0:
        raise ValueError(f"Not enough timesteps for input_steps={cfg.input_steps}.")

    train_loader = DataLoader(train_ds, batch_size=cfg.batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=cfg.batch_size, shuffle=False)

    model_config = build_model_config(cfg, data["n_features"])
    model = MultivariateTSForecaster(model_config).to(DEVICE)
    criterion = build_criterion(cfg, data["valid_mask_tensor"]).to(DEVICE)
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.learning_rate)

    valid_mask = data["valid_mask_tensor"].numpy()

    # Start at -inf and compare with > because higher PR-AUC is better (flip both if scoring on a loss)
    best_val_pr_auc = float("-inf")
    best_epoch = 0
    best_f2 = None
    best_threshold = None
    best_scores = None
    patience_counter = 0
    for epoch in range(1, cfg.max_epochs + 1):
        train_loss = train_one_epoch(model, train_loader, criterion, optimizer, DEVICE)
        val_loss = evaluate(model, val_loader, criterion, DEVICE)

        # Unpack predict() as (y_prob, y_true): it returns probabilities first, but metrics.py takes labels first
        y_prob, y_true = predict(model, val_loader, DEVICE)
        y_true, y_prob = flatten_valid(y_true, y_prob, valid_mask)
        threshold, _ = find_best_threshold(y_true, y_prob)
        scores = compute_metrics(y_true, y_prob, threshold)
        if scores["degenerate"]:
            raise ValueError("Validation split has only one class, so PR-AUC is undefined.")
        val_pr_auc = scores["pr_auc"]

        # See the -inf note above
        if val_pr_auc > best_val_pr_auc:
            best_val_pr_auc = val_pr_auc
            best_epoch = epoch
            best_f2 = scores["f2"]
            best_threshold = threshold
            best_scores = scores
            patience_counter = 0
        else:
            patience_counter += 1

        if on_epoch_end is not None:
            on_epoch_end(epoch, {
                "train_loss": train_loss,
                "val_loss": val_loss,
                "val_pr_auc": val_pr_auc,
                "val_f2": scores["f2"],
                "best_val_pr_auc": best_val_pr_auc,
            })

        if epoch >= cfg.min_epochs and patience_counter >= cfg.patience:
            break

    return {
        "best_val_pr_auc": best_val_pr_auc,
        "best_epoch": best_epoch,
        "best_f2": best_f2,
        "best_threshold": best_threshold,
        "best_scores": best_scores,
    }


def objective(trial, data, variant, loss, group, bar_f2, quick):
    """
    Run one Optuna trial and track it as one W&B run.

    Inputs:
        trial (optuna.Trial): the trial choosing the settings
        data (dict): output of prepare_data()
        variant (str): one of VARIANTS
        loss (str): one of LOSSES
        group (str): W&B group for this study, so its trials appear together
        bar_f2 (float or None): persistence F2, stored with each run for comparison
        quick (bool): if True, use the short stopping rules from --quick

    Outputs:
        float: best validation PR-AUC of the trial
    """
    cfg = suggest_config(trial, variant, loss)
    # Apply --quick before wandb.init: config=asdict(cfg) is uploaded there, so changing cfg afterwards would log the plan's stopping rules for a 2-epoch run
    if quick:
        cfg.max_epochs = QUICK_MAX_EPOCHS
        cfg.min_epochs = QUICK_MIN_EPOCHS
        cfg.patience = QUICK_PATIENCE

    run = wandb.init(
        project=WANDB_PROJECT,
        group=group,
        name=f"trial-{trial.number}",
        config={**asdict(cfg), "data_path": DATA_PATH, "label_path": LABEL_PATH, "features": FEATURES},
        tags=["quick"] if quick else None,
    )
    run.summary["persistence_f2"] = bar_f2
    start = time.time()
    end_reason = "failed"

    try:
        def on_epoch_end(epoch, metrics):
            run.log(metrics, step=epoch)
            # Report the same metric that objective returns (PR-AUC), or pruning and ranking will disagree
            trial.report(metrics["val_pr_auc"], epoch)
            if trial.should_prune():
                raise optuna.TrialPruned()

        result = train_and_evaluate(cfg, data, on_epoch_end=on_epoch_end)
        end_reason = "completed"
        run.summary.update(result)
        trial.set_user_attr("best_f2", result["best_f2"])
        trial.set_user_attr("best_epoch", result["best_epoch"])
        trial.set_user_attr("best_threshold", result["best_threshold"])
        return result["best_val_pr_auc"]
    except optuna.TrialPruned:
        end_reason = "pruned"
        raise
    finally:
        run.summary["end_reason"] = end_reason
        run.summary["runtime_min"] = (time.time() - start) / 60
        # Always finish the run here: if a pruned or crashed trial leaves it open, wandb.init returns that same run, and the next trial logs into it
        run.finish()


def parse_args():
    """Read the variant, loss and number of trials from the command line."""
    parser = argparse.ArgumentParser(description="Tune one ConvLSTM variant with Optuna.")
    parser.add_argument("--variant", choices=VARIANTS, default="baseline", help="model variant to tune")
    parser.add_argument("--loss", choices=LOSSES, default="tversky", help="loss to train with")
    parser.add_argument("--n-trials", type=int, default=N_TRIALS, help="number of trials in the study")
    parser.add_argument("--quick", action="store_true", help="2 epochs per trial, to check the pipeline end to end")
    return parser.parse_args()


def main():
    args = parse_args()
    print("Using device:", DEVICE)
    print(f"Tuning variant={args.variant}, loss={args.loss}, trials={args.n_trials}, quick={args.quick}")
    data = prepare_data()

    # Use the trials' input_steps: a different value would score persistence on different windows
    bar_f2 = persistence_f2(data, input_steps=TrialConfig().input_steps)
    print("Persistence F2 (bar to beat):", bar_f2)

    # Stamp the group in UTC: the laptop and GCP use different time zones, so local time would sort studies out of order
    started = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    group = f"{args.variant}-{args.loss}-{started}"

    # Keep "maximize" while scoring on PR-AUC: "minimize" would silently search for the worst settings
    study = optuna.create_study(
        study_name=group,
        direction="maximize",
        sampler=optuna.samplers.TPESampler(n_startup_trials=5, seed=42),
        pruner=optuna.pruners.MedianPruner(n_warmup_steps=MIN_EPOCHS),
    )
    study.optimize(
        lambda trial: objective(trial, data, args.variant, args.loss, group, bar_f2, args.quick),
        n_trials=args.n_trials,
    )

    print("\nBest val PR-AUC:", study.best_value)
    print("Best params:")
    for k, v in study.best_params.items():
        print(f"  {k}: {v}")

    best = study.best_trial.user_attrs
    print(f"Best trial F2: {best['best_f2']} at epoch {best['best_epoch']} (threshold {best['best_threshold']})")

    # Don't save --quick results: a 2-epoch study's best params look like a real study's, and could be picked for final training by mistake
    if args.quick:
        print("Quick run: best params not saved.")
        return

    # Keep the study name in the file name: a fixed name would silently overwrite the previous study of this variant and loss
    out_path = f"src/models/bushfire/checkpoints/optuna_best_params_{group}.json"
    with open(out_path, "w") as f:
        json.dump({
            "study": group,
            "variant": args.variant,
            "loss": args.loss,
            "value": study.best_value,
            "params": study.best_params,
            "best_f2": best["best_f2"],
            "best_epoch": best["best_epoch"],
            "best_threshold": best["best_threshold"],
            "persistence_f2": bar_f2,
        }, f, indent=2)
    print("Saved best params to", out_path)


if __name__ == "__main__":
    main()
