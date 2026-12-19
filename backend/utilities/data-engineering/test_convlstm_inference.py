import os
import sys
import json
import numpy as np
import torch

sys.path.insert(0, "ai-modelling/src")

from models.bushfire.ts_convlstm_forecaster import MultivariateTSForecaster

BASE = os.path.expanduser("~/Downloads")

INPUT_PATH = os.path.join(
    BASE, "firefusion_convlstm_input_tensor.npy"
)

MODEL_PATH = (
    "ai-modelling/src/models/bushfire/checkpoints/"
    "convlstm_forecaster.pth"
)

SCALER_PATH = (
    "ai-modelling/src/models/bushfire/checkpoints/"
    "convlstm_scaler.pkl"
)

AXES_PATH = (
    "ai-modelling/src/models/bushfire/checkpoints/"
    "convlstm_grid_axes.npz"
)

OUTPUT_PATH = os.path.join(
    BASE, "firefusion_convlstm_predictions.npy"
)

import joblib

print("Loading input tensor...")
data = np.load(INPUT_PATH, mmap_mode="r")

print("Loading checkpoint...")
model = MultivariateTSForecaster.load(
    MODEL_PATH,
    map_location="cpu"
)
model.eval()

bundle = joblib.load(SCALER_PATH)
threshold = float(bundle["fire_threshold"])

print("Model threshold:", threshold)
print("Model input channels:", model.input_channels)
print("Model horizon:", model.horizon)

if model.input_channels != 8 or model.horizon != 1:
    raise RuntimeError("Checkpoint architecture mismatch.")

# Latest 30 observations, matching the training window convention.
window = np.array(data[-30:], dtype=np.float32)
x = torch.from_numpy(window).unsqueeze(0)

print("Inference input:", tuple(x.shape))

print("\nRunning actual ConvLSTM inference...")

with torch.inference_mode():
    probabilities = model.predict(x)

probabilities = probabilities.cpu().numpy()[0, 0, :, :, 0]

np.save(OUTPUT_PATH, probabilities)

axes = np.load(AXES_PATH)
lats = axes["lats"]
lons = axes["lons"]

predicted = probabilities >= threshold

print("\n========== PREDICTION RESULTS ==========")
print("Probability grid:", probabilities.shape)
print("Minimum probability:", float(probabilities.min()))
print("Maximum probability:", float(probabilities.max()))
print("Mean probability:", float(probabilities.mean()))
print("Selected threshold:", threshold)
print("Predicted high-risk cells:", int(predicted.sum()))

print("\n========== TOP 10 PREDICTIONS ==========")

flat_indices = np.argsort(probabilities.ravel())[-10:][::-1]

for index in flat_indices:
    row, col = np.unravel_index(index, probabilities.shape)

    print({
        "grid_row": int(row),
        "grid_col": int(col),
        "latitude": float(lats[row]),
        "longitude": float(lons[col]),
        "probability": float(probabilities[row, col]),
        "above_threshold": bool(predicted[row, col]),
    })

print("\nPrediction saved:", OUTPUT_PATH)
print("Actual trained ConvLSTM inference completed.")
