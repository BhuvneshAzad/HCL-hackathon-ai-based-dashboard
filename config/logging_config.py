"""Logging setup with a filter that masks API keys."""
from __future__ import annotations

import logging
import re

_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{20,}|(api[_-]?key=)[^&\s]+", re.I)


class SecretMaskingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _KEY_PATTERN.sub("***", str(record.msg))
        if record.args:
            record.args = tuple(_KEY_PATTERN.sub("***", str(a)) if isinstance(a, str) else a
                                for a in (record.args if isinstance(record.args, tuple) else (record.args,)))
        return True


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    if getattr(root, "_it_insight_configured", False):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(SecretMaskingFilter())
    root.addHandler(handler)
    root.setLevel(level)
    for noisy in ("httpx", "urllib3", "sentence_transformers", "faiss"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    root._it_insight_configured = True  # type: ignore[attr-defined]
