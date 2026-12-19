import os
import sys
import joblib
import numpy as np

BASE = os.path.expanduser("~/Downloads")

WEATHER_PATH = os.path.join(
    BASE, "firefusion_convlstm_weather_grid.npy"
)
FIRE_PATH = os.path.join(
    BASE, "firefusion_convlstm_fire_grid.npy"
)
SCALER_PATH = (
    "ai-modelling/src/models/bushfire/checkpoints/convlstm_scaler.pkl"
)
OUTPUT_PATH = os.path.join(
    BASE, "firefusion_convlstm_input_tensor.npy"
)

print("Loading weather grid...")
weather = np.load(WEATHER_PATH, mmap_mode="r")

print("Loading fire grid...")
fire = np.load(FIRE_PATH, mmap_mode="r")

bundle = joblib.load(SCALER_PATH)
scaler = bundle["scaler"]

expected_shape = (3372, 142, 200, 7)

if weather.shape != expected_shape:
    sys.exit(f"Unexpected weather shape: {weather.shape}")

if fire.shape != (3372, 142, 200, 1):
    sys.exit(f"Unexpected fire shape: {fire.shape}")

if bundle["input_steps"] != 30 or bundle["horizon"] != 1:
    sys.exit("Checkpoint input window configuration mismatch.")

if tuple(bundle["grid_shape"]) != (142, 200):
    sys.exit("Checkpoint grid dimensions mismatch.")

if scaler.n_features_in_ != 7:
    sys.exit("Scaler must contain exactly seven weather features.")

means = scaler.mean_.astype(np.float32)
scales = scaler.scale_.astype(np.float32)

print("\nCheckpoint configuration:")
print("Input steps:", bundle["input_steps"])
print("Horizon:", bundle["horizon"])
print("Grid:", bundle["grid_shape"])
print("Fire threshold:", bundle["fire_threshold"])
print("Weather channels:", len(bundle["weather_features"]))

print("\nCreating combined inference tensor...")

output = np.lib.format.open_memmap(
    OUTPUT_PATH,
    mode="w+",
    dtype=np.float32,
    shape=(3372, 142, 200, 8),
)

chunk_size = 8

for start in range(0, weather.shape[0], chunk_size):
    end = min(start + chunk_size, weather.shape[0])

    # Copy only this time chunk into RAM.
    chunk = np.array(weather[start:end], dtype=np.float32)

    # Match the original training preprocessing:
    # StandardScaler transform, followed by NaN replacement.
    chunk = (chunk - means) / scales
    chunk[np.isnan(chunk)] = 0.0
    chunk[np.isinf(chunk)] = 0.0

    fire_chunk = np.asarray(fire[start:end], dtype=np.float32)

    if not np.isin(fire_chunk, [0.0, 1.0]).all():
        sys.exit(f"Non-binary fire labels detected in rows {start}:{end}")

    # Eight channels: seven scaled weather features + is_burning.
    output[start:end, :, :, :7] = chunk
    output[start:end, :, :, 7:8] = fire_chunk

    print(f"Processed timesteps {start}:{end}")

output.flush()

print("\n========== VALIDATION ==========")
print("Output:", OUTPUT_PATH)
print("Shape:", output.shape)
print("Dtype:", output.dtype)
print("Size (GB):", round(os.path.getsize(OUTPUT_PATH) / 1e9, 3))

print("Expected channels:", bundle["input_channel_order"])
print("NaN values:", int(np.isnan(output).sum()))
print("Infinite values:", int(np.isinf(output).sum()))

print("Fire channel values:", np.unique(output[:, :, :, 7]))

print("\n========== LATEST INFERENCE WINDOW ==========")

latest = output[-30:]

print("Window shape:", latest.shape)
print("Weather minimum:", float(np.min(latest[:, :, :, :7])))
print("Weather maximum:", float(np.max(latest[:, :, :, :7])))
print("Fire-positive cells:", int(latest[:, :, :, 7].sum()))

print("\nPreprocessing completed.")
