import secrets
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional
from src.datasets.schemas import TestSession
from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Import cache for cleanup (optional to avoid circular imports)
try:
    from src.utils.query_cache import query_cache
    CACHE_AVAILABLE = True
except ImportError:
    CACHE_AVAILABLE = False
    query_cache = None

class TestSessionManager:
    """Manages temporary test sessions"""

    def __init__(self):
        self.sessions: Dict[str, TestSession] = {}
        self.base_path = Path("uploads/test")
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.ttl_hours = settings.TEST_SESSION_TTL_HOURS

    def create_session(self) -> TestSession:
        """Create new test session"""
        session_id = f"test_{secrets.token_urlsafe(16)}"
        expires_at = datetime.now() + timedelta(hours=self.ttl_hours)

        session_path = self.base_path / session_id
        session_path.mkdir(parents=True, exist_ok=True)

        session = TestSession(
            session_id=session_id,
            expires_at=expires_at,
            storage_path=str(session_path)
        )

        self.sessions[session_id] = session
        logger.info("session_created", session_id=session_id)
        return session

    def get_session(self, session_id: str) -> Optional[TestSession]:
        """Get session if valid"""
        session = self.sessions.get(session_id)
        if not session:
            return None

        if datetime.now() > session.expires_at:
            session.status = "expired"
            return None

        return session

    def update_session(self, session: TestSession):
        """Update session"""
        self.sessions[session.session_id] = session

    def delete_session(self, session_id: str):
        """Delete session and files"""
        session = self.sessions.get(session_id)
        if not session:
            return

        # Clear query cache for this session
        if CACHE_AVAILABLE and query_cache:
            query_cache.clear_session(session_id)

        # Delete files
        import shutil
        path = Path(session.storage_path)
        if path.exists():
            shutil.rmtree(path)

        # Remove from memory
        del self.sessions[session_id]
        logger.info("session_deleted", session_id=session_id)

    def cleanup_expired(self):
        """Clean up expired sessions"""
        now = datetime.now()
        expired = [sid for sid, s in self.sessions.items() if now > s.expires_at]

        for session_id in expired:
            self.delete_session(session_id)

        logger.info("cleanup_complete", cleaned=len(expired))

# Global instance
session_manager = TestSessionManager()
