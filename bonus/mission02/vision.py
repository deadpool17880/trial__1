"""Vision inference for Mission 02. Never downloads at runtime."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from .weights import inference_ready, load_manifest, weights_dir


def _ultralytics_available() -> bool:
    try:
        import ultralytics  # noqa: F401

        return True
    except Exception:
        return False


def _filename_for(model_name: str) -> Optional[str]:
    for e in load_manifest():
        if e["name"] == model_name:
            return e["filename"]
    return None


def detect(image_path: str, model_name: str = "yolov8n", conf: float = 0.25, root: Optional[Path] = None) -> Dict[str, Any]:
    if not _ultralytics_available():
        return {"status": "not_available", "reason": "ultralytics not installed", "detections": []}
    if not inference_ready(model_name, root=root):
        return {"status": "weights_missing", "reason": f"{model_name} weights not present locally", "detections": []}
    fname = _filename_for(model_name)
    if fname is None:
        return {"status": "unknown_model", "reason": model_name, "detections": []}
    try:
        from ultralytics import YOLO

        model = YOLO(str(weights_dir(root) / fname))
        results = model(image_path, conf=conf, verbose=False)
        dets = []
        for r in results:
            for b in r.boxes:
                dets.append({
                    "class": int(b.cls.item()),
                    "conf": float(b.conf.item()),
                    "xyxy": [float(x) for x in b.xyxy[0].tolist()],
                })
        return {"status": "ok", "detections": dets}
    except Exception as e:
        return {"status": "error", "reason": str(e), "detections": []}
