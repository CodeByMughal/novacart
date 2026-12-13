# Dockerfile - order-service
# Same pattern as catalog-service (read that file for the full explanation of each line).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first so this layer is cached between builds.
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --default-timeout=300 --retries=10 -r requirements.txt

# Code last.
COPY . .

# Never run as root.
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000

# CATALOG_URL and DATABASE_URL are NOT set here on purpose:
# they are given at run time by docker-compose or the Kubernetes Deployment.
# Same image, different environments -> that is the point of a container.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
