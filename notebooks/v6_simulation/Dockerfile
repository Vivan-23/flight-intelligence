FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FLIGHT_INTELLIGENCE_ROOT=/app \
    PYTHONPATH=/app/notebooks/v6_simulation

WORKDIR /app

COPY requirements.worker.txt ./
# Install CUDA PyTorch first. requirements.worker.txt intentionally omits
# torch so no dependency can replace this build with a CPU-only wheel.
RUN pip install --index-url https://download.pytorch.org/whl/cu128 torch==2.11.0+cu128
RUN pip install -r requirements.worker.txt

COPY notebooks/trajectory_generation_v5_realtime_live.ipynb /app/notebooks/
COPY notebooks/v6_simulation /app/notebooks/v6_simulation

ENTRYPOINT ["python", "/app/notebooks/v6_simulation/run_v6.py"]
CMD ["--week", "1", "--flights", "5", "--realtime-ticks", "0"]
