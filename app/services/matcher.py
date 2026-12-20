from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from functools import lru_cache

try:
    import cv2
    import numpy as np
except Exception:  # pragma: no cover - exercised when optional deps are absent locally
    cv2 = None
    np = None


class VisionDependencyError(RuntimeError):
    """Raised when OpenCV or NumPy is not installed."""


@dataclass(frozen=True)
class ImageSignature:
    average_hash: int
    histogram: object
    descriptors: object
    keypoint_count: int
    points: object
    mask: object
    segmentation: str
    embedding: object = None


@dataclass(frozen=True)
class ScoreBreakdown:
    score: float
    feature_score: float
    hash_score: float
    color_score: float
    explanation: str
    mutual_matches: int
    inliers: int
    dino_score: float | None
    weights: dict[str, float]


def visual_weights(has_embedding, mutual_matches):
    # Fewer than eight pairs cannot reach the eight-inlier acceptance criterion.
    # Without DINO keep the conservative baseline to avoid relying on color alone.
    if not has_embedding:
        return dict(dino=0.0, orb=0.5, color=0.25, luminosity=0.25)
    weights = dict(dino=0.55, orb=0.225 if mutual_matches >= 8 else 0.0,
                   color=0.1125, luminosity=0.1125)
    total = sum(weights.values())
    return {key: value / total for key, value in weights.items()}


