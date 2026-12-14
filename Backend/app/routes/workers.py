from fastapi import APIRouter, HTTPException
from app.services.data_service import get_workers, get_worker

router = APIRouter(tags=["Workers"])

@router.get("/workers")
def workers():
    data = get_workers()
    return {"count":len(data), "workers":data}

@router.get("/workers/{worker_id}")
def worker(worker_id: str):
    data = get_worker(worker_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"Worker {worker_id} not found")
    return data
