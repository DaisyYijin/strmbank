FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STRMBANK_HOST=0.0.0.0 \
    STRMBANK_WEB_PORT=6060 \
    STRMBANK_GATEWAY_PORT=6086 \
    STRMBANK_CONFIG_DIR=/config \
    STRMBANK_MEDIA_ROOT=/media \
    STRMBANK_LOGO_DIR=/logo \
    HOME=/config/.p115-home

WORKDIR /app

RUN apk add --no-cache su-exec tzdata libstdc++ \
    && addgroup -S -g 1000 strmbank \
    && adduser -S -D -H -u 1000 -G strmbank strmbank \
    && mkdir -p /config /media /logo /config/.p115-home \
    && chown -R strmbank:strmbank /config /media /logo

COPY requirements.txt /app/requirements.txt
RUN apk add --no-cache --virtual .build-deps gcc musl-dev python3-dev \
    && pip install --no-cache-dir -r /app/requirements.txt \
    && apk del .build-deps

COPY --chown=strmbank:strmbank app /app/app
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh
RUN mkdir -p /tmp/p115-smoke \
    && HOME=/tmp/p115-smoke python -c "import app; from app.p115_auth import available_devices, _qr_data_url; from p115client import P115Client; assert len(available_devices()) > 0; assert _qr_data_url('https://115.com').startswith('data:image/svg+xml;base64,'); print('p115client import ok')" \
    && rm -rf /tmp/p115-smoke

EXPOSE 6060 6086
VOLUME ["/config", "/media", "/logo"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=12s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:6060/healthz', timeout=3)"

STOPSIGNAL SIGTERM
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["python", "-u", "-m", "app.main"]
