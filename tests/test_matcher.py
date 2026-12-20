from dataclasses import replace
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from app.services.matcher import ImageMatcher  # noqa: E402


def write_object_image(path: Path, color: tuple[int, int, int], offset: int = 0) -> None:
    image = np.full((220, 220, 3), 245, dtype=np.uint8)
    cv2.rectangle(image, (45 + offset, 55), (175 + offset, 165), color, -1)
    cv2.circle(image, (110 + offset, 110), 36, (30, 30, 30), 3)
    cv2.line(image, (65 + offset, 80), (155 + offset, 145), (255, 255, 255), 5)
    cv2.imwrite(str(path), image)


def test_similar_item_images_score_higher_than_different_images(tmp_path: Path) -> None:
    query = tmp_path / "query.png"
    similar = tmp_path / "similar.png"
    different = tmp_path / "different.png"

    write_object_image(query, (40, 80, 210), offset=0)
    write_object_image(similar, (42, 82, 205), offset=3)

    different_image = np.full((220, 220, 3), 235, dtype=np.uint8)
    cv2.circle(different_image, (110, 110), 70, (40, 180, 40), -1)
    cv2.putText(different_image, "ABC", (70, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
    cv2.imwrite(str(different), different_image)

    matcher = ImageMatcher()
    similar_score = matcher.compare_paths(query, similar)
    different_score = matcher.compare_paths(query, different)

    assert similar_score.score > different_score.score
    assert similar_score.score >= 0.45



def test_ransac_recovers_rotated_details():
    matcher = ImageMatcher()
    image = np.full((360, 300, 3), 255, dtype=np.uint8)
    image[50:310, 50:250] = np.random.default_rng(25).integers(
        0, 180, (260, 200, 3), dtype=np.uint8
    )
    matrix = cv2.getRotationMatrix2D((150, 180), 16, 0.94)
    rotated = cv2.warpAffine(image, matrix, (300, 360))
    score = matcher.compare(matcher.signature(image), matcher.signature(rotated))
    assert 8 <= score.inliers <= score.mutual_matches
    assert score.feature_score > 0


def test_ransac_handles_no_features():
    matcher = ImageMatcher()
    image = np.zeros((150, 150, 3), dtype=np.uint8)
    image[30:120, 40:110] = 220
    plain = matcher.signature(image)
    plain = replace(plain, keypoint_count=0, descriptors=None)
    score = matcher.compare(plain, plain)
    assert score.inliers == score.mutual_matches == score.feature_score == 0


def test_hybrid_score_and_fallback(monkeypatch):
    from app.services import dino

    monkeypatch.setattr(dino, "extract_features", lambda image: None)
    matcher = ImageMatcher()
    image = np.zeros((150, 150, 3), dtype=np.uint8)
    image[30:120, 40:110] = 220
    plain = matcher.signature(image)
    baseline = matcher.compare(plain, plain)
    assert baseline.dino_score is None
    left = replace(plain, embedding=np.array([1., 0.]))
    right = replace(plain, embedding=np.array([0.8, 0.6]))
    result = matcher.compare(left, right)
    assert result.dino_score == pytest.approx(0.8)
    assert result.weights["orb"] == 0
    assert sum(result.weights.values()) == pytest.approx(1)
    assert result.score == pytest.approx((0.55 * 0.8 + 0.225) / 0.775, abs=0.0001)


def test_background_never_enters_histogram(monkeypatch):
    from app.services import segmentation, dino

    monkeypatch.setattr(dino, "extract_features", lambda image: None)
    prediction = np.zeros((240, 320), np.float32)
    prediction[30:210, 100:220] = 1
    prediction[:20, :20] = 1  # Separate distractor.
    monkeypatch.setattr(segmentation, "_saliency", lambda image: prediction)
    matcher = ImageMatcher()
    signatures = []
    for background in [(255, 0, 0), (0, 255, 0)]:
        image = np.full((240, 320, 3), background, dtype=np.uint8)
        image[30:210, 100:220] = (0, 0, 255)
        signatures.append(matcher.signature(image))
    a, b = signatures
    assert np.count_nonzero(a.mask) == 180 * 120
    assert np.count_nonzero(a.histogram) == 1
    np.testing.assert_array_equal(a.histogram, b.histogram)
    assert a.average_hash == b.average_hash


def test_exposure_change_vs_unrelated_hue():
    matcher = ImageMatcher()
    mask = np.full((90, 90), 255, np.uint8)

    def histogram(color):
        return matcher._color_histogram(np.full((90, 90, 3), color, np.uint8), mask)

    blue = histogram((230, 100, 50))
    dark = histogram((115, 50, 25))
    red = histogram((25, 50, 115))
    assert matcher._color_similarity(blue, dark) > matcher._color_similarity(blue, red)


def test_unknown_zone_and_unsupported_geometry():
    from app.services.matcher import visual_weights
    from app.services.search import metadata_bonuses

    assert metadata_bonuses({"campus_zone": "other"}, {"campus_zone": "other"})["campus_zone"] == 0
    assert visual_weights(True, 3)["orb"] == 0
    assert visual_weights(True, 12)["orb"] == pytest.approx(0.225)
