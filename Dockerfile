# Multi-stage production Dockerfile for JURISAI

FROM python:3.12-slim AS builder

WORKDIR /build
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_ENV=production \
    PORT=5000

RUN groupadd --system jurisai && useradd --system --gid jurisai --create-home jurisai

WORKDIR /app
COPY --from=builder /install /usr/local
COPY . /app

RUN mkdir -p /app/instance /app/uploads /app/reports /app/logs \
    && chown -R jurisai:jurisai /app

USER jurisai

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"5000\")}/api/health', timeout=3)" || exit 1

CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:application"]
