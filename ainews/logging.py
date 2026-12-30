"""Log strutturati in JSON, senza credenziali."""

import json
import logging
import re
from datetime import UTC, datetime

_SECRET_RE = re.compile(r"(password|secret|token|authorization|api[_-]?key)=([^\s&]+)", re.I)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        message = _SECRET_RE.sub(r"\1=***", record.getMessage())
        payload = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="seconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": message,
        }
        for key in ("source", "job", "run", "story", "event"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)
