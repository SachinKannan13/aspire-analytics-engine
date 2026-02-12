from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel
from datetime import datetime
from src.test_mode.session_manager import session_manager
from src.datasets.upload_handler import upload_handler
from src.datasets.multi_dataset_manager import dataset_manager
from src.datasets.schemas import DatasetType
from src.config.settings import settings
from src.agent.agent import agent

router = APIRouter(prefix="/test", tags=["test-mode"])

class ChatRequest(BaseModel):
    session_id: str
    message: str

@router.post("/session/create")
async def create_session():
    """Create new test session"""
    session = session_manager.create_session()

    return {
        "session_id": session.session_id,
        "expires_at": session.expires_at.isoformat(),
        "ttl_hours": settings.TEST_SESSION_TTL_HOURS,
        "message": "Test session created. Upload datasets using this session_id."
    }

@router.post("/datasets/upload")
async def upload_dataset(
    session_id: str,
    dataset_type: DatasetType,
    file: UploadFile = File(...)
):
    """Upload CSV for testing"""

    if not file.filename.endswith('.csv'):
        raise HTTPException(400, "Only CSV files supported")

    # Validate session
    session = session_manager.get_session(session_id)
    if not session:
        raise HTTPException(400, "Invalid or expired session")

    # Handle upload
    file_path, metadata = upload_handler.handle_upload(
        file.file,
        file.filename,
        dataset_type,
        session.storage_path
    )

    # Update session
    session.uploaded_datasets[metadata.dataset_id] = metadata
    session.dataset_count += 1
    session_manager.update_session(session)

    # Process datasets
    context = await dataset_manager.process_datasets(
        session.uploaded_datasets,
        session_id
    )

    session.context = context
    session_manager.update_session(session)

    return {
        "status": "success",
        "dataset_id": metadata.dataset_id,
        "dataset_name": metadata.name,
        "row_count": metadata.row_count,
        "columns": [c.name for c in metadata.columns],
        "relationships_found": len(context.relationships),
        "message": f"{session.dataset_count} dataset(s) ready"
    }

@router.get("/session/{session_id}/status")
async def get_status(session_id: str):
    """Get session status"""
    session = session_manager.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")

    context = session.context
    time_left = int((session.expires_at - datetime.now()).total_seconds() / 60)

    return {
        "session_id": session.session_id,
        "status": session.status,
        "time_remaining_minutes": time_left,
        "dataset_count": session.dataset_count,
        "question_count": session.question_count,
        "datasets": [
            {
                "name": meta.name,
                "type": meta.type,
                "rows": meta.row_count,
                "columns": [c.name for c in meta.columns]
            }
            for meta in (context.datasets.values() if context else [])
        ]
    }

@router.post("/chat")
async def chat(request: ChatRequest):
    """Ask question about test data"""

    # Validate session
    session = session_manager.get_session(request.session_id)
    if not session:
        raise HTTPException(400, "Invalid or expired session")

    if not session.context:
        raise HTTPException(400, "No datasets uploaded")

    # Process question
    response = await agent.process_question(request.message, request.session_id)

    # Update stats
    session.question_count += 1
    session_manager.update_session(session)

    return {
        "response": response,
        "session_id": request.session_id,
        "question_count": session.question_count
    }

@router.delete("/session/{session_id}")
async def delete_session(session_id: str):
    """Delete test session"""
    session_manager.delete_session(session_id)
    return {"status": "deleted"}
