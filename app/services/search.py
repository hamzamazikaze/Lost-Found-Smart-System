from __future__ import annotations

from app.config import get_settings
from app.models import MatchResult
from app.repository import get_item, list_items
from app.services.image_store import ensure_local_image
from app.services.matcher import ImageMatcher


def find_matches_for_item(item_id: str, limit: int = 5) -> list[MatchResult]:
    item = get_item(item_id)
    if not item:
        return []
    target_kind = "found" if item["kind"] == "lost" else "lost"
    matcher = ImageMatcher()
    try:
        query_signature = matcher.file_signature(ensure_local_image(item))
    except ValueError:
        return []
    return _rank_candidates(matcher, query_signature, target_kind, item_id, limit, query_item=item)


def find_matches_for_image(
    image,
    target_kind: str | None = None,
    limit: int = 5,
) -> list[MatchResult]:
    matcher = ImageMatcher()
    query_signature = matcher.signature(image)
    return _rank_candidates(matcher, query_signature, target_kind, None, limit, query_item=None)


def _rank_candidates(
    matcher: ImageMatcher,
    query_signature,
    target_kind: str | None,
    excluded_item_id: str | None,
    limit: int,
    query_item: dict | None,
) -> list[MatchResult]:
    candidates = list_items(kind=target_kind, limit=100)
    results = []

    for candidate in candidates:
        if candidate["id"] == excluded_item_id:
            continue
        if query_item and candidate["owner_id"] == query_item["owner_id"]:
            continue
        try:
            other = matcher.file_signature(ensure_local_image(candidate))
            # Always estimate geometry from lost to found, regardless of posting order.
            if query_item and query_item["kind"] == "found":
                score = matcher.compare(other, query_signature)
            else:
                score = matcher.compare(query_signature, other)
        except ValueError:
            continue

        # Metadata alone must not override weak visual evidence.
        combined_score, accepted = match_decision(query_item, candidate, score)
        if accepted:
            explanation = f"{score.explanation}, metadata={combined_score - score.score:+.2f}"
            results.append(
                MatchResult(
                    item=candidate,
                    score=combined_score,
                    explanation=explanation,
                )
            )

    return sorted(results, key=lambda result: result.score, reverse=True)[:limit]


def passes_visual_filter(score):
    return score.dino_score is None or score.dino_score >= 0.60 or bool(score.feature_score)


def metadata_bonuses(query_item, candidate):
    return {
        "category": 0.08 if query_item.get("category") == candidate.get("category") else 0,
        "campus_zone": 0.05 if query_item.get("campus_zone") not in (None, "", "other")
        and query_item["campus_zone"] == candidate.get("campus_zone") else 0,
        "event_date": 0.04 if query_item.get("event_date")
        and query_item.get("event_date") == candidate.get("event_date") else 0,
    }


def _combined_score(query_item: dict | None, candidate: dict, image_score: float) -> float:
    if not query_item:
        return image_score
    bonus = sum(metadata_bonuses(query_item, candidate).values())
    return round(min(1.0, image_score + bonus), 4)

def match_decision(query_item, candidate, score):
    """One decision for automatic matching and the diagnostic report."""
    total = _combined_score(query_item, candidate, score.score)
    return total, passes_visual_filter(score) and total >= get_settings().match_threshold
