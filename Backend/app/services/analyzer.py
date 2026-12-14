from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[6]
DEFAULT_MODEL = PROJECT_ROOT / "5_TRAINED_MODELS" / "PPE_DETECTION" / "01_BASELINE" / "weights" / "best.pt"
MODEL_PATH = Path(os.getenv("AI_SENTINEL_PPE_MODEL", str(DEFAULT_MODEL)))

_model = None
_model_error: str | None = None


def _load_model():
    global _model, _model_error
    if _model is not None or _model_error is not None:
        return _model
    try:
        from ultralytics import YOLO
        if not MODEL_PATH.exists():
            raise FileNotFoundError(f"PPE checkpoint not found at {MODEL_PATH}")
        _model = YOLO(str(MODEL_PATH))
    except Exception as exc:  # inference remains explainable when optional ML deps are absent
        _model_error = str(exc)
    return _model


def _risk(score: int) -> str:
    if score >= 75:
        return "CRITICAL"
    if score >= 50:
        return "HIGH"
    if score >= 25:
        return "MEDIUM"
    return "LOW"


def analyze_image(content: bytes, filename: str, source: str = "upload") -> dict[str, Any]:
    image = Image.open(io.BytesIO(content)).convert("RGB")
    model = _load_model()
    detections: list[dict[str, Any]] = []
    model_status = "model_not_loaded"

    if model is not None:
        results = model.predict(source=image, conf=0.25, verbose=False)
        result = results[0]
        names = result.names or {}
        boxes = result.boxes
        for index in range(len(boxes)):
            cls_id = int(boxes.cls[index].item())
            confidence = float(boxes.conf[index].item())
            xyxy = [round(float(v), 1) for v in boxes.xyxy[index].tolist()]
            detections.append({"class_id": cls_id, "label": str(names.get(cls_id, cls_id)), "confidence": round(confidence, 3), "box": xyxy})
        model_status = "project_ppe_checkpoint"

    labels = [item["label"].lower().replace("-", "_").replace(" ", "_") for item in detections]
    ppe_aliases = {
        "helmet": ("helmet", "hardhat", "hard_hat"),
        "safety_vest": ("vest", "safety_vest", "hi_vis", "high_visibility"),
        "gloves": ("glove", "gloves"),
        "safety_glasses": ("glass", "goggle", "eye", "safety_glasses"),
        "shoes": ("shoe", "boot", "safety_shoe"),
    }
    person_count = sum("person" in label or "worker" in label for label in labels)
    ppe = {}
    for key, aliases in ppe_aliases.items():
        matches = [i for i, label in enumerate(labels) if any(alias in label for alias in aliases)]
        if matches:
            status = "DETECTED"
        elif person_count > 0:
            status = "MISSING"
        else:
            status = "INSUFFICIENT_EVIDENCE"

        ppe[key] = {
            "status": status,
            "detected": bool(matches),
            "confidence": max((detections[i]["confidence"] for i in matches), default=0),
        }

    confirmed_missing = [key for key, value in ppe.items() if value["status"] == "MISSING"]
    missing = confirmed_missing
    if model is None:
        score = 0
        reasons = ["PPE model unavailable in this runtime; no risk score was fabricated."]
    else:
        score = min(100, len(confirmed_missing) * 20) if person_count > 0 else 0
        if not detections:
            reasons = ["INSUFFICIENT_EVIDENCE: the model returned no detections for this frame."]
        elif person_count == 0:
            reasons = ["INSUFFICIENT_EVIDENCE: no worker detected in the frame to evaluate PPE compliance."]
        elif confirmed_missing:
            reasons = [f"Confirmed missing PPE: {', '.join(confirmed_missing)}."]
        else:
            reasons = ["All tracked PPE items detected on visible workers."]

    return {
        "analysis_id": f"AN-{abs(hash((filename, len(content)))) % 100000:05d}",
        "source": source,
        "filename": filename,
        "media_type": "image",
        "model_status": model_status,
        "model_path": str(MODEL_PATH),
        "image": {"width": image.width, "height": image.height},
        "worker_count": person_count,
        "detections": detections,
        "ppe": ppe,
        "missing_ppe": missing,
        "risk_score": score,
        "risk_level": _risk(score) if model is not None and detections and person_count > 0 else "UNKNOWN",
        "risk_reasons": reasons,
        "limitations": ["Video input is sampled by the browser and analyzed frame-by-frame only when frames are submitted.", "Tracking, pose, and hazard-zone models are not available as deployable weights in the current backend folder."],
    }


def runtime_status() -> dict[str, Any]:
    return {"model_path": str(MODEL_PATH), "model_exists": MODEL_PATH.exists(), "model_loaded": _model is not None, "model_error": _model_error}
