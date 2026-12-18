# Misinformation NLP Module

## Overview

This folder contains the DeBERTa-based natural language processing models used for bushfire misinformation detection in FireFusion.

The active module supports:

- Binary misinformation classification with a single-task DeBERTa checkpoint.
- Multi-task classification with a shared DeBERTa encoder and separate misinformation, urgency, and humanitarian heads.
- Dataset loading, tokenization, model checkpoint loading, inference, and evaluation.

The classifier supports emergency monitoring and decision support; predictions should be checked against authoritative emergency-service information.

## Folder structure

| File | Purpose |
|---|---|
| `README.md` | Module overview and onboarding guide |
| `deberta.py` | Dataset utilities, single-task and multi-task DeBERTa model definitions, checkpoint helpers, and inference |
| `labels.py` | Canonical urgency and humanitarian label encodings |
| `deberta_evaluate.py` | Evaluation script for a trained single-task DeBERTa checkpoint |
| `checkpoints/` | Local trained model checkpoints |

Training scripts are located in [`src/training/`](../../training/), including `deberta_train.py` and `deberta_multitask_train.py`.

## Module architecture

```text
Social media post text
        ↓
Tokenization
        ↓
DeBERTa encoder
        ↓
Classification head(s)
        ↓
Predicted class, confidence and class probabilities
```

The default backbone is `microsoft/deberta-v3-large`.

- A single-task classifier predicts misinformation only. The default binary labels are `non_misinformation` (0) and `misinformation` (1).
- A multi-task classifier predicts its configured task heads. The default misinformation labels are `FALSE` (0, misinformation) and `TRUE` (1, truthful), alongside urgency and humanitarian relevance/category labels defined in `labels.py`.

Use the selected checkpoint's label mapping when interpreting or comparing predictions; numeric IDs are not necessarily equivalent between checkpoint types.

## Main features

### Dataset utilities

- CSV and JSON dataset loading
- Column and label validation
- PyTorch dataset wrapper, tokenization and batch collation

### Model utilities

- Create and load single-task classifiers.
- Train models using the scripts in `src/training/`.
- Save and load multi-task checkpoints.
- Run single-task inference with `classify_text()` or multi-task inference with `classify_multitask()`.

### Prediction output

Each available task returns a predicted label ID, label, confidence and class probabilities. See the [API documentation](../../../api/README.md) for the request and response contract and the [demo documentation](../../../demo/README.md) for the Streamlit interface.

## Setup and evaluation

Install dependencies from the repository root:

```bash
pip install -r ai-modelling/requirements.txt
```

From the `ai-modelling` directory, view the single-task evaluation options:

```bash
python -m src.models.misinformation.deberta_evaluate --help
```

Use only labelled evaluation data and the correct checkpoint mapping when reporting performance.
