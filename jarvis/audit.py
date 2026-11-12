"""The action log: one line per thing JARVIS heard and did.

It is written to logs/audit.jsonl (JSON Lines: each line is one small JSON record).
The logs folder is never committed to git. Open the file in any text editor to see
what JARVIS did and when.
"""
import json
from datetime import datetime

from .settings import LOGS


class AuditLog:
    def __init__(self, enabled: bool = True, filename: str = "audit.jsonl"):
        self.enabled = enabled
        self.path = LOGS / filename

    def write(self, **record) -> dict:
        """Add a timestamp and append the record. Never raises: logging must not break JARVIS."""
        record = {"time": datetime.now().isoformat(timespec="seconds"), **record}
        if self.enabled:
            try:
                LOGS.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            except OSError:
                pass
        return record

    def tail(self, count: int = 10) -> list[dict]:
        """The most recent records (newest last)."""
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()[-count:]
        return [json.loads(line) for line in lines if line.strip()]
