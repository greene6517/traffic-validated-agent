import logging

from fastapi import APIRouter, HTTPException, Request, Query

from app.core.policies import QueryPolicy
from app.core.validator import SQLValidator
from app.core.schema_loader import SchemaLoader
from app.core.planner import NL2SQLPlanner
from app.core.responder import AnswerResponder
from app.adapters.llm_ollama import OllamaClient
from app.core.errors import ValidationError, ExecutionError
from app.adapters.db_duckdb import DuckDBExecutor
from app.schemas.query import QueryRequest, QueryResponse

router = APIRouter(tags=["query"])
logger = logging.getLogger("app.query")


@router.post("/query", response_model=QueryResponse)
def run_query(
    payload: QueryRequest,
    request: Request,
    include_answer: bool = Query(
        False,
        description="If true, generate a product-style natural language answer using LLM based on executed results.",
    ),
) -> QueryResponse:
    settings = request.app.state.settings

    policy = QueryPolicy(
        default_limit=settings.DEFAULT_LIMIT,
        max_limit=settings.MAX_LIMIT,
        default_timeout_ms=settings.DEFAULT_TIMEOUT_MS,
        default_max_rows=settings.DEFAULT_MAX_ROWS,
    )

    if payload.sql is None and payload.question is None:
        raise HTTPException(status_code=400, detail="Either 'sql' or 'question' must be provided.")

    # Load schema (columns) for validator and planner grounding
    loader = SchemaLoader(db_path=settings.DB_PATH, table_name=settings.TABLE_NAME)
    columns = loader.load_columns()
    allowed_columns = [c.name for c in columns]

    # Build validator (schema-aware)
    validator = SQLValidator(
        allowed_tables=[settings.TABLE_NAME],
        allowed_columns=allowed_columns,
        default_limit=policy.default_limit,
        max_limit=policy.max_limit,
        dialect="duckdb",
    )

    planner_used = False
    planner_notes = None
    planner_raw = None
    planned_sql = None

    # Decide raw_sql
    if payload.sql is not None:
        raw_sql = payload.sql
    else:
        # NL -> SQL via Ollama (Planner)
        planner_used = True
        try:
            ollama = OllamaClient(
                host=settings.OLLAMA_HOST,
                model=settings.OLLAMA_MODEL,
                timeout_s=settings.OLLAMA_TIMEOUT_S,
            )
            planner = NL2SQLPlanner(
                ollama=ollama,
                table_name=settings.TABLE_NAME,
                max_limit=policy.max_limit,
                dictionary_path=settings.DATA_DICTIONARY_PATH,
                temperature=settings.PLANNER_TEMPERATURE,
            )
            plan = planner.plan(question=payload.question or "", columns=columns)
            planned_sql = plan.sql
            planner_notes = plan.notes
            planner_raw = plan.raw_plan
            raw_sql = planned_sql
        except Exception as e:
            logger.exception("Planning failed.")
            raise HTTPException(
                status_code=502,
                detail={
                    "error": "planning_failed",
                    "message": str(e),
                },
            )

    max_rows = payload.max_rows or policy.default_max_rows

    # Validate
    try:
        vres = validator.validate(raw_sql)
    except ValidationError as e:
        logger.warning("Validation blocked. code=%s reason=%s", e.code, e.blocked_reason)
        raise HTTPException(
            status_code=400,
            detail={
                "error": "validation_failed",
                "code": e.code,
                "message": e.message,
                "blocked_reason": e.blocked_reason,
            },
        )

    # Execute
    executor = DuckDBExecutor(db_path=settings.DB_PATH, read_only=True)
    try:
        exres = executor.execute(vres.validated_sql, max_rows=max_rows)
    except ExecutionError as e:
        logger.error("Execution failed. code=%s", e.code)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "execution_failed",
                "code": e.code,
                "message": e.message,
            },
        )

    # Optionally generate a product-style natural language answer (Responder)
    answer_text = None
    if include_answer:
        try:
            ollama = OllamaClient(
                host=settings.OLLAMA_HOST,
                model=settings.OLLAMA_MODEL,
                timeout_s=settings.OLLAMA_TIMEOUT_S,
            )
            responder = AnswerResponder(
                ollama=ollama,
                temperature=getattr(settings, "RESPONDER_TEMPERATURE", 0.1),
                prompt_dir="app/resources/prompts",
            )
            ans = responder.respond(
                question=payload.question or "",
                validated_sql=vres.validated_sql,
                columns=exres.columns,
                rows=exres.rows,
            )
            answer_text = ans.answer
            logger.info("Answer generated successfully. length=%d", len(answer_text))
        except Exception as e:
            logger.exception("Answer generation failed.")
            raise HTTPException(
                status_code=502,
                detail={
                    "error": "answer_failed",
                    "message": str(e),
                },
            )

    return QueryResponse(
        validated_sql=vres.validated_sql,
        columns=exres.columns,
        rows=exres.rows,
        truncated=exres.truncated,
        execution_ms=exres.execution_ms,
        limit_applied=vres.limit_applied,
        limit_value=vres.limit_value,
        planner_used=planner_used,
        planner_model=settings.OLLAMA_MODEL if planner_used else None,
        planner_notes=planner_notes,
        planner_raw=planner_raw if payload.return_plan else None,
        answer=answer_text, 
    )