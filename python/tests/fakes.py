"""A fake provider and the sample config type used across the test suite.

The fake returns canned JSON and counts calls, so the full pipeline can be tested with
zero network and zero tokens — the same trick the reference implementation uses.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field

from jail.providers import ChatCompletion, ChatRequest


class FakeChatProvider:
    def __init__(self, canned_json: str) -> None:
        self._canned = canned_json
        self.calls = 0

    def complete(self, request: ChatRequest) -> ChatCompletion:
        self.calls += 1
        return ChatCompletion(self._canned, prompt_tokens=10, completion_tokens=5)


class LogLevel(enum.Enum):
    Trace = "Trace"
    Debug = "Debug"
    Info = "Info"
    Warn = "Warn"
    Error = "Error"


@dataclass(frozen=True)
class ServerConfig:
    service_name: str
    port: int
    log_level: LogLevel
    max_connections: int
    gzip_enabled: bool = field(metadata={"json_name": "gzip_enabled"})
