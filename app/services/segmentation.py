"""Foreground extraction shared by retrieval and the local diagnostics."""
from functools import lru_cache
from pathlib import Path
from threading import Lock

import cv2
import numpy as np

MODEL = Path(__file__).resolve().parents[2] / "work" / "models" / "u2netp.onnx"
_LOCK = Lock()


@lru_cache(maxsize=1)
def _network():
    return cv2.dnn.readNetFromONNX(str(MODEL)) if MODEL.is_file() else None


def _saliency(image):
    rgb = cv2.resize(image, (320, 320))[:, :, ::-1]
    scaled = rgb.astype(np.float32) / max(1, int(rgb.max()))
    scaled = (scaled - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    with _LOCK:
        net = _network()
        if net is None:
            return None
        net.setInput(scaled.transpose(2, 0, 1)[None].astype(np.float32))
        prediction = net.forward(net.getUnconnectedOutLayersNames())[0].squeeze()
    return cv2.resize(prediction, (image.shape[1], image.shape[0]))


def _largest(binary):
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary.astype(np.uint8))
    if count < 2:
        return None
    index = 1 + int(stats[1:, cv2.CC_STAT_AREA].argmax())
    area = stats[index, cv2.CC_STAT_AREA] / binary.size
    if not 0.005 <= area <= 0.98:
        return None
    return np.uint8(labels == index) * 255


def segment(image):
    prediction = _saliency(image)
    if prediction is not None:
        mask = _largest(prediction >= 0.5)
        if mask is not None:
            return mask, "U2-Net"
    # Simple contrasting backgrounds when the network is unavailable.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    border = np.concatenate((binary[0], binary[-1], binary[:, 0], binary[:, -1]))
    if border.mean() > 127:
        binary = cv2.bitwise_not(binary)
    mask = _largest(binary)
    if mask is None:
        raise ValueError("No distinct object detected. Use a clear photo with a contrasting background.")
    return mask, "Otsu"


def isolate(image, mask):
    return np.where(mask[:, :, None] != 0, image, np.uint8(128))


def object_crop(image, mask):
    x, y, w, h = cv2.boundingRect(mask)
    crop = isolate(image, mask)[y:y+h, x:x+w]
    # DINOv2 resizes the short side to 256 and center crops 224 pixels.
    side = int(np.ceil(max(w, h) * 256 / 224))
    square = np.full((side, side, 3), 128, np.uint8)
    top, left = (side - h) // 2, (side - w) // 2
    square[top:top+h, left:left+w] = crop
    return square
