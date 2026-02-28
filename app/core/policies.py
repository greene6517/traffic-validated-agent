from dataclasses import dataclass


@dataclass(frozen=True)
class QueryPolicy:
    """
    Query safety policy.
    """
    default_limit: int = 200
    max_limit: int = 500
    default_timeout_ms: int = 15000
    default_max_rows: int = 200