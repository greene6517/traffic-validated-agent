from dataclasses import dataclass


@dataclass
class ValidationError(Exception):
    code: str
    message: str
    blocked_reason: str | None = None


@dataclass
class ExecutionError(Exception):
    code: str
    message: str


@dataclass
class PlanningError(Exception):
    code: str
    message: str