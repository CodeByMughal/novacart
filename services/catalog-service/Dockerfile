# =====================================================================
#  Dockerfile - catalog-service
#  A Dockerfile is a recipe. Each instruction adds a LAYER to the image.
#  Docker caches layers, so ORDER MATTERS: put things that change rarely
#  (OS, dependencies) at the top and things that change often (your code)
#  at the bottom. Then a code change rebuilds only the last few layers.
# =====================================================================

# 1) BASE IMAGE
#    "slim" = Debian with only the essentials (~45 MB compressed vs ~350 MB
#    for the full python:3.12 image). Smaller image = faster push, pull,
#    and pod start-up in Kubernetes, and fewer packages with security bugs.
FROM python:3.12-slim

# 2) ENVIRONMENT SETTINGS FOR PYTHON
#    PYTHONDONTWRITEBYTECODE=1  -> no .pyc files cluttering the image
#    PYTHONUNBUFFERED=1         -> print() shows up immediately in `docker logs`
#                                  and `kubectl logs` (no output buffering)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 3) WORKING DIRECTORY
#    Every later command runs inside /app (created if missing).
WORKDIR /app

# 4) DEPENDENCIES FIRST (the caching trick)
#    Copy ONLY requirements.txt, then install. As long as requirements.txt
#    does not change, Docker reuses this layer and skips pip install entirely,
#    even if you edit main.py a hundred times.
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --default-timeout=300 --retries=10 -r requirements.txt
#    --no-cache-dir: don't keep pip's download cache inside the image (smaller).

# 5) APPLICATION CODE (changes often, so it comes last)
#    .dockerignore stops tests/, .venv/ and reports/ from being copied.
COPY . .

# 6) RUN AS A NON-ROOT USER
#    By default containers run as root. If someone breaks into the app,
#    root inside the container is a much bigger problem. Create a normal
#    user and switch to it.
RUN useradd --create-home --uid 10001 appuser
USER appuser

# 7) DOCUMENT THE PORT
#    EXPOSE does not open anything by itself; it documents which port the
#    app listens on. Kubernetes' containerPort and Service must match it.
EXPOSE 8000

# 8) START COMMAND
#    uvicorn serves the FastAPI app. --host 0.0.0.0 is essential: 127.0.0.1
#    would only accept connections from inside the container itself.
#    Exec form ["...", "..."] makes uvicorn PID 1, so it receives the
#    SIGTERM that Kubernetes sends and shuts down cleanly during rollouts.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
