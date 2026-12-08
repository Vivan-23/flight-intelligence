FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FLIGHT_INTELLIGENCE_ROOT=/app \
    PYTHONPATH=/app/notebooks/v6_simulation

WORKDIR /app

COPY requirements.worker.txt ./
# Install the CPU wheel explicitly to avoid downloading CUDA libraries.
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.11.0+cpu
RUN pip install -r requirements.worker.txt

COPY notebooks/trajectory_generation_v5_realtime_live.ipynb /app/notebooks/
COPY notebooks/v6_simulation /app/notebooks/v6_simulation

ENTRYPOINT ["python", "/app/notebooks/v6_simulation/run_v6.py"]
CMD ["--week", "1", "--flights", "5", "--realtime-ticks", "0"]
