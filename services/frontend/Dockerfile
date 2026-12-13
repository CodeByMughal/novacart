# Dockerfile - frontend (Flask)
# Same layering pattern as catalog-service. The new idea here is GUNICORN.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --default-timeout=300 --retries=10 -r requirements.txt

COPY . .

RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 5000

# Flask's built-in server (`flask run`) is for development only.
# gunicorn is a production web server.
#   --workers 1 --threads 4 : one process, four threads.
#   We keep ONE process per container on purpose: to handle more traffic we
#   add more PODS (Kubernetes replicas / HPA), not more processes per pod.
#   That keeps CPU per pod predictable, which is what the HPA measures.
#   --access-logfile -      : request logs go to stdout -> `kubectl logs`.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--access-logfile", "-", "app:app"]
