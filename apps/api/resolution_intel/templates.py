"""Exact and near-template grouping with deterministic SimHash LSH candidates."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import re
from typing import Any


def _char_ngrams(text: str, n: int = 3) -> set[str]:
    compact = re.sub(r"\s+", " ", text.casefold()).strip()
    if len(compact) < n:
        return {compact} if compact else set()
    return {compact[index : index + n] for index in range(len(compact) - n + 1)}


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[\w'-]+", text.casefold()))


def _simhash(shingles: set[str]) -> int:
    if not shingles:
        return 0
    weights = [0] * 32
    for shingle in shingles:
        feature = int.from_bytes(hashlib.blake2s(shingle.encode("utf-8"), digest_size=4).digest(), "big")
        for bit in range(32):
            weights[bit] += 1 if feature & (1 << bit) else -1
    return sum((1 << bit) for bit, weight in enumerate(weights) if weight >= 0)


def _jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 1.0


def detect_near_templates(
    descriptions: dict[str, str],
    char_threshold: float = 0.82,
    token_threshold: float = 0.72,
    bucket_cap: int = 256,
    candidate_cap: int = 250_000,
) -> dict[str, Any]:
    """Return accepted similar pairs and connected template groups.

    Candidate generation uses 8 bands of a stable 32-bit SimHash over character trigrams.
    Crowded buckets and candidate overflow are reported rather than expanded quadratically.
    """
    if not 0 <= char_threshold <= 1 or not 0 <= token_threshold <= 1:
        raise ValueError("similarity thresholds must be between 0 and 1")
    if bucket_cap < 2 or candidate_cap < 1:
        raise ValueError("bucket_cap must be at least 2 and candidate_cap must be positive")
    ids = sorted(text_id for text_id, text in descriptions.items() if text)
    shingles = {text_id: _char_ngrams(descriptions[text_id]) for text_id in ids}
    token_sets = {text_id: _tokens(descriptions[text_id]) for text_id in ids}
    buckets: dict[tuple[int, int], list[str]] = defaultdict(list)
    for text_id in ids:
        signature = _simhash(shingles[text_id])
        for band in range(8):
            buckets[(band, (signature >> (band * 4)) & 0xF)].append(text_id)

    candidates: set[tuple[str, str]] = set()
    skipped_buckets = 0
    overflow = False
    for key in sorted(buckets):
        members = buckets[key]
        if len(members) > bucket_cap:
            skipped_buckets += 1
            continue
        for index, left in enumerate(members):
            for right in members[index + 1 :]:
                candidates.add((left, right))
                if len(candidates) >= candidate_cap:
                    overflow = True
                    break
            if overflow:
                break
        if overflow:
            break

    pairs = []
    parent = {text_id: text_id for text_id in ids}

    def find(text_id: str) -> str:
        while parent[text_id] != text_id:
            parent[text_id] = parent[parent[text_id]]
            text_id = parent[text_id]
        return text_id

    for left, right in sorted(candidates):
        char_similarity = _jaccard(shingles[left], shingles[right])
        token_similarity = _jaccard(token_sets[left], token_sets[right])
        if char_similarity < char_threshold and token_similarity < token_threshold:
            continue
        pairs.append({"left_text_id": left, "right_text_id": right, "char_ngram_jaccard": round(char_similarity, 4), "token_jaccard": round(token_similarity, 4)})
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[max(root_left, root_right)] = min(root_left, root_right)

    groups: dict[str, list[str]] = defaultdict(list)
    for text_id in ids:
        groups[find(text_id)].append(text_id)
    near_groups = []
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort()
        template_id = hashlib.sha256("\n".join(members).encode("utf-8")).hexdigest()[:24]
        near_groups.append({"template_id": template_id, "member_text_ids": members, "variation_count": len(members)})
    near_groups.sort(key=lambda group: (-group["variation_count"], group["template_id"]))
    return {
        "pairs": pairs,
        "groups": near_groups,
        "candidate_count": len(candidates),
        "accepted_pair_count": len(pairs),
        "skipped_crowded_buckets": skipped_buckets,
        "candidate_cap_reached": overflow,
        "method": "SimHash LSH over character trigrams; exact character and token Jaccard verification",
        "thresholds": {"char_ngram_jaccard": char_threshold, "token_jaccard": token_threshold},
    }
