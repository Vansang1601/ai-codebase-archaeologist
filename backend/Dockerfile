# Multi-stage non-root Dockerfile cho Production & Docker Compose
FROM python:3.11-slim AS builder
WORKDIR /wheels
COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels/pkg -r requirements.txt

FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app

# Tạo user không có quyền root để tăng bảo mật
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --shell /bin/bash appuser

COPY --from=builder /wheels/pkg /wheels/pkg
RUN pip install --no-cache-dir --no-index --find-links=/wheels/pkg /wheels/pkg/* && rm -rf /wheels

COPY pytest.ini .
COPY app ./app
COPY migrations/V006__repository_scope.sql ./migrations/
COPY tests ./tests
RUN chown -R appuser:appuser /app

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
