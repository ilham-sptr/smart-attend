"""Human detection using a pretrained YOLO Pose model.

YOLO Pose produces person bounding boxes and 17 COCO keypoints in a single
forward pass. This module owns model loading and inference and returns raw
detections; keypoint semantics live in ``pose_estimator.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from ultralytics import YOLO

PERSON_CLASS_ID = 0


@dataclass(frozen=True)
class RawDetection:
    bbox: tuple[float, float, float, float]
    confidence: float
    keypoints: np.ndarray


class PersonDetector:
    def __init__(
        self,
        model_path: str | Path,
        confidence: float = 0.35,
        iou_threshold: float = 0.45,
        image_size: int = 512,
        device: str = "cpu",
    ) -> None:
        self._model_path = Path(model_path)
        self._confidence = confidence
        self._iou_threshold = iou_threshold
        self._image_size = image_size
        self._device = device
        self._model = self._load_model()

    def _load_model(self) -> YOLO:
        if self._model_path.exists():
            return YOLO(str(self._model_path))
        try:
            self._model_path.parent.mkdir(parents=True, exist_ok=True)
            return YOLO(str(self._model_path))
        except Exception as exc:  # model file missing and download failed
            raise RuntimeError(
                f"Could not load YOLO Pose model at {self._model_path}. "
                "Download yolo11n-pose.pt from the Ultralytics assets release and "
                "place it at that path, or set SMART_ATTEND_MODEL_PATH."
            ) from exc

    @property
    def model_path(self) -> Path:
        return self._model_path

    def detect(self, frame: np.ndarray) -> list[RawDetection]:
        results = self._model.predict(
            frame,
            conf=self._confidence,
            iou=self._iou_threshold,
            imgsz=self._image_size,
            device=self._device,
            verbose=False,
        )
        if not results:
            return []

        result = results[0]
        if result.boxes is None or result.keypoints is None:
            return []
        if len(result.boxes) == 0:
            return []

        boxes = result.boxes
        keypoints_data = result.keypoints.data.detach().cpu().numpy()
        xyxy = boxes.xyxy.detach().cpu().numpy()
        confidences = boxes.conf.detach().cpu().numpy()
        classes = boxes.cls.detach().cpu().numpy()

        detections: list[RawDetection] = []
        for index in range(len(xyxy)):
            if int(classes[index]) != PERSON_CLASS_ID:
                continue
            detections.append(
                RawDetection(
                    bbox=(
                        float(xyxy[index][0]),
                        float(xyxy[index][1]),
                        float(xyxy[index][2]),
                        float(xyxy[index][3]),
                    ),
                    confidence=float(confidences[index]),
                    keypoints=keypoints_data[index],
                )
            )
        return detections