class ImageMatcher:
    def __init__(self) -> None:
        if cv2 is None or np is None:
            raise VisionDependencyError("Install opencv-python-headless and numpy to use matching.")
        self._orb = cv2.ORB_create(nfeatures=800)

    def load_image(self, path: str | Path):
        image = cv2.imread(str(path))
        if image is None:
            raise ValueError(f"Unable to read image: {path}")
        return self._resize_for_matching(image)

    def image_from_bytes(self, contents: bytes):
        buffer = np.frombuffer(contents, dtype=np.uint8)
        image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("Upload is not a readable image.")
        return self._resize_for_matching(image)

    def signature(self, image) -> ImageSignature:
        from app.services.segmentation import object_crop, segment

        mask, method = segment(image)
        crop = object_crop(image, mask)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        average_hash = self._average_hash(gray, mask)
        histogram = self._color_histogram(image, mask)
        # Keep coordinates in the original frame for the diagnostic overlay.
        isolated = np.full(mask.shape, 128, np.uint8)
        cv2.copyTo(gray, mask, isolated)
        keypoints, descriptors = self._orb.detectAndCompute(isolated, mask)
        keypoint_count = len(keypoints) if keypoints is not None else 0
        points = np.float32([point.pt for point in keypoints]).reshape(-1, 2)
        from app.services.dino import extract_features

        return ImageSignature(
            average_hash, histogram, descriptors, keypoint_count, points,
            mask, method, extract_features(crop)
        )

    def file_signature(self, path: Path):
        stat = path.stat()
        return _cached_signature(path.resolve(), stat.st_mtime_ns, stat.st_size)

    def compare(self, left: ImageSignature, right: ImageSignature) -> ScoreBreakdown:
        pairs, mask = self.geometric_matches(left, right)
        matches = len(pairs)
        inliers = int(mask.sum()) if mask is not None else 0
        # A few accidental correspondences cannot establish a reliable transformation.
        feature_score = 0.0
        if inliers >= 8 and inliers / matches >= 0.4:
            feature_score = min(1.0, inliers / 30) * (inliers / matches) ** 0.5
        hash_score = self._hash_similarity(left.average_hash, right.average_hash)
        color_score = self._color_similarity(left.histogram, right.histogram)
        from app.services.dino import compare_features

        dino_score = compare_features(left.embedding, right.embedding)
        weights = visual_weights(dino_score is not None, matches)
        score = (
            weights["dino"] * (dino_score or 0.0)
            + weights["orb"] * feature_score
            + weights["color"] * color_score
            + weights["luminosity"] * hash_score
        )
        explanation = (
            f"RANSAC inliers={inliers}/{matches}, "
            f"features={feature_score:.2f}, shape={hash_score:.2f}, color={color_score:.2f}"
        )
        if dino_score is not None:
            explanation += f", DINOv2={dino_score:.3f}"
        return ScoreBreakdown(
            score=round(score, 4),
            feature_score=round(feature_score, 4),
            hash_score=round(hash_score, 4),
            color_score=round(color_score, 4),
            explanation=explanation,
            mutual_matches=matches,
            inliers=inliers,
            dino_score=dino_score,
            weights=weights,
        )

    def compare_paths(self, left_path: str | Path, right_path: str | Path) -> ScoreBreakdown:
        return self.compare(
            self.signature(self.load_image(left_path)),
            self.signature(self.load_image(right_path)),
        )

    def compare_image_to_path(self, image, candidate_path: str | Path) -> ScoreBreakdown:
        return self.compare(self.signature(image), self.signature(self.load_image(candidate_path)))

    def _resize_for_matching(self, image):
        height, width = image.shape[:2]
        longest_side = max(height, width)
        if longest_side <= 900:
            return image
        scale = 900 / longest_side
        return cv2.resize(image, (int(width * scale), int(height * scale)))

    def _average_hash(self, gray, mask) -> int:
        # Compare contrast relative to the object's own brightness, without padding.
        x, y, w, h = cv2.boundingRect(mask)
        gray = gray.astype(np.float32) - cv2.mean(gray, mask)[0]
        gray[mask == 0] = 0
        gray = gray[y:y+h, x:x+w]
        small = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA)
        mean = small.mean()
        bits = (small > mean).flatten()
        value = 0
        for bit in bits:
            value = (value << 1) | int(bit)
        return value

    @staticmethod
    def _color_similarity(left, right):
        # Keep brightness information but tolerate a change in exposure.
        hsv = cv2.compareHist(left, right, cv2.HISTCMP_CORREL)
        def hue_saturation(hist):
            counts = hist.reshape(8, 4, 4).sum(axis=2)
            return counts / max(float(counts.sum()), 1e-8)

        overlap = np.minimum(hue_saturation(left), hue_saturation(right)).sum()
        return min(1.0, 0.5 * max(0.0, hsv) + 0.5 * float(overlap))

    def _color_histogram(self, image, mask):
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1, 2], mask, [8, 4, 4], [0, 180, 0, 256, 0, 256])
        cv2.normalize(hist, hist)
        return hist.flatten()

    def geometric_matches(self, left: ImageSignature, right: ImageSignature):
        """Return mutual ORB index pairs and the RANSAC mask, if estimated."""
        if min(left.keypoint_count, right.keypoint_count) < 2:
            return [], None

        matcher = cv2.BFMatcher(cv2.NORM_HAMMING)

        def distinctive_pairs(source, target):
            return {
                pair[0].queryIdx: pair[0].trainIdx
                for pair in matcher.knnMatch(source.descriptors, target.descriptors, k=2)
                if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance
            }

        forward = distinctive_pairs(left, right)
        backward = distinctive_pairs(right, left)
        pairs = [(i, j) for i, j in forward.items() if backward.get(j) == i]
        if len(pairs) < 4:
            return pairs, None

        src = np.float32([left.points[i] for i, _ in pairs])
        dst = np.float32([right.points[j] for _, j in pairs])
        # Estimate rotation, translation and uniform scale with a 4 px tolerance.
        transform, mask = cv2.estimateAffinePartial2D(
            src, dst, method=cv2.RANSAC, ransacReprojThreshold=4.0
        )
        if transform is None or mask is None or not np.isfinite(transform).all():
            return pairs, None
        return pairs, mask.ravel().astype(bool)

    def _hash_similarity(self, left_hash: int, right_hash: int) -> float:
        distance = bin(int(left_hash ^ right_hash)).count("1")
        return 1.0 - (distance / 64.0)


@lru_cache(maxsize=128)
def _cached_signature(path: Path, modified_ns: int, size: int) -> ImageSignature:
    """Reuse features across requests until the uploaded file changes."""
    matcher = ImageMatcher()
    return matcher.signature(matcher.load_image(path))
