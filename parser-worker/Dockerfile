FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates unar && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
COPY parser-worker/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY parser-worker/pytest.ini .
COPY parser-worker/worker ./worker
COPY parser-worker/tests ./tests
COPY backend/app/flow_graph.py backend/app/static_features.py ./backend/app/
CMD ["python", "-m", "worker.main"]
