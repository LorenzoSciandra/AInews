# Immagine unica per sito, worker e scheduler.
# Non provata in questo ambiente (Docker non installato): vedi README, sezione «Docker Compose».
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
RUN uv sync --frozen --no-dev --extra social --no-install-project \
    && playwright install --with-deps chromium --only-shell

COPY . .
RUN useradd --system --uid 10001 --home /app ainews \
    && DJANGO_SECRET_KEY=solo-per-collectstatic python manage.py collectstatic --noinput \
    && mkdir -p /app/.runtime/social && chown -R ainews /app/.runtime
USER ainews

EXPOSE 8000
ENTRYPOINT ["/app/scripts/docker-entrypoint.sh"]
CMD ["web"]
