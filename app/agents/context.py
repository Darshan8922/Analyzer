from dataclasses import dataclass
from typing import Callable, Any


@dataclass
class AgentContext:
    project_id: str
    config: dict
    persona: str | None
    emit: Callable[..., Any]
