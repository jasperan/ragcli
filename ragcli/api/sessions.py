"""Session endpoints: list sessions and read a session's turns."""

from fastapi import APIRouter, HTTPException, Query, Request

from ragcli.memory.session import SessionManager
from ragcli.utils.logger import get_logger

from .deps import get_db_client
from .models import (
    SessionListResponse,
    SessionResponse,
    SessionTurnListResponse,
    SessionTurnResponse,
)

router = APIRouter()
logger = get_logger(__name__)


@router.get("/api/sessions", response_model=SessionListResponse)
async def list_sessions(req: Request):
    """List all sessions."""
    conn = get_db_client(req).get_connection()
    try:
        session_mgr = SessionManager(conn)
        sessions = session_mgr.list_sessions()
        return SessionListResponse(
            sessions=[SessionResponse(
                session_id=s['session_id'],
                created_at=s.get('created_at'),
                last_active=s.get('last_active'),
                title=s.get('title'),
                summary=s.get('summary'),
            ) for s in sessions]
        )
    except Exception as e:
        logger.error(f"Failed to list sessions: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list sessions.") from None
    finally:
        conn.close()


@router.get("/api/sessions/{session_id}/turns", response_model=SessionTurnListResponse)
async def get_session_turns(
    session_id: str,
    req: Request,
    limit: int = Query(50, ge=1, le=500),
):
    """Get turns for a session."""
    conn = get_db_client(req).get_connection()
    try:
        session_mgr = SessionManager(conn)
        turns = session_mgr.get_recent_turns(session_id, limit=limit)
        return SessionTurnListResponse(
            turns=[SessionTurnResponse(
                turn_id=t.get('turn_id', ''),
                turn_number=t.get('turn_number', 0),
                user_query=t.get('user_query', ''),
                rewritten_query=t.get('rewritten_query'),
                response_text=t.get('response', ''),
                created_at=t.get('created_at'),
            ) for t in turns]
        )
    except Exception as e:
        logger.error(f"Failed to get session turns: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get session turns.") from None
    finally:
        conn.close()
