import json
import sys
from datetime import datetime, timezone

LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40}


class JsonLogger:
    def __init__(self, level="INFO", stream=None):
        self.threshold = LEVELS.get(str(level).upper(), 20)
        self.stream = stream or sys.stdout

    def log(self, level, event, **fields):
        if LEVELS.get(level, 20) < self.threshold:
            return
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "event": event,
        }
        record.update(fields)
        self.stream.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        self.stream.flush()

    def debug(self, event, **fields):
        self.log("DEBUG", event, **fields)

    def info(self, event, **fields):
        self.log("INFO", event, **fields)

    def warning(self, event, **fields):
        self.log("WARNING", event, **fields)

    def error(self, event, **fields):
        self.log("ERROR", event, **fields)
