FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STRMBANK_HOST=0.0.0.0 \
    STRMBANK_WEB_PORT=6060 \
    STRMBANK_GATEWAY_PORT=6086 \
    STRMBANK_CONFIG_DIR=/config \
    STRMBANK_MEDIA_ROOT=/media \
    STRMBANK_DB_DIR=/database \
    STRMBANK_LOG_DIR=/logs \
    HOME=/config/.p115-home

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates tzdata fonts-liberation gosu \
       libasound2 libatk-bridge2.0-0 libatk1.0-0 libatspi2.0-0 libcairo2 libcups2 libdbus-1-3 \
       libdrm2 libgbm1 libglib2.0-0 libnspr4 libnss3 libpango-1.0-0 libx11-6 libxcb1 \
       libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 libxrandr2 \
    && groupadd -r -g 1000 strmbank \
    && useradd -r -u 1000 -g strmbank -M -d /config -s /usr/sbin/nologin strmbank \
    && mkdir -p /config /media /database /logs /config/.p115-home \
    && chown -R strmbank:strmbank /config /media /database /logs \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends --no-install-suggests build-essential python3-dev \
    && pip install --no-cache-dir -r /app/requirements.txt \
    && apt-get purge -y --auto-remove build-essential python3-dev \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=strmbank:strmbank app /app/app
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh
RUN mkdir -p /tmp/p115-smoke \
    && HOME=/tmp/p115-smoke python -c "import app; from app.p115_auth import available_devices, _qr_data_url; from p115client import P115Client; assert len(available_devices()) > 0; assert _qr_data_url('https://115.com').startswith('data:image/svg+xml;base64,'); print('p115client import ok')" \
    && rm -rf /tmp/p115-smoke

EXPOSE 6060 6086
VOLUME ["/config", "/media", "/database", "/logs"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=12s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:6060/healthz', timeout=3)"

STOPSIGNAL SIGTERM
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["python", "-u", "-m", "app.main"]
