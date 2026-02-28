import logging
from app.core.config import Settings


def configure_logging(settings: Settings) -> None:
    """
    Basic logging setup (English logs only).
    Can be replaced with structured logging later.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").setLevel(logging.INFO)

    logger = logging.getLogger("app")
    logger.info("Logging configured. DB_PATH=%s TABLE_NAME=%s", settings.DB_PATH, settings.TABLE_NAME)