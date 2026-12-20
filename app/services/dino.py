"""Local DINOv2 inference. Only model setup needs network access."""

import logging
import os
from functools import lru_cache
from threading import Lock

import cv2
import numpy as np

MODEL = "facebook/dinov2-small"
_lock = Lock()
log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def load_model():
    if os.getenv("LOSTFOUND_DINO", "auto").lower() in {"off", "false", "0"}:
        return None
    try:
        import torch
        from transformers import AutoImageProcessor, AutoModel

        torch.set_num_threads(min(torch.get_num_threads(), 4))
        processor = AutoImageProcessor.from_pretrained(MODEL, local_files_only=True)
        model = AutoModel.from_pretrained(MODEL, local_files_only=True, use_safetensors=True)
        return processor, model.eval()
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        log.warning("DINOv2 unavailable, using OpenCV only: %s", exc)
        return None


def extract_features(image):
    with _lock:
        resources = load_model()
        if resources is None:
            return None
        import torch

        processor, model = resources
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        with torch.inference_mode():
            inputs = processor(images=rgb, return_tensors="pt")
            vector = model(**inputs).last_hidden_state[0, 0]
            return torch.nn.functional.normalize(vector, dim=0).cpu().numpy()


def compare_features(left, right):
    if left is None or right is None:
        return None
    return float(np.clip(np.dot(left, right), 0, 1))
