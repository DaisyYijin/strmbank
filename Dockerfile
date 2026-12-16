FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STRMBANK_HOST=0.0.0.0 \
    STRMBANK_WEB_PORT=6060 \
    STRMBANK_GATEWAY_PORT=6086 \
    STRMBANK_CONFIG_DIR=/app/config \
    STRMBANK_MEDIA_ROOT=/app/media \
    STRMBANK_SOURCE_ROOT=/app/source \
    STRMBANK_LOGO_DIR=/app/logo \
    STRMBANK_BACKUP_DIR=/app/backups

WORKDIR /app

RUN apk add --no-cache su-exec tzdata \
    && addgroup -S -g 1000 strmbank \
    && adduser -S -D -H -u 1000 -G strmbank strmbank \
    && mkdir -p /app/config /app/media /app/source /app/logo /app/backups \
    && chown -R strmbank:strmbank /app/config /app/media /app/source /app/logo /app/backups

COPY --chown=strmbank:strmbank app /app/app
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

EXPOSE 6060 6086
VOLUME ["/app/config", "/app/media", "/app/logo", "/app/backups"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=12s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:6060/healthz', timeout=3)"

STOPSIGNAL SIGTERM
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["python", "-u", "-m", "app.main"]
