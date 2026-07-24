"""The target type for examples/server.jail.

Run:  jail explain examples/server.jail --type examples.server_config:ServerConfig
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field


class LogLevel(enum.Enum):
    Trace = "Trace"
    Debug = "Debug"
    Info = "Info"
    Warn = "Warn"
    Error = "Error"


@dataclass(frozen=True)
class ServerConfig:
    service_name: str = field(metadata={"description": "Human-readable service identifier, kebab-case"})
    port: int
    log_level: LogLevel
    max_connections: int
    region: str
    gzip_enabled: bool
