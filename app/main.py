from __future__ import annotations

import logging
import logging.handlers
import os
import signal
import threading
from pathlib import Path

from .config import load_config
from .gateway import create_gateway_server
from .service import AppService
from .web import create_web_server


def configure_logging(logs_dir: Path | None = None) -> None:
    level_name = (os.getenv("STRMBANK_LOG_LEVEL") or "INFO").strip().upper()
    level = getattr(logging, level_name, logging.INFO)
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if logs_dir is not None:
        logs_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(
            logging.handlers.RotatingFileHandler(
                logs_dir / "strmbank.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
        )
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        handlers=handlers,
        force=True,
    )


def main() -> None:
    config = load_config()
    configure_logging(config.logs_dir)
    logger = logging.getLogger("strmbank")
    service = AppService(config)
    web_server = None
    gateway_server = None
    gateway_thread = None
    try:
        web_server = create_web_server(config, service)
        try:
            gateway_server = create_gateway_server(config, service)
        except Exception:
            web_server.server_close()
            raise
        gateway_thread = threading.Thread(
            target=gateway_server.serve_forever,
            kwargs={"poll_interval": 0.5},
            name="strmbank-gateway",
            daemon=True,
        )
        gateway_thread.start()
        service.start_scheduler()

        logger.info("Strmbank 管理后台：http://%s:%s", config.host, config.web_port)
        logger.info("Strmbank 播放网关：http://%s:%s", config.host, config.gateway_port)
        logger.info(
            "目录：config=%s media=%s database=%s logs=%s",
            config.config_dir,
            config.media_root,
            config.db_dir,
            config.logs_dir,
        )

        shutdown_started = threading.Event()

        def request_shutdown() -> None:
            if shutdown_started.is_set():
                return
            shutdown_started.set()
            # HTTPServer.shutdown() blocks until serve_forever exits and must run
            # from a different thread than the one running serve_forever().
            threading.Thread(target=web_server.shutdown, daemon=True).start()

        def handle_signal(signum, frame) -> None:  # noqa: ARG001
            logger.info("收到停止信号 %s，正在关闭服务", signum)
            request_shutdown()

        signal.signal(signal.SIGTERM, handle_signal)
        signal.signal(signal.SIGINT, handle_signal)

        web_server.serve_forever(poll_interval=0.5)
    finally:
        service.close()
        if gateway_server is not None:
            gateway_server.shutdown()
            gateway_server.server_close()
        if gateway_thread is not None:
            gateway_thread.join(timeout=3)
        if web_server is not None:
            web_server.server_close()
        logging.getLogger("strmbank").info("Strmbank 已停止")


if __name__ == "__main__":
    main()
