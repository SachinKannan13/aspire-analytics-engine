"""
Enhanced API Routes - New endpoints for external API integration

Includes:
- Batch upload
- Structured query responses
- Export functionality
- Webhook support
- Relationship viewing
"""
from fastapi import APIRouter, UploadFile, File, Security, HTTPException, BackgroundTasks, status
from typing import List, Optional
from pydantic import BaseModel, Field
import asyncio
from pathlib import Path

from src.datasets.upload_handler import upload_handler
from src.datasets.multi_dataset_manager import dataset_manager
from src.datasets.schemas import DatasetType
from src.agent.agent import agent
from src.test_mode.session_manager import session_manager
from src.api.middleware.auth import verify_api_key
from src.utils.response_formatter import response_formatter
from src.utils.webhook_client import webhook_client
from src.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["Enhanced API"])


# ============================================================================
# Request/Response Models
# ============================================================================

class QueryRequest(BaseModel):
    """Request model for querying data"""
    session_id: str = Field(..., description="Session ID")
    question: str = Field(..., description="Question to ask")
    company_name: Optional[str] = Field(None, description="Company name for industry insights")
    response_format: str = Field("json", description="Response format: json or text")


class AsyncQueryRequest(BaseModel):
    """Request model for async querying with webhook"""
    session_id: str = Field(..., description="Session ID")
    question: str = Field(..., description="Question to ask")
    company_name: Optional[str] = Field(None, description="Company name for industry insights")
    webhook_url: Optional[str] = Field(None, description="Callback URL for results")




# ============================================================================
# Endpoints
# ============================================================================

@router.post("/upload/batch")
async def upload_batch(
    session_id: str,
    files: List[UploadFile] = File(...),
    api_key: str = Security(verify_api_key)
):
    """
    Upload multiple CSV files at once.

    Returns uploaded files info + detected relationships.
    """
    logger.info("batch_upload_started", session_id=session_id, file_count=len(files))

    # Validate session
    session = session_manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    results = []
    errors = []

    # Upload each file
    for file in files:
        try:
            # Read file content
            file_content = await file.read()

            # Mock file object for upload_handler
            class MockFile:
                def __init__(self, content):
                    self.content = content

                def read(self):
                    return self.content

            mock_file = MockFile(file_content)

            # Determine dataset type from filename
            filename_lower = file.filename.lower()
            if 'score' in filename_lower:
                dataset_type = DatasetType.SCORE
            elif 'reference' in filename_lower or 'department' in filename_lower:
                dataset_type = DatasetType.REFERENCE
            else:
                dataset_type = DatasetType.INPUT

            # Upload
            file_path, metadata = upload_handler.handle_upload(
                mock_file,
                file.filename,
                dataset_type,
                session.storage_path
            )

            # Add to session's uploaded datasets
            session.uploaded_datasets[metadata.dataset_id] = metadata
            session.dataset_count += 1

            results.append({
                "filename": file.filename,
                "status": "success",
                "dataset_type": dataset_type.value,
                "rows": metadata.row_count,
                "columns": len(metadata.columns),
                "file_size_bytes": len(file_content)
            })

            logger.info("file_uploaded", filename=file.filename, rows=metadata.row_count)

        except Exception as e:
            logger.error("file_upload_failed", filename=file.filename, error=str(e))
            errors.append({
                "filename": file.filename,
                "status": "error",
                "error": str(e)
            })

    # Process all uploaded datasets and detect relationships
    if session.uploaded_datasets:
        context = await dataset_manager.process_datasets(
            session.uploaded_datasets,
            session_id
        )
        session.context = context
        session_manager.update_session(session)

    # Get detected relationships
    context = dataset_manager.get_context(session_id)
    relationships = []

    if context and context.relationships:
        for rel in context.relationships:
            # Get dataset metadata by ID
            primary_ds = context.datasets.get(rel.primary_dataset_id)
            related_ds = context.datasets.get(rel.related_dataset_id)

            if primary_ds and related_ds:
                relationships.append({
                    "left_dataset": primary_ds.name,
                    "left_column": rel.join_column.get("primary", "unknown"),
                    "right_dataset": related_ds.name,
                    "right_column": rel.join_column.get("related", "unknown"),
                    "confidence": rel.confidence,
                    "description": rel.description
                })

    logger.info("batch_upload_complete",
               success=len(results),
               errors=len(errors),
               relationships=len(relationships))

    return {
        "uploaded": len(results),
        "failed": len(errors),
        "results": results,
        "errors": errors if errors else None,
        "relationships": relationships
    }


