"""Eval endpoints: trigger runs and read run details/results."""

from fastapi import APIRouter, Depends, HTTPException, Request

from ragcli.eval.runner import EvalRunner
from ragcli.utils.logger import get_logger

from .deps import get_config, get_db_client
from .models import EvalRunListResponse, EvalRunRequest, EvalRunResponse

router = APIRouter()
logger = get_logger(__name__)


@router.post("/api/eval/run", response_model=EvalRunResponse)
async def trigger_eval_run(
    request: EvalRunRequest,
    req: Request,
    cfg: dict = Depends(get_config),
):
    """Trigger an evaluation run."""
    conn = get_db_client(req).get_connection()
    try:
        runner = EvalRunner(conn, cfg)
        run_id = runner.create_run(request.eval_mode)
        run_data = runner.get_run(run_id)
        return EvalRunResponse(
            run_id=run_data['run_id'],
            eval_mode=run_data['eval_mode'],
            started_at=run_data.get('started_at'),
            total_pairs=run_data.get('total_pairs', 0)
        )
    except Exception as e:
        logger.error(f"Failed to trigger eval run: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to trigger eval run.") from None
    finally:
        conn.close()


@router.get("/api/eval/runs", response_model=EvalRunListResponse)
async def list_eval_runs(
    req: Request,
    cfg: dict = Depends(get_config),
):
    """List evaluation runs."""
    conn = get_db_client(req).get_connection()
    try:
        runner = EvalRunner(conn, cfg)
        runs = runner.list_runs()
        return EvalRunListResponse(
            runs=[EvalRunResponse(
                run_id=r['run_id'],
                eval_mode=r['eval_mode'],
                started_at=r.get('started_at'),
                completed_at=r.get('completed_at'),
                avg_faithfulness=r.get('avg_faithfulness'),
                avg_relevance=r.get('avg_relevance'),
                avg_context_precision=r.get('avg_context_precision'),
                avg_context_recall=r.get('avg_context_recall'),
                total_pairs=r.get('total_pairs', 0)
            ) for r in runs]
        )
    except Exception as e:
        logger.error(f"Failed to list eval runs: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list eval runs.") from None
    finally:
        conn.close()


@router.get("/api/eval/runs/{run_id}")
async def get_eval_run(
    run_id: str,
    req: Request,
    cfg: dict = Depends(get_config),
):
    """Get evaluation run details with results."""
    conn = get_db_client(req).get_connection()
    try:
        runner = EvalRunner(conn, cfg)
        run_data = runner.get_run(run_id)
        if not run_data:
            raise HTTPException(status_code=404, detail="Eval run not found")
        results = runner.get_run_results(run_id)
        return {"run": run_data, "results": results}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get eval run: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get eval run.") from None
    finally:
        conn.close()
