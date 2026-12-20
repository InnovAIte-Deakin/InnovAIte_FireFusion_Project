FROM python:3.14-slim

WORKDIR /code

COPY backend/aggregator-api/requirements.txt /code/requirements.txt

RUN pip install --no-cache-dir --upgrade -r /code/requirements.txt

RUN useradd --create-home --shell /usr/sbin/nologin appuser

COPY backend/aggregator-api/app /code/app
COPY backend/shared /code/shared

COPY ai-modelling/src/models/bushfire/checkpoints/convlstm_grid_axes.npz /code/models/
COPY ai-modelling/src/models/bushfire/checkpoints/convlstm_historical_2021_mask.txt /code/models/

RUN chown -R appuser:appuser /code

USER appuser

EXPOSE 8080

CMD ["fastapi", "run", "app/main.py", "--port", "8080"]