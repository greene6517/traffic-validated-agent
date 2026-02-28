from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Centralized config for the service.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DB_PATH: str = "./data/traffic.duckdb"
    TABLE_NAME: str = "traffic_accidents"

    DEFAULT_LIMIT: int = 200
    MAX_LIMIT: int = 500
    DEFAULT_TIMEOUT_MS: int = 15000
    DEFAULT_MAX_ROWS: int = 200

    # Ollama
    OLLAMA_HOST: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen3:8b"
    OLLAMA_TIMEOUT_S: int = 120

    # Planner options
    PLANNER_TEMPERATURE: float = 0.0

    # Optional: plain text dictionary for column semantics / definitions
    DATA_DICTIONARY_PATH: str = "./app/resources/data_dictionary/traffic.md"
    DICTIONARY_PATH: str | None = "./app/resources/data_dictionary.json"