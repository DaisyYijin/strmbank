FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STRMBANK_HOST=0.0.0.0 \
    STRMBANK_WEB_PORT=6060 \
    STRMBANK_GATEWAY_PORT=6086 \
    STRMBANK_CONFIG_DIR=/app/config \
    STRMBANK_MEDIA_ROOT=/app/media \
    STRMBANK_LOGO_DIR=/app/logo

WORKDIR /app

RUN apk add --no-cache su-exec tzdata libstdc++ \
    && addgroup -S -g 1000 strmbank \
    && adduser -S -D -H -u 1000 -G strmbank strmbank \
    && mkdir -p /app/config /app/media /app/logo \
    && chown -R strmbank:strmbank /app/config /app/media /app/logo

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY --chown=strmbank:strmbank app /app/app
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

EXPOSE 6060 6086
VOLUME ["/app/config", "/app/media", "/app/logo"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=12s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:6060/healthz', timeout=3)"

STOPSIGNAL SIGTERM
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["python", "-u", "-m", "app.main"]
