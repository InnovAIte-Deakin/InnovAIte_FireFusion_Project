FROM python:3.11-slim

WORKDIR /app

# Install existing Model API dependencies.
COPY backend/model-api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install CPU-only PyTorch for ConvLSTM inference.
RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu \
    'torch>=2.6,<3'

RUN useradd --create-home --shell /usr/sbin/nologin appuser

# Existing Model API and shared backend code.
COPY backend/model-api/app/ ./app/
COPY backend/model-api/src/ ./src/
COPY backend/shared/ ./shared/

# Actual ConvLSTM architecture and its Python package.
COPY ai-modelling/src/models/bushfire/*.py ./src/models/bushfire/

# Trained checkpoint and matching scaler.
COPY ai-modelling/src/models/bushfire/checkpoints/convlstm_forecaster.pth ./models/bushfire/
COPY ai-modelling/src/models/bushfire/checkpoints/convlstm_scaler.json ./models/bushfire/
COPY ai-modelling/src/models/bushfire/checkpoints/convlstm_grid_axes.npz ./models/bushfire/
COPY ai-modelling/src/models/bushfire/checkpoints/convlstm_historical_2021_mask.txt ./models/bushfire/

ENV PYTHONPATH="/app"
ENV CONVLSTM_MODEL_PATH="/app/models/bushfire/convlstm_forecaster.pth"
ENV CONVLSTM_SCALER_PATH="/app/models/bushfire/convlstm_scaler.json"
ENV CONVLSTM_GRID_AXES_PATH="/app/models/bushfire/convlstm_grid_axes.npz"

RUN chown -R appuser:appuser /app

USER appuser

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
