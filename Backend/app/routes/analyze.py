from fastapi import APIRouter, File, HTTPException, UploadFile
from app.services.analyzer import analyze_image, runtime_status

router = APIRouter(tags=["Analysis"])


@router.get("/analysis/status")
def analysis_status():
    return runtime_status()


@router.post("/analyze")
async def analyze(file: UploadFile = File(...), source: str = "upload"):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=415, detail="Upload an image frame. Video review samples frames in the browser and sends each frame here.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded image is empty.")
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image is larger than 15 MB. Upload a smaller frame.")
    try:
        return analyze_image(content, file.filename or "camera-frame.jpg", source=source)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not analyze this image: {exc}") from exc