@router.post("/query")
async def query_data(
    request: QueryRequest,
    api_key: str = Security(verify_api_key)
):
    """
    Query data with structured response.

    Returns: {answer, data, insights, metadata}
    """
    logger.info("api_query_started",
               session=request.session_id,
               question=request.question[:50])

    # Validate session
    session = session_manager.get_session(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Set company name if provided
    if request.company_name:
        agent.set_company_name(request.session_id, request.company_name)

    # Process question
    import time
    start_time = time.time()

    answer = await agent.process_question(request.question, request.session_id)

    query_time_ms = int((time.time() - start_time) * 1000)

    # Check if cached
    cache_hit = "[Retrieved from cache]" in answer
    if cache_hit:
        answer = answer.replace("\n\n[Retrieved from cache]", "")

    # Get the result DataFrame (from cache or last query)
    from src.utils.query_cache import query_cache
    cached_result = query_cache.get(request.question, request.session_id)

    result_df = cached_result[0] if cached_result else None

    # Check if web research was applied
    web_research_applied = "[Enhanced with industry research]" in answer
    if web_research_applied:
        answer = answer.replace("\n\n[Enhanced with industry research]", "")

    # Format response
    if request.response_format == "json" and result_df is not None:
        # Structured response
        context = dataset_manager.get_context(request.session_id)
        datasets_used = [ds.name for ds in context.datasets.values()] if context else []

        metadata = {
            "query_time_ms": query_time_ms,
            "cache_hit": cache_hit,
            "datasets_used": datasets_used,
            "web_research_applied": web_research_applied,
            "company_context": request.company_name
        }

        formatted = response_formatter.format_for_api(answer, result_df, metadata)

        logger.info("api_query_complete",
                   query_time_ms=query_time_ms,
                   cache_hit=cache_hit)

        return formatted
    else:
        # Simple text response
        return {
            "answer": answer,
            "metadata": {
                "query_time_ms": query_time_ms,
                "cache_hit": cache_hit
            }
        }


@router.post("/query/async")
async def query_async(
    request: AsyncQueryRequest,
    background_tasks: BackgroundTasks,
    api_key: str = Security(verify_api_key)
):
    """
    Submit query for async processing with optional webhook callback.
    """
    logger.info("async_query_submitted",
               session=request.session_id,
               question=request.question[:50],
               has_webhook=bool(request.webhook_url))

    # Validate session
    session = session_manager.get_session(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Add background task
    background_tasks.add_task(
        process_query_and_callback,
        request.session_id,
        request.question,
        request.company_name,
        request.webhook_url
    )

    return {
        "status": "processing",
        "session_id": request.session_id,
        "message": "Query submitted. Results will be sent to webhook if provided."
    }


async def process_query_and_callback(
    session_id: str,
    question: str,
    company_name: Optional[str],
    webhook_url: Optional[str]
):
    """Background task to process query and send to webhook"""
    try:
        logger.info("background_query_started", session=session_id)

        # Set company name if provided
        if company_name:
            agent.set_company_name(session_id, company_name)

        # Process question
        answer = await agent.process_question(question, session_id)

        # Send to webhook if provided
        if webhook_url:
            payload = {
                "session_id": session_id,
                "question": question,
                "answer": answer,
                "timestamp": str(__import__('datetime').datetime.now())
            }

            success = await webhook_client.send_result(webhook_url, payload)

            if success:
                logger.info("webhook_sent", session=session_id)
            else:
                logger.error("webhook_failed", session=session_id)

    except Exception as e:
        logger.error("background_query_failed", session=session_id, error=str(e))


@router.get("/session/{session_id}/relationships")
async def get_relationships(
    session_id: str,
    api_key: str = Security(verify_api_key)
):
    """
    Get detected relationships between datasets.
    """
    logger.info("get_relationships", session=session_id)

    # Validate session
    session = session_manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Get context
    context = dataset_manager.get_context(session_id)

    if not context:
        return {
            "session_id": session_id,
            "datasets": 0,
            "dataset_names": [],
            "relationships": [],
            "relationship_count": 0
        }

    relationships = []
    if context.relationships:
        for rel in context.relationships:
            # Get dataset metadata by ID
            primary_ds = context.datasets.get(rel.primary_dataset_id)
            related_ds = context.datasets.get(rel.related_dataset_id)

            if primary_ds and related_ds:
                relationships.append({
                    "left_dataset": primary_ds.name,
                    "left_column": rel.join_column.get("primary", "unknown"),
                    "right_dataset": related_ds.name,
                    "right_column": rel.join_column.get("related", "unknown"),
                    "confidence": rel.confidence,
                    "description": rel.description
                })

    return {
        "session_id": session_id,
        "datasets": len(context.datasets),
        "dataset_names": [ds.name for ds in context.datasets.values()],
        "relationships": relationships,
        "relationship_count": len(relationships)
    }


# ============================================================================
# Supabase Integration Endpoints
# ============================================================================

class SupabaseConnectRequest(BaseModel):
    """Request model for connecting to Supabase"""
    session_id: str = Field(..., description="Session ID")
    company_name: str = Field(..., description="Company name (used as table name in Supabase)")


@router.post("/connect/supabase")
async def connect_supabase(
    request: SupabaseConnectRequest,
    api_key: str = Security(verify_api_key)
):
    """
    Connect to Supabase and load company data.

    Features:
    - Fetches data from Supabase table named after company
    - Uses intelligent caching (only fetches if company changes)
    - Processes data through APP 2's pipeline (auto-cleaning, schema extraction)
    - Ready for querying immediately after connection

    Returns:
        Dataset information and connection status
    """
    from src.datasets.data_source_manager import unified_data_source_manager
    from src.config.settings import settings

    logger.info("supabase_connect_request",
               session=request.session_id,
               company=request.company_name)

    # Check if Supabase is enabled
    if not settings.ENABLE_SUPABASE:
        raise HTTPException(
            status_code=503,
            detail="Supabase integration is not enabled. Set ENABLE_SUPABASE=true in .env"
        )

    # Validate session
    session = session_manager.get_session(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        # Load data from Supabase (uses smart caching)
        datasets = await unified_data_source_manager.load_from_supabase(
            company_name=request.company_name,
            session_id=request.session_id
        )

        # Store in session
        session.uploaded_datasets.update(datasets)
        session.dataset_count = len(session.uploaded_datasets)

        # Process datasets (schema extraction, cleaning, relationship detection)
        context = await dataset_manager.process_datasets(
            session.uploaded_datasets,
            request.session_id
        )
        session.context = context
        session_manager.update_session(session)

        # Get dataset info
        dataset_info = list(datasets.values())[0]

        logger.info("supabase_connect_success",
                   company=request.company_name,
                   rows=dataset_info.row_count,
                   columns=dataset_info.column_count)

        return {
            "status": "connected",
            "message": f"Successfully connected to Supabase and loaded data for {request.company_name}",
            "company": request.company_name,
            "session_id": request.session_id,
            "dataset": {
                "name": dataset_info.name,
                "rows": dataset_info.row_count,
                "columns": dataset_info.column_count,
                "identifier_columns": [c.name for c in dataset_info.columns if c.is_identifier],
                "sample_columns": [c.name for c in dataset_info.columns[:10]]
            },
            "source": "supabase",
            "ready_for_queries": True
        }

    except ValueError as e:
        logger.error("supabase_connect_failed",
                    company=request.company_name,
                    error=str(e))
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )
    except Exception as e:
        logger.error("supabase_connect_error",
                    company=request.company_name,
                    error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to connect to Supabase: {str(e)}"
        )


@router.post("/supabase/clear-cache")
async def clear_supabase_cache(
    company_name: Optional[str] = None,
    api_key: str = Security(verify_api_key)
):
    """
    Clear Supabase data cache.

    Args:
        company_name: If provided, clears cache for specific company.
                     If not provided, clears all cached data.

    Returns:
        Status of cache clearing operation
    """
    from src.datasets.data_source_manager import unified_data_source_manager

    logger.info("clearing_supabase_cache", company=company_name or "all")

    try:
        unified_data_source_manager.clear_supabase_cache(company_name)

        return {
            "status": "success",
            "message": f"Cache cleared for {company_name if company_name else 'all companies'}",
            "company": company_name or "all"
        }

    except Exception as e:
        logger.error("cache_clear_failed", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to clear cache: {str(e)}"
        )


