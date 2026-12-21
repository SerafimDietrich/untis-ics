import signal
import threading

from .config import config_summary, load_config
from .logutil import JsonLogger
from .server import FeedServer
from .service import TimetableService


def main():
    cfg = load_config()
    logger = JsonLogger(cfg["logging"]["level"])
    logger.info("config_loaded", config=config_summary(cfg))
    service = TimetableService(cfg, logger)
    server = FeedServer(cfg, service, logger)

    def handle_term(signum, frame):
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, handle_term)
    logger.info(
        "http_listening",
        host=cfg["http"]["host"],
        port=cfg["http"]["port"],
        path=cfg["http"]["path"],
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    logger.info("http_stopped")


if __name__ == "__main__":
    main()
