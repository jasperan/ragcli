"""Feedback endpoints: submit answer/chunk feedback and read aggregate stats."""

from fastapi import APIRouter, HTTPException, Request

from ragcli.feedback.collector import FeedbackCollector
from ragcli.utils.logger import get_logger

from .deps import get_db_client
from .models import FeedbackRequest, FeedbackStatsResponse

router = APIRouter()
logger = get_logger(__name__)


@router.post("/api/feedback")
async def submit_feedback(request: FeedbackRequest, req: Request):
    """Submit answer or chunk feedback."""
    conn = get_db_client(req).get_connection()
    try:
        collector = FeedbackCollector(conn)
        if request.target_type == "answer":
            collector.submit_answer_feedback(request.query_id, request.rating, request.comment)
        elif request.target_type == "chunk":
            collector.submit_chunk_feedback(request.query_id, request.chunk_id, request.rating, request.comment)
        else:
            raise HTTPException(status_code=400, detail="target_type must be 'answer' or 'chunk'")
        return {"message": "Feedback submitted", "target_type": request.target_type}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to submit feedback: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to submit feedback.") from None
    finally:
        conn.close()


@router.get("/api/feedback/stats", response_model=FeedbackStatsResponse)
async def get_feedback_stats(req: Request):
    """Get feedback statistics."""
    conn = get_db_client(req).get_connection()
    try:
        collector = FeedbackCollector(conn)
        stats = collector.get_feedback_stats()
        return FeedbackStatsResponse(**stats)
    except Exception as e:
        logger.error(f"Failed to get feedback stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get feedback stats.") from None
    finally:
        conn.close()
