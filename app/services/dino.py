import torch
import cv2
from PIL import Image
from transformers import AutoImageProcessor, AutoModel
from functools import lru_cache


@lru_cache(maxsize=1)
def load_model():
    processor = AutoImageProcessor.from_pretrained(
        "facebook/dinov2-small"
    )

    model = AutoModel.from_pretrained(
        "facebook/dinov2-small"
    )

    model.eval()
    return processor, model


def extract_features(image):
    processor, model = load_model()

    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    image = Image.fromarray(image)

    inputs = processor(
        images=image,
        return_tensors="pt"
    )

    with torch.inference_mode():
        outputs = model(**inputs)

    return outputs.last_hidden_state[:, 0, :]


def compare_features(features1, features2):
    score = torch.nn.functional.cosine_similarity(
        features1, features2
    ).item()

    return max(0.0, min(1.0, score))