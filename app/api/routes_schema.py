import logging
from fastapi import APIRouter, Request

from app.core.schema_loader import SchemaLoader
from app.schemas.schema import SchemaResponse

router = APIRouter(tags=["schema"])
logger = logging.getLogger("app.schema")


@router.get("/schema", response_model=SchemaResponse)
def get_schema(request: Request) -> SchemaResponse:
    settings = request.app.state.settings

    loader = SchemaLoader(db_path=settings.DB_PATH, table_name=settings.TABLE_NAME)
    cols = loader.load_columns()

    logger.info("Schema requested. table=%s columns=%d", settings.TABLE_NAME, len(cols))
    return SchemaResponse(table_name=settings.TABLE_NAME, columns=cols)