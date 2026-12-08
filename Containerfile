# Imagen de Transcripción: FastAPI + faster-whisper (CPU). PyAV ya trae los códecs, no hace falta ffmpeg.
# Construir: podman build --format docker -t transcripcion:latest .
FROM docker.io/library/python:3.12-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --python /usr/local/bin/python3

COPY app ./app
COPY static ./static

RUN useradd --uid 10001 --user-group --no-create-home --home-dir /app --shell /usr/sbin/nologin transcripcion \
    && mkdir -p /modelos /tmp/subidas \
    && chown transcripcion /modelos /tmp/subidas

USER transcripcion
ENV PATH=/opt/venv/bin:$PATH \
    HF_HOME=/modelos \
    DIR_SUBIDAS=/tmp/subidas

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/', timeout=4)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
